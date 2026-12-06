## 1. What the problem is really asking

A durable workflow engine makes one promise: if the worker dies at any moment, a new worker can pick up from the last checkpoint and the world ends up as if nothing happened. "Exactly-once" is easy to claim and hard to prove. The proof is a sweep: kill the worker at every point where it could die, resume, and check what went wrong each time.

You aren't writing the engine. You're writing the **test harness** around it, and to do that you simulate the engine precisely enough that its failure modes show up. Under the story, this is **a small deterministic simulator run `2n + 1` times**, with one rule that carries the whole problem: some state dies in a crash and some doesn't.

For each crash point the judge grades a row: where the resume started, which steps ran twice, which side effects really happened twice, which steps never ran at all, and whether the final output equals the no-crash baseline. Then it grades two summary lists: the steps that need an idempotency key, and the ones that are missing one. A harness that crashes in the wrong place, forgets that the downstream outlives the worker, or skips the last boundary produces a table that looks plausible and is wrong.

## 2. Understand the inputs before writing anything

| name | what it is | how you use it |
|---|---|---|
| `workflow["steps"]` | ordered steps: `name`, `side_effect`, `idempotency_key`, `results` | the engine runs them in order |
| `results` | scripted results; execution `c` returns `results[min(c, len - 1)]` | a second execution returns a *different* value, which is how a duplicate shows up in the output |
| `checkpoint_policy["every"]` | a checkpoint is due at step `i` when `(i + 1) % every == 0` | decides where the resume starts |
| `checkpoint_policy["write"]` | `"after_effect"` or `"before_effect"` | decides whether the due checkpoint is written after or before the downstream call |

Three details are easy to miss:

- **The downstream remembers.** Its per-step execution counters and its dedup store survive the crash. That's what makes a re-run keyless `send_receipt` return `msg_002` instead of `msg_001`, and what makes a re-run keyed `charge_card` a dedup hit.
- **A dedup hit is a call but not an execution.** `reexecuted` counts calls (the engine asked twice). `duplicated` counts real executions (the customer saw it twice). A keyed step can be re-executed without being duplicated.
- **`k = n` is a real crash point.** Every step has finished, but the steps after the last checkpoint are still only in memory. There is no `"after_effect"` row at `k = n`, so the table has `2n + 1` rows.

## 3. Trace Example 1 by hand

The workflow is `load_order` (a read), `charge_card` (keyed `A-1182:charge`), `send_receipt` (no key). The policy is `every = 1`, `write = "after_effect"`, so after each step's call the engine appends the result and writes `{"next_step": i + 1, ...}`.

The baseline is `['order A-1182: 1x LAMP-2, $84.00', 'ch_001', 'msg_001']`.

Take the row `k = 2, "after_effect"` step by step:

| phase | action | checkpoint store | downstream |
|---|---|---|---|
| run | call `load_order`, append, checkpoint | `next_step 1` | `load_order` executed once |
| run | call `charge_card`: key not stored, execute, store `A-1182:charge -> ch_001`; append, checkpoint | `next_step 2` | `charge_card` executed once |
| run | call `send_receipt`: no key, execute, returns `msg_001` | `next_step 2` | `send_receipt` executed once |
| crash | the worker dies before appending or checkpointing | `next_step 2` survives | everything survives |
| resume | start at 2 with `['order ...', 'ch_001']`; call `send_receipt`: execution 1 returns `msg_002` | | `send_receipt` executed twice |

`send_receipt` was called in both phases, so it's re-executed. It really executed twice, so it's duplicated. The final output ends in `msg_002`, so `output_matches` is `False`.

Compare `k = 1, "after_effect"`: the crash comes right after `charge_card`'s call, the resume starts at 1, and `charge_card` is called again. This time its key is in the dedup store, so the downstream returns `ch_001` without executing. The row shows `reexecuted: ['charge_card']`, `duplicated: []`, `output_matches: True`. That's exactly what an idempotency key is for.

Every `"before_effect"` row in Example 1 is clean: with a checkpoint after every step, the crash comes before step `k` has done anything, and the resume starts at `k`. The full result is `needs_key: ['charge_card', 'send_receipt']` and `missing_keys: ['send_receipt']`.

**Example 2 and the final boundary.** With `every = 2`, only step 1 (`issue_refund`) gets a checkpoint. The row `k = 3, "before_effect"` crashes after all three steps finished. The last checkpoint says `next_step 2`, so the resume calls `post_slack` again: `resumed_from: 2`, `reexecuted: ['post_slack']`, `duplicated: ['post_slack']`, `output_matches: False`. "Everything ran" isn't "everything is durable."

