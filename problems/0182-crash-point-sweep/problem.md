Your workflow engine claims exactly-once resume. Prove it by killing it at every step boundary. Write the crash-point sweep that runs in CI before every engine release: it simulates the engine, kills the worker at every point, resumes it from the last durable checkpoint, and reports what went wrong.

`sweep_crash_points(workflow, checkpoint_policy)` gets:

- `workflow = {"steps": [...]}`, an ordered list of `n` steps. Each step is `{"name", "side_effect", "idempotency_key", "results"}`. `side_effect` is a bool. `idempotency_key` is a string or `None`, and is always `None` when `side_effect` is false. `results` is a non-empty list of scripted results.
- `checkpoint_policy = {"every": E, "write": W}`. A checkpoint is due at step `i` (0-indexed) when `(i + 1) % E == 0`. `W` is `"after_effect"` or `"before_effect"` and says when the due checkpoint is written.

**The world.** A scenario has three pieces of state. Only the first one dies in a crash.

| state | holds | survives a crash? |
|---|---|---|
| worker memory | the outputs list so far, the current step | no |
| checkpoint store | the last checkpoint written, `{"next_step": j, "outputs": [...]}` with `len(outputs) == j` | yes |
| downstream | for each step, how many times it really executed; a dedup store `key -> result` | yes |

**Running step `i`.** A *call* of step `i` asks the downstream to run it:

| step | what the downstream does | returns |
|---|---|---|
| side effect, key present in the dedup store | nothing (a dedup hit; no new execution) | the stored result |
| anything else | executes it: the `c`-th execution (from 0) returns `results[min(c, len(results) - 1)]`; if the step has a key, store `key -> result` | that result |

Keys are unique across steps. Non-side-effect steps (reads, model calls) execute on every call; their later `results` model nondeterminism.

**The engine** runs steps `start, ..., n - 1` with an outputs list, then reports completion. For each step `i`:

| `write` | order of actions in step `i` |
|---|---|
| `"after_effect"` | call the downstream; append the result to outputs; if due, write `{"next_step": i + 1, "outputs": outputs}` |
| `"before_effect"` | if due, write `{"next_step": i + 1, "outputs": outputs + [None]}` (the result doesn't exist yet); call the downstream; append the result |

**Crash points.** For `k` in `0..n` there are up to two crashes:

| mode | where the worker dies |
|---|---|
| `"before_effect"`, `k < n` | inside step `k`, immediately before its downstream call. With `write = "before_effect"` the due checkpoint for `k` has already been written. |
| `"before_effect"`, `k = n` | after step `n - 1` has finished, before the engine reports completion |
| `"after_effect"`, `k < n` | inside step `k`, immediately after its downstream call returns, before anything else in step `k`. There is no `"after_effect"` row for `k = n`. |

**A scenario** starts from a fresh downstream and an empty checkpoint store. Run the engine from step 0 until the crash. Drop worker memory. Resume: if a checkpoint exists, start at its `next_step` with a copy of its `outputs`; otherwise start at 0 with `[]`. Run to completion with no further crash. The *final output* is the outputs list at completion. The *baseline* is the final output of a scenario with no crash.

**Report.** Return a dict:

| key | value |
|---|---|
| `"baseline"` | the no-crash final output |
| `"points"` | one row per crash point, ordered by `k`, then `"before_effect"` before `"after_effect"`: `2n + 1` rows |
| `"needs_key"` | names of side-effect steps that are re-executed in at least one row, in workflow order |
| `"missing_keys"` | the subset of `needs_key` whose `idempotency_key` is `None`, in workflow order |

Each row is:

| field | value |
|---|---|
| `"k"`, `"mode"` | the crash point |
| `"resumed_from"` | the step the resume started at (`next_step`, or 0 with no checkpoint) |
| `"reexecuted"` | names of steps called both before and after the crash, dedup hits included, in workflow order |
| `"duplicated"` | names of side-effect steps the downstream really executed two or more times, in workflow order |
| `"lost"` | names of steps never called in the scenario, in workflow order |
| `"output_matches"` | whether the final output equals the baseline |

`needs_key` is the minimal set of steps that need an idempotency key for the sweep to have no duplicated side effects. It includes steps that already have a key: dropping that key would make the sweep dirty. Don't mutate `workflow`.

**Constraints**

- `1 <= n <= 8`, step names are unique, `1 <= E <= 8` (`E > n` means no checkpoint is ever written)
- Each step has 1 to 3 `results`, which are JSON values and never `None`
- Don't import `time` or `random`. The sweep must be deterministic.
