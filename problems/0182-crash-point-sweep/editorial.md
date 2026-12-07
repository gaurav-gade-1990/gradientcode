## Approach

Write one function that plays a single scenario end to end, then call it once per crash point. The trick is to keep the three kinds of state apart: worker memory dies in the crash, while the checkpoint store and the downstream (its execution counters and dedup store) live through it.

```python
def _simulate(steps, every, write, crash):
    n = len(steps)
    world = {"dedup": {}, "executions": [0] * n}   # downstream: survives the crash
    store = {"checkpoint": None}                    # checkpoint store: survives the crash
    runs = [[0] * n, [0] * n]                       # calls per step, before / after the crash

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
```

The sweep loops `k` over `0..n` and both modes, skipping `("after_effect", n)`. From `runs` and `world` each row reads off directly: re-executed means called in both phases, duplicated means a side-effect step with two or more real executions, lost means zero calls. A raised exception is the simplest faithful model of a crash: everything in local variables is gone, and only what was written to `store` or `world` remains.

The key set falls out of one fact: an idempotency key only changes what happens to its own step. It never changes which steps run. So a side-effect step needs a key exactly when some row re-executes it, and the union over rows is both necessary and sufficient.

## Common mistakes

- **Only crashing at step boundaries.** The dangerous crash is the one after the downstream call and before the checkpoint. A fault injector that can only kill between steps never sees a duplicate under `write = "after_effect"` with `every = 1`.
- **Assuming the effect and the checkpoint commit together.** They're writes to two different systems. Anything that writes the checkpoint before raising in `"after_effect"` mode hides every duplicate charge.
- **Restarting the fake downstream with the worker.** Stripe doesn't forget your charge because your pod died. If the counters and dedup store reset, re-executions look like first runs and the output looks fine.
- **Deduping by step name.** A keyless step has no protection. Falling back to the name as a key makes it look safe in the harness and double-sends in production.
- **Skipping `k = n`.** "Every step ran, so it's fine" is wrong whenever the last steps aren't covered by a checkpoint: the resume runs them again.

## Production notes

- This is how durable-execution engines are tested. Temporal and Restate run fault-injection suites that kill workers between and inside activities; FoundationDB's simulation testing and Jepsen generalize the same idea to whole distributed systems. Running the sweep in CI makes "exactly-once" a checked claim rather than a slogan.
- `write = "after_effect"` is at-least-once: nothing is lost, but every side effect can repeat, so each one needs an idempotency key honored by the downstream (Stripe's `Idempotency-Key`, a database unique constraint, an outbox table). `write = "before_effect"` is at-most-once: nothing repeats, but a crash between the checkpoint and the call silently drops the step, and a crash after the call loses its result. Exactly-once is at-least-once plus dedup.
- Checkpointing less often (`every > 1`) saves write latency but widens the window of re-executed steps, including reads. A re-run model call returns a different draft, so `output_matches` can fail with no duplicate at all. Temporal avoids this by recording every activity result in history and replaying it (problem 111, durable-workflow-replay). LangGraph checkpoints after every node for the same reason.
- At scale, run the sweep per workflow definition on every deploy, export `needs_key`/`missing_keys` as a lint that blocks a merge, and add crash points inside the resume itself (a crash during recovery) and concurrent workers racing on one checkpoint.
- Pairs with problem 111 (durable-workflow-replay) and problem 119 (idempotent-tool-execution), which are the systems this harness tests, and with problem 181 (agent-fault-injection-matrix), which injects provider faults instead of crashes.
