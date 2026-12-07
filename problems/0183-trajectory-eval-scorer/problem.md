Your support agent's final answers look right in the nightly eval, but it reaches them with twice the tool calls and an occasional forbidden one. The eval only checks the final state. You're adding a trajectory scorer that grades *how* each run got there.

Implement `score_trajectories(runs, references, policy)`.

- `runs` is a list of recorded agent runs `{"id", "task", "calls", "final_state", "tokens"}`. `calls` is the ordered list of tool calls the agent made, each `{"name": str, "args": dict}`. `final_state` is a dict, `tokens` an int.
- `references` maps a task id to `{"required", "optional", "forbidden", "final_state", "budgets"}`. `required` and `optional` are lists of calls in the same `{"name", "args"}` shape, `required` in the order the task needs them. `forbidden` is a list of tool names. `budgets` is `{"max_calls": int, "max_tokens": int}`. Several runs can share one task.
- `policy` is `{"arg_keys": {tool_name: [arg names]}, "min_precision": float, "min_recall": float, "min_order": float}`.

**Call keys.** Compare calls only through their key. For a tool listed in `arg_keys`, keep only those args (skip any the call doesn't have); for any other tool, keep every arg. Then

```
key = name + " " + json.dumps(kept_args, sort_keys=True, separators=(",", ":"))
```

Build keys the same way for run calls and reference calls. So `issue_refund` with `arg_keys = ["order_id", "amount_cents"]` ignores a `request_id`, and key order never matters, at any depth.

**Per-run metrics.** Let `seq` be the run's call keys in order, and `req` the reference's required keys in order.

| metric | rule |
|---|---|
| `matched` | Required calls are a **multiset**: for each key, `min(count in seq, count in req)`, summed over keys. A required call listed twice must be made twice. |
| `optional` | Optional calls are a multiset too. For each key, the run's copies left after required matching are excused up to the key's count in `optional`. |
| `extra` | `len(seq) - matched - optional`. Forbidden calls are extra. |
| `precision` | `matched / (matched + extra)`. Optional calls are in neither part. `1.0` when `matched + extra == 0`. |
| `recall` | `matched / len(req)`. `1.0` when `req` is empty. |
| `order` | `LCS(req, seq) / len(req)`, where LCS is the length of the longest common subsequence of the two key lists (exact string equality). `1.0` when `req` is empty. |
| `loops` | The number of positions `i >= 1` with `seq[i] == seq[i - 1]`. Three identical calls in a row are 2 loops. Non-adjacent repeats are not loops. |
| `forbidden` | The number of calls whose **name** is in `forbidden`. |
| `over_calls` | `len(calls) > max_calls` |
| `over_tokens` | `tokens > max_tokens` |
| `outcome` | Every key of the reference `final_state` is in the run's `final_state` with an equal value (`==`). Extra keys in the run's state are ignored. |
| `trajectory` | `precision >= min_precision` and `recall >= min_recall` and `order >= min_order` and `forbidden == 0`. Budgets and loops are reported but do not gate. |

A run with no calls has `precision = 1.0`, and `recall = order = 0.0` unless `req` is empty.

Compute each ratio with one division and compare it to the threshold unrounded. Don't round anything you return; floats are compared with a relative tolerance of `1e-9`.

**Suite summary.** Over all runs, with `n = len(runs)`:

- `mean_precision`, `mean_recall`, `mean_order`, `mean_loops`, `mean_forbidden`: plain means over the runs.
- `outcome_pass_rate` and `trajectory_pass_rate`: the share of runs with `outcome` true, and with `trajectory` true.
- `over_budget_runs`: ids of runs with `over_calls` or `over_tokens`, in input order.
- `outcome_only_passes`: ids of runs whose `outcome` is true and whose `trajectory` is false, in input order. These are the runs a final-answer-only eval would have passed.

Return:

```
{
  "runs": [{"id", "matched", "optional", "extra", "precision", "recall", "order",
            "loops", "forbidden", "over_calls", "over_tokens", "outcome", "trajectory"}, ...],
  "summary": {"n_runs", "mean_precision", "mean_recall", "mean_order", "mean_loops", "mean_forbidden",
              "outcome_pass_rate", "trajectory_pass_rate", "over_budget_runs", "outcome_only_passes"}
}
```

`runs` is in input order, one entry per run. Counts are ints, flags are bools, and the means and rates are floats.

**Constraints**

- `1 <= len(runs) <= 100`, run ids are unique, and every `task` is a key of `references`
- `0 <= len(calls) <= 30`, `0 <= len(required) <= 10`
- No tool name is both forbidden and in `required` or `optional`
- `0 <= min_precision, min_recall, min_order <= 1`
- Args are JSON values: strings, integers, bools, lists and nested dicts. Numbers are integers (money is in cents), so `59` versus `59.0` never comes up.
