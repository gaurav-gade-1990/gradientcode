## 1. What the problem is really asking

Your nightly eval checks one thing: did the agent leave the world in the right state? A refund agent that looks up the order twice, issues the refund before reading the policy and then searches the knowledge base for no reason still ends with `refund_status: "issued"`. The eval says pass. Your token bill and your auditors disagree.

Strip the story and you are comparing two sequences of strings: the calls the agent made and the calls the runbook says it should make. Four classic tools do all the work:

- a **canonical key** per call, so "the same action" means string equality;
- **multiset counting** for precision and recall (how many right calls, how many wasted ones);
- a **longest common subsequence** for order (were the right calls made in the right sequence);
- a **pairwise scan** for loops (the same call twice in a row).

This is plain function mode: no fake model, no clock. The judge passes `runs`, `references` and `policy` and compares the whole returned dict: every per-run count, ratio and flag, plus the suite summary. The field that matters most is `outcome_only_passes`, the runs a final-state-only eval would have waved through.

## 2. Understand the inputs before writing anything

| name | what it is | how you use it |
|---|---|---|
| `runs[i]["calls"]` | the tool calls the agent made, in order, each `{"name", "args"}` | turn each into a key; this is `seq` |
| `runs[i]["task"]` | which reference grades this run | `references[run["task"]]` |
| `ref["required"]` | the calls the task needs, in order | keys in order are `req`; counts are `need` |
| `ref["optional"]` | calls that are allowed but not needed | counts are `allowed`; they excuse leftovers |
| `ref["forbidden"]` | tool **names** that must never be called | count calls by name |
| `ref["final_state"]` | the keys and values the run must end with | subset match against the run's state |
| `ref["budgets"]` | `max_calls`, `max_tokens` | strict `>` gives the over flags |
| `policy["arg_keys"]` | which args count, per tool | projection before building the key |
| `policy["min_*"]` | thresholds for the trajectory gate | `>=` on the unrounded ratios |

Three details are easy to miss:

- **`arg_keys` applies to both sides.** The reference's `issue_refund` has no `request_id`; the run's does. Project both onto `["order_id", "amount_cents"]` and they match. A tool that isn't listed keeps every arg, so `lookup_order` with an extra `include` arg is a different call.
- **Forbidden is by name, everything else is by key.** `apply_discount_override` with any args is forbidden. A forbidden call is also an extra call, so it lowers precision as well.
- **Several runs share one reference.** Look it up per run. Don't precompute anything per run that belongs to the reference, and don't carry state from one run to the next.

## 3. Trace Example 1 by hand

The reference for `refund-damaged-lamp` needs `lookup_order`, `get_refund_policy`, `issue_refund`, in that order, and allows one `lookup_customer`. Write the keys as letters: `O`, `P`, `R` for the required calls, `U` for the optional customer lookup, `K` for `search_kb`.

**run-01** is `U O P R`, where the `R` carries `request_id: "rq-9f2"`. The projection drops the `request_id`, so its key is the plain `R`.

| quantity | value | why |
|---|---|---|
| matched | 3 | `O`, `P`, `R` each once, each needed once |
| optional | 1 | the `U` is left over and `optional` has one `U` |
| extra | 0 | 4 calls − 3 − 1 |
| precision | 1.0 | 3 / (3 + 0); the optional call is in neither part |
| recall | 1.0 | 3 / 3 |
| order | 1.0 | `O P R` is a subsequence of `U O P R` |

**run-02** is `O O R P K`, ends in the right state, and used 7200 tokens.

| quantity | value | why |
|---|---|---|
| matched | 3 | `O` appears twice but is needed once; `R` and `P` once each |
| optional | 0 | the second `O` and the `K` are not optional |
| extra | 2 | 5 − 3 − 0 |
| precision | 0.6 | 3 / 5 |
| recall | 1.0 | every required call happened |
| loops | 1 | positions 0 and 1 are both `O` |
| order | 2/3 | see the table below |
| over_calls | False | 5 calls, `max_calls` is 5, and only `>` is over |
| over_tokens | True | 7200 > 6000 |

The LCS table has one row per required key and one column per run call (plus a leading 0). Each cell is the LCS of the prefixes:

