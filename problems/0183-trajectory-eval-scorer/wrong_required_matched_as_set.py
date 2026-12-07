# BUG: matches required calls as a set, so a call the task needs twice (check status, cancel, check status) can only ever match once.
import json
from collections import Counter


def _key(call, arg_keys):
    args = call["args"]
    keep = arg_keys.get(call["name"])
    if keep is not None:
        args = {k: args[k] for k in keep if k in args}
    return call["name"] + " " + json.dumps(args, sort_keys=True, separators=(",", ":"))


def _lcs(a, b):
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1]


def _score_run(run, ref, policy):
    arg_keys = policy.get("arg_keys", {})
    seq = [_key(c, arg_keys) for c in run["calls"]]
    req = [_key(c, arg_keys) for c in ref["required"]]
    have = Counter(seq)
    need = Counter(req)
    allowed = Counter(_key(c, arg_keys) for c in ref["optional"])

    matched = len(set(seq) & set(req))
    optional = sum(min(n - min(n, need[k]), allowed[k]) for k, n in have.items())
    extra = len(seq) - matched - optional

    precision = matched / (matched + extra) if matched + extra else 1.0
    recall = matched / len(req) if req else 1.0
    order = _lcs(req, seq) / len(req) if req else 1.0
    loops = sum(1 for i in range(1, len(seq)) if seq[i] == seq[i - 1])
    forbidden = sum(1 for c in run["calls"] if c["name"] in ref["forbidden"])

    state = run["final_state"]
    outcome = all(k in state and state[k] == v for k, v in ref["final_state"].items())
    trajectory = (precision >= policy["min_precision"] and recall >= policy["min_recall"]
                  and order >= policy["min_order"] and forbidden == 0)
    return {
        "id": run["id"],
        "matched": matched,
        "optional": optional,
        "extra": extra,
        "precision": precision,
        "recall": recall,
        "order": order,
        "loops": loops,
        "forbidden": forbidden,
        "over_calls": len(seq) > ref["budgets"]["max_calls"],
        "over_tokens": run["tokens"] > ref["budgets"]["max_tokens"],
        "outcome": outcome,
        "trajectory": trajectory,
    }


def score_trajectories(runs, references, policy):
    rows = [_score_run(r, references[r["task"]], policy) for r in runs]
    n = len(rows)

    def mean(field):
        return sum(row[field] for row in rows) / n

    return {
        "runs": rows,
        "summary": {
            "n_runs": n,
            "mean_precision": mean("precision"),
            "mean_recall": mean("recall"),
            "mean_order": mean("order"),
            "mean_loops": mean("loops"),
            "mean_forbidden": mean("forbidden"),
            "outcome_pass_rate": mean("outcome"),
            "trajectory_pass_rate": mean("trajectory"),
            "over_budget_runs": [row["id"] for row in rows if row["over_calls"] or row["over_tokens"]],
            "outcome_only_passes": [row["id"] for row in rows if row["outcome"] and not row["trajectory"]],
        },
    }
