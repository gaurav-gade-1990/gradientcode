## Approach

A final-state check answers "did the refund get issued?" A trajectory check answers "did the agent issue it the way the runbook says, without wasted or forbidden calls?" You need both, and the interesting output is the gap between them: runs that pass the first and fail the second.

Everything starts with a **call key**, so that two calls compare equal exactly when they mean the same action. Keep only the args `arg_keys` says matter (a `request_id` or an email body shouldn't break a match), then serialize with sorted keys:

```python
def _key(call, arg_keys):
    args = call["args"]
    keep = arg_keys.get(call["name"])
    if keep is not None:
        args = {k: args[k] for k in keep if k in args}
    return call["name"] + " " + json.dumps(args, sort_keys=True, separators=(",", ":"))
```

Then treat required and optional calls as **multisets**. With `Counter`s, the counts don't depend on call order:

```python
matched  = sum(min(n, need[k]) for k, n in have.items())
optional = sum(min(n - min(n, need[k]), allowed[k]) for k, n in have.items())
extra    = len(seq) - matched - optional
```

$$
\text{precision} = \frac{\text{matched}}{\text{matched} + \text{extra}}, \qquad
\text{recall} = \frac{\text{matched}}{|\text{req}|}, \qquad
\text{order} = \frac{\text{LCS}(\text{req}, \text{seq})}{|\text{req}|}
$$

The LCS is the textbook dynamic program; one rolling row is enough:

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

Guard every denominator: an empty `req` gives recall and order `1.0`, and a run with no matched or extra calls gives precision `1.0`. Loops compare each key with the one just before it. The trajectory passes when all three ratios clear their thresholds and there are no forbidden calls. The summary averages the per-run values and lists the runs with `outcome and not trajectory`.

## Common mistakes

- **Comparing raw args.** `json.dumps` without `sort_keys` turns `{"amount_cents", "order_id"}` and `{"order_id", "amount_cents"}` into two different calls, and ignoring `arg_keys` makes every retried refund look new because its `request_id` changed.
- **Required calls as a set.** "Check status, cancel, check status" needs the status call twice. A set intersection can only match it once, so a correct run never reaches recall 1.0.
- **Optional calls in the precision denominator.** The reference says looking up the customer is fine. Dividing by every call punishes the agent for an allowed step.
- **Order equals recall.** Counting matches tells you the right calls happened, not that the refund came after the policy check. Only the LCS sees order.
- **`if req else 0.0`.** Guarding the division with zero makes every run of a no-tool task fail. Nothing was required, so nothing was missed: recall is 1.0.
- **Letting precision absorb a forbidden call.** Three good calls and one `apply_discount_override` is still precision 0.75. A forbidden call has to fail the trajectory on its own.
- **Counting every repeat as a loop.** Calling `lookup_order` again after the policy check is an extra call, not a loop. A loop is the same call back to back.

## Production notes

- This is the scoring half of an agent eval harness. LangChain's `agentevals` package ships trajectory matchers with strict, unordered, subset and superset modes, and LangSmith, Braintrust and Inspect let you register scorers like this one next to a final-state check. The multiset-plus-LCS split here gives you the unordered and the ordered score from one pass.
- Store the reference as data next to the task, and version it. When the runbook changes (a new required fraud check), old runs should be scored against the reference that was live when they ran.
- `arg_keys` is the knob that matters most in practice. Too few keys and a refund for the wrong amount matches; too many and every run fails on a timestamp. Review it like a schema.
- Report the outcome-only list, not just the two rates. The ids are what an engineer opens to find the wasted calls, and they make good new golden cases for problem 149 (prompt-regression-gate).
- Exact match fails on free text (search queries, email bodies). Teams add an LLM judge for those args, with the position-swap check from problem 145 (llm-judge-position-swap), and keep exact match for ids and amounts.
- Loops counted here are after the fact. Problem 102 (agent-loop-detection) stops them while the agent runs. Use both: the guard limits damage, the scorer tells you how often the guard was needed.