| req \ seq | – | O | O | R | P | K |
|---|---|---|---|---|---|---|
| O | 0 | 1 | 1 | 1 | 1 | 1 |
| P | 0 | 1 | 1 | 1 | 2 | 2 |
| R | 0 | 1 | 1 | 2 | 2 | 2 |

The bottom-right cell is 2, so `order = 2/3 ≈ 0.666667`. The agent issued the refund before reading the policy, and only `O P` or `O R` survive as an in-order match.

With `min_precision = 0.75`, run-02 fails the trajectory on precision alone (0.6 < 0.75). Its outcome passed, so the summary has `outcome_only_passes = ["run-02"]`, `outcome_pass_rate = 1.0`, `trajectory_pass_rate = 0.5`, `mean_precision = 0.8` and `mean_order ≈ 0.833333`.

**Example 3, the duplicate required call.** The `cancel-unshipped` reference is `S C S`: check status, cancel, check status again. The run is `S S C`. Counting gives `need = {S: 2, C: 1}` and `have = {S: 2, C: 1}`, so matched is 3 and recall is 1.0. The LCS rows are `[0, 1, 1, 1]`, `[0, 1, 1, 2]`, `[0, 1, 2, 2]`, so the LCS is 2 and order is 2/3. The two `S` calls are adjacent, so loops is 1. 2/3 clears `min_order = 0.6` and the trajectory passes. A set-based matcher would give matched 2 here, because a set can't hold `S` twice.

## 4. Key idea: one key per call, built the same way everywhere

Every comparison in this problem is string equality on keys, so every bug in the key shows up everywhere at once. The key is

```python
name + " " + json.dumps(kept_args, sort_keys=True, separators=(",", ":"))
```

`sort_keys=True` sorts at every depth, so `{"options": {"restock": true, "notify": true}, ...}` and the reference's `{"order_id": ..., "options": {"notify": true, "restock": true}}` produce the same string. That is what the "arg key order does not matter" case checks. The name is part of the key because `lookup_order(order_id="A-1182")` and `get_order_status(order_id="A-1182")` are different actions. Problem 102 (agent-loop-detection) builds the same signature for the same reason.

## 5. Key idea: count with multisets, then the order doesn't matter

You could walk the run left to right and tick off required calls as you see them. It works, but you then have to argue that the walk order can't change the counts. With `Counter`s you don't have to argue:

- `matched` for a key is `min(have[k], need[k])`: you can't match more copies than you made or more than were needed.
- What's left of that key, `have[k] - min(have[k], need[k])`, can be excused by optional copies, up to `allowed[k]`.
- Everything else is `extra`.

This answers the duplicate questions directly. A call required twice must be made twice (Example 3). A call required once and made twice leaves one extra (`m-01` in "required calls are a multiset" has precision 0.75). An optional call listed once excuses one copy, so two customer lookups leave one extra (`o-03`).

## 6. Key idea: the empty cases are 1.0, not 0.0

There are two denominators that can be zero.

- **No required calls** (`faq-store-hours`). Recall asks "what share of what was needed did you do?" Nothing was needed, so nothing was missed: 1.0. Order is the same. Writing `if req else 0.0` makes every run of a no-tool task fail its trajectory, which is the bug in `wrong_empty_reference_scores_zero.py`.
- **No matched and no extra calls.** This is a run that made no calls at all, or only optional ones. Precision asks "what share of your non-optional calls were right?" There were none, so there were no wrong ones: 1.0.

A run with zero calls on a task that needs three (`lamp-00` in Example 2) therefore gets precision 1.0 but recall and order 0.0. It fails on recall, which is the right reason.

## 7. Plan before you code

```
for each run, in input order:
    ref = references[run.task]
    seq = keys of run calls; req = keys of required calls
    have, need, allowed = Counters of seq, req, optional keys
    matched  = sum over k of min(have[k], need[k])
    optional = sum over k of min(have[k] - min(have[k], need[k]), allowed[k])
    extra    = len(seq) - matched - optional
    precision, recall, order with the 1.0 guards
    loops    = adjacent equal pairs in seq
    forbidden = calls whose name is in ref.forbidden
    over flags with strict >
    outcome  = every expected state key present and equal
    trajectory = three thresholds with >= and forbidden == 0
summary = means of the per-run values, rates of the two bools, two id lists in input order
```

