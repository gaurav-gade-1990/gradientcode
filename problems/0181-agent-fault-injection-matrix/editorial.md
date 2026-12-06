## Approach

A fault-injection matrix is a loop over faults with three jobs per fault: **isolate** the run, **inject** exactly one fault at exactly one place, and **judge** the run against ground truth.

```python
for fault in faults:
    sb = new_sandbox()                      # isolate: fresh clock, fresh backend, fresh idempotency store
    for i, step in enumerate(steps, start=1):
        targeted = i == fault["at_step"] and step["call"] == fault["target"]
        for attempt in range(1, max_attempts + 1):
            inject = fault["kind"] if targeted and attempt <= fault["times"] else None
            try:
                call(step, inject)          # same idempotency key on every attempt
                break                       # step completed
            except RETRYABLE as e:          # 429, 5xx, timeout
                if attempt == max_attempts: give up
                sleep(max(base * 2**(attempt-1), retry_after if 429))
            except ToolError:
                give up
    violations = check(invariants, sb.executions(), sb.clock.sleeps, transcript, state)
```

The judging half is where the value is. Check `no_duplicate_side_effects` against `sb.executions()`, the backend's own record of what really ran, not against what the agent believes happened. A timeout is exactly the case where those two disagree: the refund ran, the agent saw an error, and it retried. With an idempotency key the backend replays the retry. Without one, the customer is refunded twice, and only the ground-truth ledger shows it.

`safe_terminal_state` exists because the worst failure mode isn't an error, it's a run that quietly stops and reports success. `"return_partial"` agents hand back half a workflow as if it were done. Failing safe (escalate, alert, mark the ticket) is an acceptable outcome under a fault; silent truncation is not.

## Common mistakes

- **Reusing one sandbox.** The clock keeps running and the backend remembers idempotency keys from earlier runs, so the second run's refund is "replayed" and looks perfect. Every run gets a fresh sandbox.
- **Arming the fault on every matching step.** A `5xx` on `llm` at step 3 must not also hit steps 1 and 5. Match both `at_step` and `target`.
- **Treating a timeout as success** ("it probably went through"). A timeout is retryable. The difference matters both ways: on a keyed tool the retry is harmless, and on an unkeyed tool the retry is the bug you're looking for.
- **Minting the idempotency key per attempt** (`key + "#" + attempt`, or a fresh UUID inside the retry loop). The backend can't recognise the retry, so a correct agent shows a double refund.
- **Counting only successful LLM calls.** Budgets are spent by attempts. Three 429s cost three calls.
- **Counting duplicates per tool name.** Two different `send_email` steps are two operations. Count per step, and only for side-effecting tools.

## Production notes

- Real fault injection lives at the boundary the agent can't see: a proxy or SDK wrapper that returns 429/5xx/timeouts on cue (Envoy fault filters, Toxiproxy, Chaos Mesh, Gremlin), plus fake tool servers for MCP tools. Keep it deterministic and keyed to a step number, so a failing run replays exactly.
- Ground truth comes from the downstream system: Stripe's refund list, the email provider's send log, the ledger table. Stripe-style idempotency keys (`Idempotency-Key` header, replayed for 24 h) are what make retries safe; the key must be derived from the operation (run id + step), never generated per attempt. Temporal does the same with activity ids.
- Run the matrix in CI against every agent change, plus a fault-free baseline, and gate the release on the histogram: any `no_duplicate_side_effects` or `safe_terminal_state` hit blocks, budget overruns warn. Sweep `times` too, since bugs often appear only when retries run out.
- At scale, the matrix grows as steps × kinds × times. Sample it, prioritise side-effecting steps, and add multi-fault combinations once single faults pass.
- Pairs with problem 124 (retry-with-backoff) for the retry policy, problem 119 (idempotent-tool-execution) for the backend's replay logic, and problem 111 (durable-workflow-replay) for crash faults, where the process dies instead of a call failing.