**Example 3 and lost steps.** With `write = "before_effect"`, the checkpoint is written before the call. In the row `k = 1, "before_effect"`, the checkpoint `{"next_step": 2, "outputs": ['T-88: ...', None]}` is written, then the worker dies before calling `issue_refund`. The resume starts at 2, and the refund never happens: `lost: ['issue_refund']`. Nothing is ever duplicated in this example, so `needs_key` is `[]`, but every row has `output_matches: False`, because each checkpoint holds `None` for a result that didn't exist yet when it was written.

## 4. Key idea: three kinds of state, and only one dies

| state | in your code | survives? |
|---|---|---|
| worker memory | local variables of the run: `outputs`, the loop index | no |
| checkpoint store | a dict created once per scenario | yes |
| downstream | execution counters and the dedup store, created once per scenario | yes |

Model the crash as a raised exception. That's the most faithful model there is: the exception unwinds the run, every local variable is gone, and whatever was written to the two durable dicts is still there for the resume. Create both durable dicts **once per scenario**, outside the run, and pass the same ones to the resume.

If you recreate the downstream for the resume, the bug is invisible on a quick look: a re-run step looks like its first execution, returns `results[0]`, and the output matches. That's the harness lying to you in exactly the way a mocked-out payment provider lies in a unit test.

## 5. Key idea: the key set is a union

An idempotency key changes only what happens to its own step: a dedup hit instead of a second execution. It never changes which steps the engine calls, because the call pattern depends only on the crash point and the checkpoints. So steps don't interact, and the minimal key set is per step:

- a side-effect step that is re-executed in some row duplicates in that row unless it has a key, so it **needs** one;
- a side-effect step that is never re-executed can't duplicate, so it doesn't.

Collect the side-effect steps from every row's `reexecuted` list, sort by position, and you have `needs_key`. Filter for `idempotency_key is None` and you have `missing_keys`. In "at-most-once every 2" this gives `['reserve_stock', 'create_shipment', 'update_crm']`: `charge_card` and `send_email` have their checkpoint written before their call, so they can be lost but never repeated.

## 6. Plan before you code

```
simulate(crash):
    fresh downstream, empty checkpoint store, call counts per phase
    run from 0 with crash; if it finishes, that's the baseline
    on Crash: read the checkpoint, run from next_step with its outputs, no crash
    return final outputs, resumed_from, downstream, call counts

sweep:
    baseline = simulate(None)
    for k in 0..n, mode in (before_effect, after_effect), skipping (n, after_effect):
        row from simulate((k, mode))
        add re-executed side-effect steps to the key set
    needs_key, missing_keys from the key set in workflow order
```

| `write` | step `i` in order |
|---|---|
| `"after_effect"` | crash check (before) → call → crash check (after) → append → checkpoint if due |
| `"before_effect"` | checkpoint if due → crash check (before) → call → crash check (after) → append |

## 7. Build it one piece at a time

**Step 1: the downstream call.** The counter is per step and lives in `world`, so it survives the crash. Only side-effect steps consult the dedup store.

```python
    def call(i):
        s = steps[i]
        key = s["idempotency_key"] if s["side_effect"] else None
        if key is not None and key in world["dedup"]:
            return world["dedup"][key]
        res = s["results"][min(world["executions"][i], len(s["results"]) - 1)]
        world["executions"][i] += 1
        if key is not None:
            world["dedup"][key] = res
        return res
```

**Step 2: the engine loop with crash checks.** Both crash checks sit around the call. Only the checkpoint write moves, depending on `write`. That one placement is the difference between at-least-once and at-most-once.

```python
            if due and write == "before_effect":
                store["checkpoint"] = {"next_step": i + 1, "outputs": outputs + [None]}
            if crash == (i, "before_effect"):
                raise Crash()
            runs[phase][i] += 1
            res = call(i)
            if crash == (i, "after_effect"):
                raise Crash()
```

The `"after_effect"` check comes after `call(i)` returns and before the append and the checkpoint. If you move it below the checkpoint write, you've made the effect and the checkpoint atomic, which no real system gives you for free.

**Step 3: the final boundary.** After the loop, one more check handles `k = n`. Without it, the crash at `n` never fires and the row looks clean.

```python
        if crash == (n, "before_effect"):
            raise Crash()
        return outputs
```

**Step 4: resume.** Copy the checkpoint's outputs (so the resume doesn't edit the stored list) and run with no crash.

```python
    cp = store["checkpoint"]
    start, outputs = (cp["next_step"], list(cp["outputs"])) if cp else (0, [])
    return run(start, outputs, 1, None), start, world, runs
```

