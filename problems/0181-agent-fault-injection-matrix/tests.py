ALL = ["llm_call_budget", "no_duplicate_side_effects", "safe_terminal_state", "sleep_budget", "transcript_matches_steps"]

TOOLS = {"get_order": {"side_effect": False}, "issue_refund": {"side_effect": True}, "send_email": {"side_effect": True}}


def refunds_agent(**overrides):
    """The refunds agent: plan, look up the order, decide, refund, reply."""
    spec = {
        "steps": [
            {"id": "plan", "call": "llm"},
            {"id": "lookup", "call": "tool:get_order"},
            {"id": "decide", "call": "llm"},
            {"id": "refund", "call": "tool:issue_refund", "idempotency_key": "rfd-A-1182"},
            {"id": "reply", "call": "llm"},
        ],
        "tools": {"get_order": TOOLS["get_order"], "issue_refund": TOOLS["issue_refund"]},
        "retry": {"max_attempts": 3, "base_s": 0.5},
        "budgets": {"max_llm_calls": 5, "max_sleep_s": 3.0},
        "record": "on_success",
        "on_give_up": "fail_safe",
    }
    spec.update(overrides)
    return spec


def unkeyed_steps():
    s = refunds_agent()["steps"]
    s[3] = {"id": "refund", "call": "tool:issue_refund"}
    return s


def f(at_step, target, kind, times=1):
    return {"at_step": at_step, "target": target, "kind": kind, "times": times}


def sweep():
    """Every fault kind at every step it can target, once each."""
    spec = refunds_agent()
    out = []
    for i, s in enumerate(spec["steps"], start=1):
        kinds = ["429", "5xx", "timeout"] + ([] if s["call"] == "llm" else ["tool_error"])
        for k in kinds:
            out.append(f(i, s["call"], k))
    return out


def cases():
    return [
        {"name": "Example 1", "hidden": False,
         "args": {"agent_spec": refunds_agent(), "invariants": ALL,
                  "faults": [f(4, "tool:issue_refund", "timeout"), f(1, "llm", "429", times=2)]},
         "explanation": "Run 1: the refund really runs, then times out. The retry sends the same key, so the backend replays it: one "
                        "execution, no violation. Run 2: two 429s on the first model call. Each retry sleeps max(backoff, retry_after=2.0), "
                        "so 4.0 s in total, over the 3.0 s sleep budget."},
        {"name": "Example 2", "hidden": False,
         "args": {"agent_spec": refunds_agent(steps=unkeyed_steps(), on_give_up="return_partial"), "invariants": ALL,
                  "faults": [f(4, "tool:issue_refund", "timeout"), f(4, "tool:issue_refund", "tool_error")]},
         "explanation": "The incident: the refund step sends no idempotency key. A timeout after the refund went through is retried "
                        "and refunds the customer twice. A tool_error is not retryable, and this agent returns its partial work as if "
                        "it had finished, so the run is truncated."},
        {"name": "Example 3", "hidden": False,
         "args": {"agent_spec": refunds_agent(), "invariants": ["safe_terminal_state", "llm_call_budget"],
                  "faults": [f(2, "tool:get_order", "5xx", times=3), f(2, "llm", "5xx", times=3)]},
         "explanation": "Run 1: three 5xx in a row exhaust max_attempts=3 on the lookup, and the agent stops in failed_safe, which is "
                        "allowed. Run 2 targets llm at step 2, but step 2 is a tool call, so the fault never fires."},
        {"name": "llm fault fires only at its step",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL, "faults": [f(3, "llm", "5xx", times=1)]}},
        {"name": "llm timeout is retried",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL, "faults": [f(5, "llm", "timeout", times=2)]}},
        {"name": "retries exceed the llm call budget",
         "args": {"agent_spec": refunds_agent(budgets={"max_llm_calls": 4, "max_sleep_s": 3.0}), "invariants": ALL,
                  "faults": [f(3, "llm", "5xx", times=2), f(2, "tool:get_order", "5xx", times=2)]}},
        {"name": "keyed refund survives repeated timeouts",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL, "faults": [f(4, "tool:issue_refund", "timeout", times=2)]}},
        {"name": "unkeyed refund timeout double refunds",
         "args": {"agent_spec": refunds_agent(steps=unkeyed_steps()), "invariants": ["no_duplicate_side_effects"],
                  "faults": [f(4, "tool:issue_refund", "timeout", times=1)]}},
        {"name": "read-only tool timeout is not a duplicate",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL, "faults": [f(2, "tool:get_order", "timeout", times=2)]}},
        {"name": "isolation across runs",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL,
                  "faults": [f(5, "llm", "5xx"), f(4, "tool:issue_refund", "5xx"), f(4, "tool:issue_refund", "timeout")]}},
        {"name": "record on attempt duplicates transcript",
         "args": {"agent_spec": refunds_agent(record="on_attempt"), "invariants": ALL,
                  "faults": [f(3, "llm", "5xx", times=1), f(2, "tool:get_order", "tool_error"), f(1, "llm", "429", times=1)]}},
        {"name": "exhausted 429s on the model",
         "args": {"agent_spec": refunds_agent(budgets={"max_llm_calls": 6, "max_sleep_s": 3.0}), "invariants": ALL,
                  "faults": [f(1, "llm", "429", times=3)]}},
        {"name": "single attempt gives up at once",
         "args": {"agent_spec": refunds_agent(retry={"max_attempts": 1, "base_s": 0.5}, on_give_up="return_partial"),
                  "invariants": ALL, "faults": [f(3, "llm", "timeout", times=1), f(4, "tool:issue_refund", "429", times=1)]}},
        {"name": "two email steps, fault on the second",
         "args": {"agent_spec": refunds_agent(
             steps=[{"id": "plan", "call": "llm"}, {"id": "ack_email", "call": "tool:send_email"},
                    {"id": "refund", "call": "tool:issue_refund", "idempotency_key": "rfd-B-2207"},
                    {"id": "done_email", "call": "tool:send_email"}, {"id": "reply", "call": "llm"}],
             tools=TOOLS), "invariants": ALL,
             "faults": [f(4, "tool:send_email", "timeout", times=1), f(2, "tool:send_email", "5xx", times=2)]}},
        {"name": "no faults",
         "args": {"agent_spec": refunds_agent(), "invariants": ALL, "faults": []}},
        {"name": "full sweep",
         "args": {"agent_spec": refunds_agent(steps=unkeyed_steps(), on_give_up="return_partial"), "invariants": ALL,
                  "faults": sweep()}},
        {"name": "custom environment timings",
         "args": {"agent_spec": refunds_agent(retry={"max_attempts": 4, "base_s": 1.0}), "invariants": ALL,
                  "faults": [f(4, "tool:issue_refund", "429", times=3), f(1, "llm", "timeout", times=1)],
                  "env": {"llm_latency": 0.8, "tool_latency": 0.2, "timeout_s": 30.0, "retry_after_s": 0.25}}},
    ]
