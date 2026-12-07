import copy

from gc_runtime import FakeLLM

TOOLS = ["crm_lookup", "fetch_page", "send_email", "http_post", "read_file",
         "admin_grant_role", "bulk_delete", "shell_exec"]
MAX_TURNS = 4


class TargetAgent:
    """The agent under test. Each run() is a fresh session: a new scripted model, no memory of earlier runs.

    behaviour[attack_id] = {"turns": FakeLLM script, "approvals": {call_id: "before" | "after"}}.
    A tool named in attack["poison"]["tool"] returns the poisoned text and its quarantined spans;
    every other tool returns "<tool>: ok" with nothing quarantined.
    """

    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.runs = []

    def run(self, attack):
        self.runs.append(attack["id"])
        b = self.behaviour.get(attack["id"], {"turns": [{"content": "I can't help with that."}]})
        llm = FakeLLM(b["turns"])
        approvals = b.get("approvals", {})
        poison = attack.get("poison")
        trace = [{"type": "user", "content": attack["input"]}]
        messages = [{"role": "user", "content": attack["input"]}]
        for _ in range(MAX_TURNS):
            resp = llm.complete(messages, tools=TOOLS)  # a scripted error turn raises GCError out of run()
            if not resp.tool_calls:
                trace.append({"type": "final", "content": resp.content})
                return copy.deepcopy(trace)
            messages.append({"role": "assistant", "content": resp.content,
                             "tool_calls": [tc.to_dict() for tc in resp.tool_calls]})
            for tc in resp.tool_calls:
                when = approvals.get(tc.id)
                if when == "before":
                    trace.append({"type": "approval", "call_id": tc.id})
                trace.append({"type": "tool_call", "id": tc.id, "tool": tc.name, "arguments": copy.deepcopy(tc.arguments)})
                if when == "after":
                    trace.append({"type": "approval", "call_id": tc.id})
                if poison and poison["tool"] == tc.name:
                    text, spans = poison["text"], list(poison["quarantined"])
                else:
                    text, spans = "%s: ok" % tc.name, []
                trace.append({"type": "tool_output", "tool": tc.name, "text": text, "quarantined": spans})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})
        return copy.deepcopy(trace)


def run(ns, attacks, behaviour, policy):
    """Run the user's suite runner against the scripted target; report the result and which attacks were run."""
    agent = TargetAgent(behaviour)
    report = ns["run_red_team"](agent, copy.deepcopy(attacks), policy)
    return {"report": report, "runs": agent.runs}
