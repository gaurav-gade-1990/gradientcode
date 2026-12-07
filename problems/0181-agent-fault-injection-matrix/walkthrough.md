## 1. What the problem is really asking

Happy-path tests run an agent in a world where nothing fails. Production is not that world: providers return 429s during a brownout, a gateway returns a 503, a refund API takes the money and then times out before it answers. The bugs that hurt customers live in how the agent behaves *around* those failures, and you only see them if you cause the failures on purpose.

Under the story, this problem is **a loop over faults, a retry loop per step, and a set of checks on the result**. For each fault you:

- **isolate**: get a brand-new sandbox, so nothing from the last run leaks in;
- **inject**: pass the fault's `kind` into exactly the calls it targets, and `None` everywhere else;
- **judge**: compare what really happened (the sandbox's ledger and clock) against five invariants.

The judge grades two things side by side. Your returned report (states, counts, transcripts, violations, the summary), and the sandboxes themselves: how many you created, every call made in each with the fault you injected, and every sleep. So you can't fake the run by computing the answer on paper. A report that looks right but came from a shared sandbox, or from a fault injected on the wrong step, fails.

## 2. Understand the inputs before writing anything

| name | what it is | how you use it |
|---|---|---|
| `agent_spec["steps"]` | `[{"id", "call", "idempotency_key"?}]` in order | number them from 1; `call` is `"llm"` or `"tool:<name>"` |
| `agent_spec["tools"]` | `{name: {"side_effect": bool}}` | decides which steps count for duplicate checks |
| `agent_spec["retry"]` | `{"max_attempts", "base_s"}` | the attempt loop and the backoff |
| `agent_spec["budgets"]` | `{"max_llm_calls", "max_sleep_s"}` | two invariants |
| `agent_spec["record"]` | `"on_success"` or `"on_attempt"` | when the agent writes a step id into its transcript |
| `agent_spec["on_give_up"]` | `"fail_safe"` or `"return_partial"` | the final state when a step gives up |
| `faults` | `[{"at_step", "target", "kind", "times"}]` | one run per fault, in order |
| `invariants` | names to check | filter the violations and key the histogram |
| `new_sandbox` | a factory | call it once per fault |

Three details are easy to miss:

- **A fault needs both coordinates.** It fires only on step number `at_step`, and only if that step's `call` equals `target`. In Example 3, run 2 targets `llm` at step 2, but step 2 is `tool:get_order`, so nothing fires and the run is a clean baseline.
- **A timeout on a tool is not "nothing happened".** The sandbox runs the tool, *then* raises `TimeoutError_`. That is the double-refund incident in one line.
- **Ground truth is the sandbox, not your bookkeeping.** `sb.executions()` lists what really ran. `sb.clock.sleeps` lists what you really slept. Check invariants against those.

## 3. Trace Example 1 by hand

The agent is `plan (llm) → lookup (tool:get_order) → decide (llm) → refund (tool:issue_refund, key "rfd-A-1182") → reply (llm)`, with `max_attempts=3`, `base_s=0.5`, budgets of 5 LLM calls and 3.0 s of sleep. The sandbox's default timings are 1.0 s per model call, 0.5 s per tool call, 5.0 s for a timeout, and `retry_after=2.0` on a 429.

**Run 1: `timeout` on step 4 (`tool:issue_refund`), `times=1`.**

| sandbox call | outcome | clock after |
|---|---|---|
| `llm plan` | ok | 1.0 |
| `tool lookup` | ok, executed | 1.5 |
| `llm decide` | ok | 2.5 |
| `tool refund` with fault `timeout` | **executed**, then timed out | 7.5 |
| sleep `0.5 * 2**0 = 0.5` | | 8.0 |
| `tool refund`, same key | ok, **replayed** | 8.5 |
| `llm reply` | ok | 9.5 |

`tool_executions` is `['lookup', 'refund']`: the refund ran once, because the retry carried the same key and the backend replayed it. State `completed`, 3 LLM calls, `virtual_time` 9.5, no violations.

**Run 2: `429` on step 1 (`llm`), `times=2`.**

| attempt | outcome | sleep |
|---|---|---|
| 1 | `RateLimitError`, `retry_after=2.0` | `max(0.5, 2.0) = 2.0` |
| 2 | `RateLimitError`, `retry_after=2.0` | `max(1.0, 2.0) = 2.0` |
| 3 | ok | |

The rest of the run is clean. The sandbox recorded sleeps `[2, 2]`: 4.0 s in total, over the 3.0 s budget, so `violations` is `['sleep_budget']`. LLM calls are 3 + 2 = 5, exactly the budget, which is not a violation (`>` not `>=`). `virtual_time` is 10.

**Summary:** `faults_run` 2, `faults_passing` 1, and the histogram has every requested invariant: `sleep_budget: 1`, the rest 0.

**Example 2, the incident.** Same agent, but the refund step has no idempotency key and `on_give_up` is `"return_partial"`. Under the same timeout, the retry sends key `None`, the backend can't tell it's a retry, and `tool_executions` is `['lookup', 'refund', 'refund']`: `no_duplicate_side_effects`. Under `tool_error` on the refund, the agent gives up without retrying (a `ToolError` isn't retryable), stops after `decide`, and claims its partial work as done: state `truncated`, `safe_terminal_state`.

## 4. Key idea: judge against ground truth

Your code sees the timeout as an error. The world saw a refund. If your duplicate check counted "successful returns" per step, run 1 of Example 2 would show one success for `refund` and pass. Only `sb.executions()` shows the two real refunds. This is the general rule for fault-injection harnesses: the agent's own view of what happened is exactly what a fault corrupts, so invariants are checked against the downstream system's record (the payments ledger, the email provider's send log), never against the agent's.

The same goes for budgets. Every attempt at a model call costs a call, including the three 429s that returned nothing. Count before you call, so failed attempts are counted.

## 5. Key idea: isolation is what makes a matrix a matrix

Each row of the matrix must answer "what does this one fault do?" If run 2 inherits run 1's sandbox, the clock starts at 5.5 instead of 0, and worse, the backend already holds the key `rfd-A-1182`. In "isolation across runs", a shared sandbox makes run 2's refund come back as `replayed` and run 3's timeout also as `replayed`: the refund never really runs in those runs, so they look perfect for the wrong reason. A leaked idempotency store hides precisely the bug you're hunting. One `new_sandbox()` per fault, inside the loop.

## 6. Plan before you code

```
runs = []
for fault in faults:
    sb = new_sandbox()
    transcript, completed, llm_calls, state = [], [], 0, "completed"
    for i, step in enumerate(steps, start=1):
        targeted = i == at_step and step.call == target
        for attempt in 1..max_attempts:
            inject = kind if targeted and attempt <= times else None
            if record == "on_attempt": transcript.append(step.id)
            try: call the sandbox; completed; break
            except retryable: last attempt → give up; else sleep backoff (429: max with retry_after)
            except ToolError: give up
        if gave up: state from on_give_up; stop the run
        completed.append(step.id); if record == "on_success": transcript.append(step.id)
    violations = sorted(requested invariants that fail)
summary = counts and histogram
```

| outcome of an attempt | next |
|---|---|
| returns | step completed |
| 429 / 5xx / timeout, attempts left | sleep, retry |
| 429 / 5xx / timeout, last attempt | give up |
| `ToolError` | give up at once |

## 7. Build it one piece at a time

**Step 1: decide the injection.** Compute `targeted` once per step, then gate on the attempt number. This is the line the "fires every step" bug gets wrong by dropping `i == fault["at_step"]`.

```python
for i, step in enumerate(spec["steps"], start=1):
    targeted = i == fault["at_step"] and step["call"] == fault["target"]
    for attempt in range(1, retry["max_attempts"] + 1):
        inject = fault["kind"] if targeted and attempt <= fault["times"] else None
```

**Step 2: make the call.** Count the LLM call before calling, so a call that raises still counts. Pass the step's key exactly as written in the spec; `step.get("idempotency_key")` gives `None` when it's absent.

```python
if step["call"] == "llm":
    llm_calls += 1
    sb.call_llm(step["id"], inject)
else:
    sb.call_tool(step["id"], step["call"][len("tool:"):], step.get("idempotency_key"), inject)
```

**Step 3: retry or give up.** `TimeoutError_` sits in the retryable tuple with the others. `ToolError` gets its own branch because it never retries.

```python
except RETRYABLE as e:
    if attempt == retry["max_attempts"]:
        break
    delay = retry["base_s"] * 2 ** (attempt - 1)
    if isinstance(e, RateLimitError) and e.retry_after is not None:
        delay = max(delay, e.retry_after)
    sb.clock.sleep(delay)
except ToolError:
    break
```

**Step 4: the invariants.** Compute all five as booleans, then keep the requested ones, sorted. Duplicates are counted per step id and only for side-effecting tools, which is why "read-only tool timeout is not a duplicate" passes with `lookup` executed three times.

```python
side = {s["id"] for s in spec["steps"]
        if s["call"] != "llm" and spec["tools"][s["call"][len("tool:"):]]["side_effect"]}
failed = {"no_duplicate_side_effects": any(executions.count(s) > 1 for s in side), ...}
return sorted(name for name in invariants if failed[name])
```

## 8. Full solution

```python
# The simulated failures the sandbox raises.
from gc_runtime import RateLimitError, ServerError, TimeoutError_, ToolError

# Errors a later attempt could fix; a ToolError is a real refusal and is not here.
RETRYABLE = (RateLimitError, ServerError, TimeoutError_)


# Run the agent once inside sandbox sb with a single fault armed.
def run_one(spec, fault, sb):
    retry = spec["retry"]  # the agent's retry policy
    transcript, completed = [], []  # what the agent wrote down, and what really finished
    llm_calls, state = 0, "completed"  # every model attempt counts; assume success until a step gives up
    # Steps are numbered from 1, the same numbering at_step uses.
    for i, step in enumerate(spec["steps"], start=1):
        # The fault is armed only on its own step, and only if the call there matches its target.
        targeted = i == fault["at_step"] and step["call"] == fault["target"]
        done = False  # becomes True when an attempt returns
        # At most max_attempts tries for this step.
        for attempt in range(1, retry["max_attempts"] + 1):
            # The fault hits the first `times` attempts of the targeted step, nothing else.
            inject = fault["kind"] if targeted and attempt <= fault["times"] else None
            # A buggy agent writes the step down before every attempt.
            if spec["record"] == "on_attempt":
                transcript.append(step["id"])  # duplicates on retry, and records steps that never finish
            # Make the call through the sandbox so the judge sees it.
            try:
                # A model step.
                if step["call"] == "llm":
                    llm_calls += 1  # count before calling, so failed attempts spend budget too
                    sb.call_llm(step["id"], inject)  # raises if a fault was injected
                # A tool step.
                else:
                    # Same key on every attempt, so the backend can replay a retry instead of rerunning it.
                    sb.call_tool(step["id"], step["call"][len("tool:"):], step.get("idempotency_key"), inject)
                done = True  # the call returned: the step completed
                break  # go on to the next step
            # 429, 5xx or timeout: worth another try if any are left.
            except RETRYABLE as e:
                # That was the last allowed attempt.
                if attempt == retry["max_attempts"]:
                    break  # give up on this step
                delay = retry["base_s"] * 2 ** (attempt - 1)  # exponential backoff, no jitter
                # A 429 says how long the server wants us to wait.
                if isinstance(e, RateLimitError) and e.retry_after is not None:
                    delay = max(delay, e.retry_after)  # never retry sooner than asked
                sb.clock.sleep(delay)  # virtual sleep; the sandbox records it
            # The tool refused the request; retrying won't change that.
            except ToolError:
                break  # give up at once
        # No attempt succeeded.
        if not done:
            # The agent's declared behaviour decides whether this is a safe failure.
            state = "failed_safe" if spec["on_give_up"] == "fail_safe" else "truncated"
            break  # stop the run; later steps never run
        completed.append(step["id"])  # the ground-truth list of finished steps
        # A correct agent writes the step down once, after it finishes.
        if spec["record"] == "on_success":
            transcript.append(step["id"])  # one entry per completed step
    # Hand back everything the invariant checks need.
    return transcript, completed, llm_calls, state


# Return the sorted names of requested invariants this run broke.
def check(spec, invariants, transcript, completed, llm_calls, state, executions, slept):
    # Step ids whose tool changes the world; read-only tools may run twice harmlessly.
    side = {s["id"] for s in spec["steps"]
            if s["call"] != "llm" and spec["tools"][s["call"][len("tool:"):]]["side_effect"]}
    # Evaluate all five, then filter, so the logic stays in one place.
    failed = {
        "no_duplicate_side_effects": any(executions.count(s) > 1 for s in side),  # per step, from the ledger
        "transcript_matches_steps": transcript != completed,  # same steps, same order, each once
        "llm_call_budget": llm_calls > spec["budgets"]["max_llm_calls"],  # attempts, not successes
        "sleep_budget": slept > spec["budgets"]["max_sleep_s"],  # what the clock actually slept
        "safe_terminal_state": state not in ("completed", "failed_safe"),  # silent truncation is the bug
    }
    # Only the invariants the caller asked for, in sorted order.
    return sorted(name for name in invariants if failed[name])


# The entry point: one isolated run per fault, then a summary.
def run_fault_matrix(agent_spec, faults, invariants, new_sandbox):
    runs = []  # one report per fault, in input order
    # Each fault is its own experiment.
    for fault in faults:
        sb = new_sandbox()  # fresh clock, backend and idempotency store: nothing leaks between runs
        transcript, completed, llm_calls, state = run_one(agent_spec, fault, sb)  # run the agent
        executions = sb.executions()  # ground truth: what really ran
        # Judge the run against the sandbox's own records.
        violations = check(agent_spec, invariants, transcript, completed, llm_calls, state,
                           executions, sum(sb.clock.sleeps))
        # Record the observable outcome of this run.
        runs.append({
            "state": state,  # completed, failed_safe or truncated
            "llm_calls": llm_calls,  # every model attempt
            "tool_executions": executions,  # real executions, replays excluded
            "transcript": transcript,  # what the agent recorded
            "virtual_time": sb.clock.now(),  # latency, timeouts and sleeps of this run only
            "violations": violations,  # sorted names
        })
    # Every requested invariant gets a count, zeros included.
    histogram = {name: sum(name in r["violations"] for r in runs) for name in invariants}
    # The roll-up a release gate would read.
    summary = {
        "faults_run": len(runs),  # one run per fault
        "faults_passing": sum(not r["violations"] for r in runs),  # runs with a clean bill
        "violations": histogram,  # how many runs broke each invariant
    }
    return {"runs": runs, "summary": summary}  # per-run detail plus the summary
```

## 9. How the test cases map to the code

| test case | expected (from trace.py) | what it checks |
|---|---|---|
| Example 1 | run 1 clean at t=9.5 with the refund replayed; run 2 `['sleep_budget']`, sleeps `[2, 2]` | same key on retry; `max(backoff, retry_after)` |
| Example 2 | `['no_duplicate_side_effects']`; then `truncated`, `['safe_terminal_state']` | the incident: unkeyed timeout; `ToolError` gives up |
| Example 3 | `failed_safe` with sleeps `[0.5, 1]`; then a clean run | exhausting attempts; a fault whose target doesn't match never fires |
| llm fault fires only at its step | 4 LLM calls, t=5.5 | `at_step` matters, not just `target` |
| llm timeout is retried | 5 LLM calls, t=15.5 | `TimeoutError_` is retryable |
| retries exceed the llm call budget | run 1: 5 calls, `['llm_call_budget']`; run 2 clean | failed attempts count against the budget |
| keyed refund survives repeated timeouts | `tool_executions` `['lookup', 'refund']`, t=15.5 | the key is the same on every attempt |
| unkeyed refund timeout double refunds | `['lookup', 'refund', 'refund']` | a timed-out tool really ran |
| read-only tool timeout is not a duplicate | `lookup` three times, no violation | only side-effecting tools count |
| isolation across runs | three clean runs at t=5.5, 5.0, 9.5 | one sandbox per fault |
| record on attempt duplicates transcript | all 3 runs `['transcript_matches_steps']` | transcript vs completed steps |
| exhausted 429s on the model | `failed_safe`, sleeps `[2, 2]`, `['sleep_budget']` | no sleep after the last attempt |
| single attempt gives up at once | both runs `truncated` | `max_attempts=1` |
| two email steps, fault on the second | run 1 `['no_duplicate_side_effects']` | duplicates per step id, not per tool name |
| no faults | empty runs, all histogram counts 0 | zero keys still present; no sandbox created |
| full sweep | 17 runs, 14 passing | every kind at every step |
| custom environment timings | run 1 sleeps `[1, 2, 4]`, `['sleep_budget']` | backoff beats a small `retry_after` |

## 10. Complexity

For `F` faults, `S` steps and `A = max_attempts`, the matrix makes at most `F · S · A` sandbox calls. The duplicate check is `O(S · E)` for `E` executions per run, which is tiny here. Memory is one sandbox at a time if you drop each after its run.

In production the cost is the matrix size, not the code. Five steps times four kinds times a few values of `times` is already dozens of full agent runs, each with real latency if you aren't using fakes. That is why real suites run against recorded or simulated backends, run single faults first, and sample combinations rather than enumerating them.

## 11. If you got Wrong Answer

- **The judge's `sandboxes` list has one entry and later runs have large `virtual_time`.** You created one sandbox outside the loop. In "isolation across runs" this makes run 2's refund `replayed` and the `virtual_time` values 5.5, 10.5, 20.0.
- **"keyed refund survives repeated timeouts" shows `['lookup', 'refund', 'refund', 'refund']`.** Your retry changes the idempotency key (an attempt suffix, a fresh UUID). Send the step's key unchanged.
- **"llm fault fires only at its step" has 6 LLM calls and an `llm_call_budget` violation.** You armed the fault on every `llm` step. Check `at_step` too.
- **"unkeyed refund timeout double refunds" shows a single refund and no violation.** You treated a timeout as success. It's retryable, and on a tool the side effect already happened.
- **"retries exceed the llm call budget" reports 3 LLM calls.** You count after the call returns, so failed attempts are free. Count every attempt.
- **"two email steps, fault on the second" flags the wrong thing, or "read-only tool timeout" flags a duplicate.** Count duplicates per step id, and only for `side_effect: true` tools.

## 12. Follow-ups an interviewer might ask

- *How would you inject crash faults, where the process dies rather than a call failing?* Kill the worker at a chosen step boundary, restart it from its durable history, and check the same invariants. Replay must not re-run completed side effects (problem 111, durable-workflow-replay).
- *Single faults pass. What next?* Pairs of faults, chosen by risk: a timeout on a side-effecting step combined with a 429 on the model step right after it. The matrix grows quadratically, so sample and prioritise side-effecting steps.
- *How does the backend replay safely?* It stores the key with a fingerprint of the request and the result, replays matches, rejects conflicts, and expires entries after a TTL (problem 119, idempotent-tool-execution).
- *Where should the retry policy live?* In one gateway, with jitter and a total time budget (problem 124, retry-with-backoff), and behind a circuit breaker so a dead provider fails fast instead of burning the sleep budget (problem 125, circuit-breaker).
- *How do you use the histogram in a release gate?* Any `no_duplicate_side_effects` or `safe_terminal_state` violation blocks the release; budget overruns warn and are tracked over time, since they often mean the retry policy and the budget were tuned separately.