## 8. Full solution

```python
# A crash is an exception: it unwinds the run and takes every local variable with it.
class Crash(Exception):
    pass  # no payload; the durable state is elsewhere


# One scenario: run until the crash, drop memory, resume from the last checkpoint.
def _simulate(steps, every, write, crash):
    n = len(steps)  # number of steps; crash point n is "after the last step"
    world = {"dedup": {}, "executions": [0] * n}  # the downstream: its memory outlives the worker
    store = {"checkpoint": None}  # the checkpoint store: also outlives the worker
    runs = [[0] * n, [0] * n]  # calls per step before the crash (0) and after it (1)

    # Ask the downstream to run step i; returns the result the engine sees.
    def call(i):
        s = steps[i]  # the step being called
        key = s["idempotency_key"] if s["side_effect"] else None  # only side effects dedup
        if key is not None and key in world["dedup"]:  # this key already ran once
            return world["dedup"][key]  # dedup hit: the first result, no new effect
        # The c-th execution returns results[c], repeating the last one when the list runs out.
        res = s["results"][min(world["executions"][i], len(s["results"]) - 1)]
        world["executions"][i] += 1  # a real execution happened
        if key is not None:  # remember it so a retry is a no-op
            world["dedup"][key] = res  # key -> first result
        return res  # the engine gets the result

    # The engine: run steps start..n-1, raising Crash at the injected point.
    def run(start, outputs, phase, crash):
        for i in range(start, n):  # steps in order
            due = (i + 1) % every == 0  # is a checkpoint due at this step?
            if due and write == "before_effect":  # at-most-once: mark done first
                # The result doesn't exist yet, so its slot is None.
                store["checkpoint"] = {"next_step": i + 1, "outputs": outputs + [None]}
            if crash == (i, "before_effect"):  # die right before the downstream call
                raise Crash()  # memory gone; store and world remain
            runs[phase][i] += 1  # the engine is calling step i in this phase
            res = call(i)  # the side effect (or read) happens here
            if crash == (i, "after_effect"):  # die after the effect, before recording it
                raise Crash()  # the effect happened; the engine never learns the result
            outputs = outputs + [res]  # record the result in worker memory
            if due and write == "after_effect":  # at-least-once: checkpoint after the effect
                store["checkpoint"] = {"next_step": i + 1, "outputs": list(outputs)}  # copy, not alias
        if crash == (n, "before_effect"):  # k = n: everything ran, completion not reported
            raise Crash()  # the steps after the last checkpoint will run again
        return outputs  # the run completed: its outputs are the final output

    try:  # first run, from scratch
        return run(0, [], 0, crash), None, world, runs  # no crash fired (the baseline)
    except Crash:  # the worker died
        pass  # fall through to the resume
    cp = store["checkpoint"]  # the last durable checkpoint, if any
    # Resume at next_step with a copy of the saved outputs, or from scratch with none.
    start, outputs = (cp["next_step"], list(cp["outputs"])) if cp else (0, [])
    return run(start, outputs, 1, None), start, world, runs  # no second crash


# The sweep: every crash point, both modes, plus the key set.
def sweep_crash_points(workflow, checkpoint_policy):
    steps = workflow["steps"]  # read-only: the judge checks we don't mutate it
    n = len(steps)  # crash points run 0..n
    every, write = checkpoint_policy["every"], checkpoint_policy["write"]  # the policy under test
    baseline = _simulate(steps, every, write, None)[0]  # the no-crash final output

    points = []  # one row per crash point
    needed = set()  # indices of side-effect steps re-executed somewhere
    for k in range(n + 1):  # include k = n, the final boundary
        for mode in ("before_effect", "after_effect"):  # before_effect first in each k
            if mode == "after_effect" and k == n:  # no step n, so no effect to crash after
                continue  # skip; 2n + 1 rows in total
            final, start, world, runs = _simulate(steps, every, write, (k, mode))  # one scenario
            reexec = [i for i in range(n) if runs[0][i] and runs[1][i]]  # called in both phases
            needed.update(i for i in reexec if steps[i]["side_effect"])  # these need a key
            points.append({  # the row the judge grades
                "k": k,  # crash point
                "mode": mode,  # crash mode
                "resumed_from": start,  # where the resume began
                "reexecuted": [steps[i]["name"] for i in reexec],  # dedup hits included
                # Real duplicate effects: the downstream executed a side-effect step twice.
                "duplicated": [steps[i]["name"] for i in range(n)
                               if steps[i]["side_effect"] and world["executions"][i] >= 2],
                "lost": [steps[i]["name"] for i in range(n) if runs[0][i] + runs[1][i] == 0],  # never called
                "output_matches": final == baseline,  # did the customer-visible result change?
            })
    needs_key = [steps[i]["name"] for i in sorted(needed)]  # workflow order
    missing = [steps[i]["name"] for i in sorted(needed) if steps[i]["idempotency_key"] is None]  # the fix list
    return {"baseline": baseline, "points": points, "needs_key": needs_key, "missing_keys": missing}  # the report
```

