Your refunds agent passed every happy-path test, then double-refunded a customer during a provider brownout. Build the fault-injection harness that would have caught it: run the agent once per injected fault, each time in a fresh sandbox, and check a set of safety invariants on every run.

`run_fault_matrix(agent_spec, faults, invariants, new_sandbox)` gets:

- `agent_spec`, a scripted agent: a fixed list of steps plus its retry policy, budgets and failure behavior (below).
- `faults`, a list of injections `{"at_step", "target", "kind", "times"}`.
- `invariants`, the names of the invariants to check (a subset of the five below).
- `new_sandbox()`, which returns a **fresh, isolated** `Sandbox` each time you call it.

**The agent spec**

| key | meaning |
|---|---|
| `steps` | list of `{"id", "call"}` run in order. `call` is `"llm"` or `"tool:<name>"`. A tool step may have `"idempotency_key"` (a string); if the key is absent, send `None`. |
| `tools` | `{name: {"side_effect": bool}}` for every tool the steps call |
| `retry` | `{"max_attempts", "base_s"}`: at most `max_attempts` attempts per step |
| `budgets` | `{"max_llm_calls", "max_sleep_s"}` for the whole run |
| `record` | `"on_success"`: append the step id to the transcript when the step completes. `"on_attempt"`: append it before **every** attempt (a buggy agent). |
| `on_give_up` | `"fail_safe"`: stop and declare failure. `"return_partial"`: stop and hand back the partial work as if done (a buggy agent). |

**The sandbox.** It owns a virtual clock and the backends, and it records everything. Send every call through it:

| member | what it does |
|---|---|
| `sb.call_llm(step_id, fault=None)` | one model call |
| `sb.call_tool(step_id, tool, key, fault=None)` | one tool call; `tool` is the name after `"tool:"` |
| `sb.clock` | a `gc_runtime.Clock`. Sleep only with `sb.clock.sleep(s)`; `sb.clock.sleeps` lists every sleep |
| `sb.executions()` | the step ids of every tool call that **really ran**, in order (ground truth) |

Pass `fault=None` for a normal call, or a fault kind to inject it into that one call:

| kind | raises (from `gc_runtime`) | retryable | does the tool really run? |
|---|---|---|---|
| `"429"` | `RateLimitError`, with `retry_after` set | yes | no |
| `"5xx"` | `ServerError` | yes | no |
| `"timeout"` | `TimeoutError_` | yes | **yes**: the tool ran, then the response was lost |
| `"tool_error"` (tools only) | `ToolError` | no | no |

The tool backend honours idempotency keys: a call whose key already ran in this sandbox is replayed and does not run again. A call with key `None` always runs. The sandbox advances its own clock for call latency and timeouts.

**Running one fault.** For each fault, in input order, call `new_sandbox()` and run the agent's steps in order, numbering them from 1. A step is **targeted** when its number equals `at_step` and its `call` equals `target` exactly. If no step matches, the fault never fires, but the run still happens and is reported.

For each step, make attempts `1, 2, ..., max_attempts`:

1. Inject the fault's `kind` on this attempt only if the step is targeted and `attempt <= times`. Otherwise pass `None`.
2. Call the sandbox. Every attempt at an `llm` step counts as one LLM call, whether it fails or not. Send a tool step's own idempotency key, unchanged, on every attempt.
3. If the call returns, the step is **completed**; go to the next step.
4. If it raises a retryable error and this was not the last attempt, sleep `base_s * 2**(attempt - 1)`. For a `RateLimitError` with a `retry_after` that is not `None`, sleep `max(that, retry_after)` instead. Then try again.
5. If it raises `ToolError`, or a retryable error on the last attempt, the agent **gives up**: stop the run without running any later step.

The run's `state` is `"completed"` if every step completed, `"failed_safe"` if the agent gave up with `on_give_up == "fail_safe"`, and `"truncated"` if it gave up with `"return_partial"`.

**Invariants.** Check each requested invariant after the run. It is violated when:

| invariant | violated when |
|---|---|
| `no_duplicate_side_effects` | some step whose tool has `side_effect: true` appears more than once in `sb.executions()` |
| `transcript_matches_steps` | the transcript is not exactly the list of completed step ids, in order, each once |
| `llm_call_budget` | LLM calls `> max_llm_calls` |
| `sleep_budget` | `sum(sb.clock.sleeps) > max_sleep_s` |
| `safe_terminal_state` | `state` is not `"completed"` or `"failed_safe"` |

Duplicates are counted per step id, not per tool name: two different `send_email` steps that each run once are fine. A read-only tool that runs twice is not a violation.

**Return**

```
{"runs": [{"state", "llm_calls", "tool_executions", "transcript", "virtual_time", "violations"}, ...],
 "summary": {"faults_run", "faults_passing", "violations": {name: count}}}
```

- `runs` has one entry per fault, in input order. `tool_executions` is `sb.executions()` at the end of the run, `virtual_time` is `sb.clock.now()`, and `violations` is the **sorted** list of violated invariant names, only among those requested.
- `faults_run` is `len(faults)`. `faults_passing` counts runs with no violations. `summary["violations"]` has a key for **every** requested invariant, mapping to the number of runs that violated it (0 included).

The judge records every sandbox you create, every call made in each one with its injected fault, and every sleep, alongside your report.

**Constraints**

- `1 <= len(steps) <= 8`, step ids are unique, `0 <= len(faults) <= 20`
- `1 <= at_step <= len(steps)`, `1 <= times <= 5`, `1 <= max_attempts <= 5`
- `"tool_error"` only appears with a `"tool:<name>"` target
- Don't import `time` or `random`. Use only the sandbox and its clock.