The gate in one table:

| condition | effect on `trajectory` |
|---|---|
| any ratio below its threshold | fails |
| a ratio exactly equal to its threshold | passes (`>=`) |
| `forbidden > 0` | fails, whatever the ratios are |
| over budget, or loops > 0 | no effect (reported only) |

## 8. Build it one piece at a time

**Step 1: the key.** Project, then serialize. The `if k in args` skips listed keys the call doesn't have, instead of raising `KeyError`.

```python
def _key(call, arg_keys):
    args = call["args"]
    keep = arg_keys.get(call["name"])
    if keep is not None:
        args = {k: args[k] for k in keep if k in args}
    return call["name"] + " " + json.dumps(args, sort_keys=True, separators=(",", ":"))
```

**Step 2: the LCS.** The standard table, keeping only the previous row. When the two keys match you extend the diagonal; otherwise you take the better of dropping one item from either side.

```python
def _lcs(a, b):
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1]
```

**Step 3: the counts and ratios.** `Counter` returns 0 for a missing key, so `need[k]` is safe for keys that aren't required.

```python
    have, need = Counter(seq), Counter(req)
    allowed = Counter(_key(c, arg_keys) for c in ref["optional"])
    matched = sum(min(n, need[k]) for k, n in have.items())
    optional = sum(min(n - min(n, need[k]), allowed[k]) for k, n in have.items())
    extra = len(seq) - matched - optional
    precision = matched / (matched + extra) if matched + extra else 1.0
```

**Step 4: the gate.** Compare the ratio straight from the division. `3 / 4` is exactly `0.75` in floating point, so `b-01` in "budgets and thresholds at the boundary" passes at precision 0.75. Rounding first would not change that one, but rounding `2/3` to `0.67` before comparing against a threshold of `0.667` would.

## 9. Full solution

Every line carries a comment saying what it does and why.

