# BUG: assumes a crash after the last step is harmless because every step already ran, so the k = len(steps) row is recorded as clean.
class Crash(Exception):
    """The worker died. Its memory is gone; the checkpoint store and the downstream are not."""


def _simulate(steps, every, write, crash):
    """Run one scenario: to the crash (if any), then resume from the last checkpoint to the end."""
    n = len(steps)
    world = {"dedup": {}, "executions": [0] * n}  # the downstream service: survives the crash
    store = {"checkpoint": None}                   # the durable checkpoint store: survives the crash
    runs = [[0] * n, [0] * n]                      # downstream calls per step, before / after the crash

    def call(i):
        s = steps[i]
        key = s["idempotency_key"] if s["side_effect"] else None
        if key is not None and key in world["dedup"]:
            return world["dedup"][key]             # dedup hit: no new side effect
        res = s["results"][min(world["executions"][i], len(s["results"]) - 1)]
        world["executions"][i] += 1
        if key is not None:
            world["dedup"][key] = res
        return res

    def run(start, outputs, phase, crash):
        for i in range(start, n):
            due = (i + 1) % every == 0
            if due and write == "before_effect":
                store["checkpoint"] = {"next_step": i + 1, "outputs": outputs + [None]}
            if crash == (i, "before_effect"):
                raise Crash()
            runs[phase][i] += 1
            res = call(i)
            if crash == (i, "after_effect"):
                raise Crash()
            outputs = outputs + [res]
            if due and write == "after_effect":
                store["checkpoint"] = {"next_step": i + 1, "outputs": list(outputs)}
        if crash == (n, "before_effect"):
            raise Crash()
        return outputs

    try:
        return run(0, [], 0, crash), None, world, runs
    except Crash:
        pass
    cp = store["checkpoint"]
    start, outputs = (cp["next_step"], list(cp["outputs"])) if cp else (0, [])
    return run(start, outputs, 1, None), start, world, runs


def sweep_crash_points(workflow, checkpoint_policy):
    steps = workflow["steps"]
    n = len(steps)
    every, write = checkpoint_policy["every"], checkpoint_policy["write"]
    baseline = _simulate(steps, every, write, None)[0]

    points = []
    needed = set()
    for k in range(n + 1):
        for mode in ("before_effect", "after_effect"):
            if mode == "after_effect" and k == n:
                continue                           # there is no step n to have an effect
            if k == n:
                points.append({"k": k, "mode": mode, "resumed_from": n, "reexecuted": [], "duplicated": [],
                               "lost": [], "output_matches": True})
                continue
            final, start, world, runs = _simulate(steps, every, write, (k, mode))
            reexec = [i for i in range(n) if runs[0][i] and runs[1][i]]
            needed.update(i for i in reexec if steps[i]["side_effect"])
            points.append({
                "k": k,
                "mode": mode,
                "resumed_from": start,
                "reexecuted": [steps[i]["name"] for i in reexec],
                "duplicated": [steps[i]["name"] for i in range(n)
                               if steps[i]["side_effect"] and world["executions"][i] >= 2],
                "lost": [steps[i]["name"] for i in range(n) if runs[0][i] + runs[1][i] == 0],
                "output_matches": final == baseline,
            })
    needs_key = [steps[i]["name"] for i in sorted(needed)]
    missing = [steps[i]["name"] for i in sorted(needed) if steps[i]["idempotency_key"] is None]
    return {"baseline": baseline, "points": points, "needs_key": needs_key, "missing_keys": missing}
