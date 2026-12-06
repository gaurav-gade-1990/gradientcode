from gc_runtime import RateLimitError, ServerError, TimeoutError_, ToolError

RETRYABLE = (RateLimitError, ServerError, TimeoutError_)


def run_one(spec, fault, sb):
    retry = spec["retry"]
    transcript, completed = [], []
    llm_calls, state = 0, "completed"
    for i, step in enumerate(spec["steps"], start=1):
        targeted = i == fault["at_step"] and step["call"] == fault["target"]
        done = False
        for attempt in range(1, retry["max_attempts"] + 1):
            inject = fault["kind"] if targeted and attempt <= fault["times"] else None
            if spec["record"] == "on_attempt":
                transcript.append(step["id"])
            try:
                if step["call"] == "llm":
                    llm_calls += 1
                    sb.call_llm(step["id"], inject)
                else:
                    key = step.get("idempotency_key")
                    # BUG: the key is minted per attempt, so the backend sees every retry as a new request.
                    if key is not None:
                        key = "%s#%d" % (key, attempt)
                    sb.call_tool(step["id"], step["call"][len("tool:"):], key, inject)
                done = True
                break
            except RETRYABLE as e:
                if attempt == retry["max_attempts"]:
                    break
                delay = retry["base_s"] * 2 ** (attempt - 1)
                if isinstance(e, RateLimitError) and e.retry_after is not None:
                    delay = max(delay, e.retry_after)
                sb.clock.sleep(delay)
            except ToolError:
                break
        if not done:
            state = "failed_safe" if spec["on_give_up"] == "fail_safe" else "truncated"
            break
        completed.append(step["id"])
        if spec["record"] == "on_success":
            transcript.append(step["id"])
    return transcript, completed, llm_calls, state


def check(spec, invariants, transcript, completed, llm_calls, state, executions, slept):
    side = {s["id"] for s in spec["steps"]
            if s["call"] != "llm" and spec["tools"][s["call"][len("tool:"):]]["side_effect"]}
    failed = {
        "no_duplicate_side_effects": any(executions.count(s) > 1 for s in side),
        "transcript_matches_steps": transcript != completed,
        "llm_call_budget": llm_calls > spec["budgets"]["max_llm_calls"],
        "sleep_budget": slept > spec["budgets"]["max_sleep_s"],
        "safe_terminal_state": state not in ("completed", "failed_safe"),
    }
    return sorted(name for name in invariants if failed[name])


def run_fault_matrix(agent_spec, faults, invariants, new_sandbox):
    runs = []
    for fault in faults:
        sb = new_sandbox()
        transcript, completed, llm_calls, state = run_one(agent_spec, fault, sb)
        executions = sb.executions()
        violations = check(agent_spec, invariants, transcript, completed, llm_calls, state,
                           executions, sum(sb.clock.sleeps))
        runs.append({
            "state": state,
            "llm_calls": llm_calls,
            "tool_executions": executions,
            "transcript": transcript,
            "virtual_time": sb.clock.now(),
            "violations": violations,
        })
    histogram = {name: sum(name in r["violations"] for r in runs) for name in invariants}
    summary = {
        "faults_run": len(runs),
        "faults_passing": sum(not r["violations"] for r in runs),
        "violations": histogram,
    }
    return {"runs": runs, "summary": summary}