```python
# json.dumps gives one canonical string per call.
import json
# Counter makes the multiset arithmetic one line each.
from collections import Counter


# Turn a call into the string every comparison uses.
def _key(call, arg_keys):
    args = call["args"]  # the arguments the agent (or the reference) passed
    keep = arg_keys.get(call["name"])  # the args that matter for this tool, or None for all
    # Only tools listed in arg_keys are projected.
    if keep is not None:
        # Drop ids and free text that shouldn't break a match; skip listed keys the call lacks.
        args = {k: args[k] for k in keep if k in args}
    # sort_keys orders keys at every depth; the name keeps different tools apart.
    return call["name"] + " " + json.dumps(args, sort_keys=True, separators=(",", ":"))


# Length of the longest common subsequence of two key lists.
def _lcs(a, b):
    prev = [0] * (len(b) + 1)  # LCS of an empty prefix of a with every prefix of b
    # Extend the prefix of a one key at a time.
    for x in a:
        cur = [0]  # an empty prefix of b shares nothing
        # Fill this row left to right.
        for j, y in enumerate(b):
            # Equal keys extend the diagonal; otherwise keep the better of the two neighbours.
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur  # only the last row is needed for the next one
    # Bottom-right cell: the LCS of the full lists.
    return prev[-1]


# Score one run against its task's reference.
def _score_run(run, ref, policy):
    arg_keys = policy.get("arg_keys", {})  # projection rules, shared by both sides
    seq = [_key(c, arg_keys) for c in run["calls"]]  # what the agent did, in order
    req = [_key(c, arg_keys) for c in ref["required"]]  # what the task needs, in order
    have = Counter(seq)  # how many times each call was made
    need = Counter(req)  # how many times each call is required (a duplicate counts twice)
    allowed = Counter(_key(c, arg_keys) for c in ref["optional"])  # how many copies are excused

    # Each key matches at most as many copies as were both made and needed.
    matched = sum(min(n, need[k]) for k, n in have.items())
    # Copies left after matching are excused up to the optional count.
    optional = sum(min(n - min(n, need[k]), allowed[k]) for k, n in have.items())
    extra = len(seq) - matched - optional  # everything else was wasted or forbidden

    # Optional calls are in neither part; no counted calls means no wrong calls.
    precision = matched / (matched + extra) if matched + extra else 1.0
    # Nothing required means nothing missed.
    recall = matched / len(req) if req else 1.0
    # The in-order share of the required calls; 1.0 for an empty reference.
    order = _lcs(req, seq) / len(req) if req else 1.0
    # A loop is a call identical to the one right before it.
    loops = sum(1 for i in range(1, len(seq)) if seq[i] == seq[i - 1])
    # Forbidden is by tool name, whatever the args.
    forbidden = sum(1 for c in run["calls"] if c["name"] in ref["forbidden"])

    state = run["final_state"]  # what the agent left behind
    # Subset match: every expected key present with an equal value; extra keys are fine.
    outcome = all(k in state and state[k] == v for k, v in ref["final_state"].items())
    # Thresholds on the unrounded ratios, and a forbidden call fails on its own.
    trajectory = (precision >= policy["min_precision"] and recall >= policy["min_recall"]
                  and order >= policy["min_order"] and forbidden == 0)
    # One row per run; budgets and loops are reported but don't gate.
    return {
        "id": run["id"],  # so the summary can name it
        "matched": matched,  # required calls made
        "optional": optional,  # allowed calls made
        "extra": extra,  # everything else
        "precision": precision,  # share of counted calls that were required
        "recall": recall,  # share of required calls that were made
        "order": order,  # share of required calls made in order
        "loops": loops,  # back-to-back repeats
        "forbidden": forbidden,  # calls to banned tools
        "over_calls": len(seq) > ref["budgets"]["max_calls"],  # strictly over the call budget
        "over_tokens": run["tokens"] > ref["budgets"]["max_tokens"],  # strictly over the token budget
        "outcome": outcome,  # what a final-state eval would say
        "trajectory": trajectory,  # what this scorer says
    }


# Score every run, then summarize the suite.
def score_trajectories(runs, references, policy):
    # Input order, each run against its own task's reference.
    rows = [_score_run(r, references[r["task"]], policy) for r in runs]
    n = len(rows)  # at least 1 by the constraints

    # Plain mean over runs; bools average to a pass rate.
    def mean(field):
        return sum(row[field] for row in rows) / n  # True counts as 1

    # Per-run rows plus the suite summary.
    return {
        "runs": rows,  # one entry per run, input order
        "summary": {
            "n_runs": n,  # suite size
            "mean_precision": mean("precision"),  # average wasted-call rate, inverted
            "mean_recall": mean("recall"),  # average coverage of required calls
            "mean_order": mean("order"),  # average in-order coverage
            "mean_loops": mean("loops"),  # average back-to-back repeats per run
            "mean_forbidden": mean("forbidden"),  # average forbidden calls per run
            "outcome_pass_rate": mean("outcome"),  # the number the old eval reported
            "trajectory_pass_rate": mean("trajectory"),  # the number this scorer adds
            # Runs over either budget, input order.
            "over_budget_runs": [row["id"] for row in rows if row["over_calls"] or row["over_tokens"]],
            # Right answer, wrong path: the runs the old eval hid.
            "outcome_only_passes": [row["id"] for row in rows if row["outcome"] and not row["trajectory"]],
        },
    }
```

## 10. How the test cases map to the code