## 9. How the test cases map to the code

| test case | expected | what it checks |
|---|---|---|
| Example 1 | `send_receipt` duplicated at `k = 2` after_effect; `missing_keys: ['send_receipt']` | the after-effect crash, dedup hits vs real executions |
| Example 2 | `k = 3` re-runs and duplicates `post_slack` | `every > 1` and the final boundary |
| Example 3 | `lost` at each before_effect row with `k < 3`; `needs_key: []` | write-before-effect is at-most-once |
| every step keyed is clean | no duplicates, every output matches; `needs_key` has both steps, `missing_keys: []` | keyed steps still count as needing a key |
| nondeterministic read is re-run | `k = 1` after_effect: `output_matches: False` with no duplicate | re-run reads change the output too |
| uncheckpointed tail | `k = 4` after_effect and `k = 5` duplicate `send_email` and `update_crm` | a long window between checkpoints |
| at-most-once every 2 | `lost` on due steps, duplicates on the others; `needs_key: ['reserve_stock', 'create_shipment', 'update_crm']` | the checkpoint position decides which steps can repeat |
| no checkpoints at all | every resume starts at 0 | `every > n` |
| single step | 3 rows; the after_effect row duplicates `charge_card` | the smallest sweep |
| read-only workflow | `answer` re-run changes the output; `needs_key: []` | reads never need keys |
| eight step onboarding, eight step onboarding at-most-once | 17 rows each; `needs_key` of 5 and of 3 steps | everything together at full size |

## 10. Complexity

There are `2n + 1` scenarios, each running at most `2n` step calls plus building an output list of length `n`. Copying outputs on every append makes one scenario O(n²) in the worst case, so the sweep is O(n³) with `n ≤ 8`, which is trivial.

In production the cost is not the sweep, it's running the real engine `2n + 1` times per workflow per deploy. For long workflows you'd sample crash points, or crash only around side-effect steps and checkpoint writes, since a crash between two pure steps behaves like its neighbor. You'd also add crashes during the resume itself, which multiplies the space to about `n²` points.

## 11. If you got Wrong Answer

- **Every after_effect row looks like the before_effect row next to it, and Example 1 has `needs_key: []`.** Your crash fires before the downstream call in both modes. Put the after_effect check after `call(i)` returns.
- **after_effect rows have `resumed_from` one higher than expected and nothing re-executed.** You write the due checkpoint before raising, as if the effect and the checkpoint committed together. Raise first.
- **Duplicates never appear and every output matches, even in "single step".** Your resume uses a fresh downstream. Keep `world` across the crash.
- **Keyless steps are never duplicated, but keyed ones behave correctly.** You fall back to the step name as a dedup key. A keyless step has no protection.
- **Example 2's `k = 3` row is clean.** You treated the crash after the last step as harmless. Steps after the last checkpoint run again.
- **Example 3 has no lost steps.** You write the checkpoint after the crash check, so the before_effect crash in at-most-once mode never sees the checkpoint.

## 12. Follow-ups an interviewer might ask

- *How do you get exactly-once if the downstream has no idempotency keys?* Record the result durably before acting on it (an outbox), or make the effect check-then-act on a unique business key, such as one shipment per order id. If neither is possible, the honest answer is at-least-once plus reconciliation.
- *Why does the re-run model call matter if it has no side effect?* Its different answer flows into later steps, so the resumed run can take a different path. Durable engines record every nondeterministic result and replay it (problem 111, durable-workflow-replay).
- *How would the downstream implement the dedup store?* Key to fingerprint and result, with a TTL and conflicts on a reused key with different arguments (problem 119, idempotent-tool-execution).
- *What other faults should the harness inject?* Provider errors, timeouts and rate limits at each step, which is a different axis from crashes (problem 181, agent-fault-injection-matrix). Also partial checkpoint writes, and two workers resuming the same checkpoint.
- *Why not checkpoint after every step?* Each write is a round trip to durable storage. It's the safe default (LangGraph does it per node), but long cheap chains sometimes batch them, and this sweep shows you exactly which steps that exposes.
