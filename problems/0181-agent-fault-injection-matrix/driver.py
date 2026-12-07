from gc_runtime import Clock, FakeLLM, RateLimitError, ServerError, TimeoutError_, ToolError

DEFAULT_ENV = {"llm_latency": 1.0, "tool_latency": 0.5, "timeout_s": 5.0, "retry_after_s": 2.0}
LLM_FAULTS = (None, "429", "5xx", "timeout")
TOOL_FAULTS = (None, "429", "5xx", "timeout", "tool_error")


class Sandbox:
    """One isolated copy of the agent's world: a virtual clock, a scripted model and the tool backends.

    The tool backends honour idempotency keys the way Stripe does: a second request with a key that
    already ran is replayed and does not run again. A request with key None always runs.
    """

    def __init__(self, env):
        self.env = env
        self.clock = Clock()
        self._fault = None
        self.llm = FakeLLM(responder=self._respond, clock=self.clock, latency=env["llm_latency"])
        self._done_keys = set()
        self._executions = []
        self.log = []

    def _respond(self, messages, tools, model):
        f = self._fault
        if f == "429":
            return {"error": "rate_limit", "retry_after": self.env["retry_after_s"]}
        if f == "5xx":
            return {"error": "server"}
        if f == "timeout":
            self.clock.advance(self.env["timeout_s"] - self.env["llm_latency"])
            return {"error": "timeout"}
        return {"content": "ok"}

    def call_llm(self, step_id, fault=None):
        if fault not in LLM_FAULTS:
            raise AssertionError("call_llm: fault must be one of %r, got %r" % (LLM_FAULTS, fault))
        self.log.append("llm %s %s" % (step_id, fault or "ok"))
        self._fault = fault
        try:
            return self.llm.complete([{"role": "user", "content": "run step " + str(step_id)}]).content
        finally:
            self._fault = None

    def call_tool(self, step_id, tool, key, fault=None):
        if fault not in TOOL_FAULTS:
            raise AssertionError("call_tool: fault must be one of %r, got %r" % (TOOL_FAULTS, fault))
        if fault == "timeout":
            outcome = self._execute(step_id, key)
            self.log.append("tool %s timeout (%s)" % (step_id, outcome))
            self.clock.advance(self.env["timeout_s"])
            raise TimeoutError_("%s timed out after %gs" % (tool, self.env["timeout_s"]))
        self.clock.advance(self.env["tool_latency"])
        if fault == "429":
            self.log.append("tool %s 429" % step_id)
            raise RateLimitError("%s rate limited" % tool, self.env["retry_after_s"])
        if fault == "5xx":
            self.log.append("tool %s 5xx" % step_id)
            raise ServerError("%s returned 503" % tool)
        if fault == "tool_error":
            self.log.append("tool %s tool_error" % step_id)
            raise ToolError("%s rejected the request" % tool)
        outcome = self._execute(step_id, key)
        self.log.append("tool %s ok (%s)" % (step_id, outcome))
        return outcome

    def _execute(self, step_id, key):
        if key is not None and key in self._done_keys:
            return "replayed"
        self._executions.append(step_id)
        if key is not None:
            self._done_keys.add(key)
        return "executed"

    def executions(self):
        return list(self._executions)


def run(ns, agent_spec, faults, invariants, env=None):
    """Hand the user a sandbox factory; record every sandbox they create and what ran inside it."""
    cfg = dict(DEFAULT_ENV)
    cfg.update(env or {})
    boxes = []

    def new_sandbox():
        sb = Sandbox(cfg)
        boxes.append(sb)
        return sb

    report = ns["run_fault_matrix"](agent_spec, faults, invariants, new_sandbox)
    return {
        "report": report,
        "sandboxes": [{"calls": list(sb.log), "sleeps": [round(s, 9) for s in sb.clock.sleeps],
                       "t": round(sb.clock.now(), 9)} for sb in boxes],
    }