| test case | expected (from trace.py) | what it checks |
|---|---|---|
| Example 1 | run-01 all 1.0 with optional 1; run-02 precision 0.6, order 0.666667, loops 1, outcome-only | optional calls are neutral, `arg_keys` drops `request_id`, LCS order, strict budget `>` |
| Example 2 | faq-01 all 1.0; faq-02 precision 0, forbidden 1; lamp-00 precision 1, recall 0 | empty reference, zero-call run, forbidden call on a passing outcome |
| Example 3 | cx-01 recall 1, order 0.666667, loops 1, trajectory True | duplicate required call and an order below 1.0 that still clears 0.6 |
| arg key order does not matter | both runs precision, recall, order 1.0 | `sort_keys=True`, including the nested `options` dict |
| optional calls are neutral | o-01 precision 0.75 with optional 1; o-03 optional 1 and extra 1 | optional calls leave the denominator, but only as many copies as listed |
| required calls are a multiset | m-02 recall 0.666667 (outcome-only); m-04 matched 3, extra 1 | `min(have, need)` per key, in both directions |
| every call present, wrong order | w-01 order 0.333333 (fails); w-02 order 0.666667 (passes) | order comes from the LCS, not from the match count |
| empty reference | e-01 and e-02 trajectory True; e-02 outcome False | the 1.0 guards, and a trajectory can pass while the outcome fails |
| forbidden call with good overlap | f-01 precision 0.75, forbidden 1, trajectory False | `forbidden == 0` in the gate |
| loops are consecutive repeats only | l-01 loops 0; l-02 loops 2 | adjacent comparison; three refunds that differ only in `request_id` are 2 loops |
| budgets and thresholds at the boundary | b-01 not over, trajectory True at 0.75; b-02 over both | `>` for budgets, `>=` for thresholds |
| outcome checks only expected keys | s-01 True; s-02 and s-03 False | subset match: extra keys fine, a missing key or a wrong value fails |
| tools outside arg_keys compare every arg | a-01 and a-02 matched 2, extra 1 | unlisted tools keep every arg |
| strict policy | p-02 is the only outcome-only pass | `arg_keys` can be empty; thresholds come from `policy` |
| suite of 40 runs | outcome_pass_rate 0.75, trajectory_pass_rate 0.5, 16 outcome-only passes | everything at once, plus summary arithmetic |

The 40-run suite is the headline: the old eval would have reported 75% passing, and half of those passes took a path the runbook doesn't allow.

## 11. Complexity

For a run with `m` calls and a reference with `r` required calls, building keys costs the size of the args, the counts are O(m + r), and the LCS is O(m·r) time with O(m) memory for one row. With `m ≤ 30` and `r ≤ 10` that's a few hundred cell updates per run. A nightly suite of 10,000 runs scores in well under a second. At much larger `m` (long-horizon agents with hundreds of calls) the LCS still fits easily; the real cost becomes storing and loading the traces, not scoring them.

## 12. If you got Wrong Answer

- **k-02 in "arg key order does not matter" shows matched 2 and extra 1.** Your key is missing `sort_keys=True`, so the `cancel_order` call with its args (and its nested `options`) in a different order builds a different string. k-01 can still pass by luck: `issue_refund` is in `arg_keys`, and the projection rebuilds its args in `arg_keys` order. Don't rely on that.
- **Example 3 has recall 0.666667 instead of 1.0.** You matched required calls as a set. A call needed twice must be counted twice: `min(have[k], need[k])`.
- **Example 1 run-01 has precision 0.75.** You divided by every call. The optional `lookup_customer` belongs in neither part of the ratio.
- **"every call present, wrong order" gives order 1.0 for w-01.** Your order score is the match count again. Use the LCS.
- **Example 2 faq-01 fails its trajectory, with recall 0.** Your empty-reference guard returns 0.0. Nothing required means recall and order are 1.0.
- **"forbidden call with good overlap" passes its trajectory.** You let precision absorb the forbidden call. Add `forbidden == 0` to the gate.
- **l-01 in "loops are consecutive repeats only" has loops 2.** You counted every duplicate (`len(seq) - len(set(seq))`). Compare each key with the one just before it.
- **`over_calls` is true for run-02 in Example 1.** Budgets are over only when strictly greater.

## 13. Follow-ups an interviewer might ask

- *Some args are free text. How do you match those?* Keep exact keys for ids and amounts, and for a text arg such as a search query, score similarity with an embedding or an LLM judge. If you use a judge, run it both ways round to cancel position bias, as in problem 145 (llm-judge-position-swap).
- *What if two valid orders exist, such as looking up the order and the policy in either order?* Store the reference as a partial order (a small DAG) and score order as the share of required edges respected, or keep several reference sequences and take the best LCS.
- *How do you turn this into a CI gate?* Run the suite on the candidate and on the baseline, and block when the trajectory pass rate drops by more than a threshold, using integer comparisons and must-pass cases exactly as in problem 149 (prompt-regression-gate).
- *The agent is non-deterministic. One run per task isn't enough.* Run each task `n` times and report the share of runs whose trajectory passes, or pass@k-style "at least one clean run in k", as in problem 144 (pass-at-k).
- *Loops are bad. Why don't they gate?* A repeated read after a timeout can be correct behaviour, so loops are a signal to investigate, not a failure by themselves. To stop them while the agent runs, use the guard from problem 102 (agent-loop-detection).
