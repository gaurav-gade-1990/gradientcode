## 1. What the problem is really asking

Data parallelism is how almost every large model is trained: copy the model to $K$ GPUs, give each one a slice of the batch, let each compute a gradient on its slice, combine the gradients with an all-reduce, and have every GPU apply the same update. The promise is that this is **the same step** a single machine would take on the whole batch, just faster.

That promise holds only if the combine is right. Strip the distributed story and the problem is a **weighted average**: each worker hands you a mean over its own rows, and you need the mean over all rows. A mean of means equals the overall mean only when the groups are the same size. Here they aren't.

The judge grades four things: the new weights `new_w`, the new bias `new_b`, and the per-worker gradients `local_dw` and `local_db`. Returning the local gradients forces you to actually compute what each worker would compute, a mean over its own shard, rather than concatenating everything and skipping the distributed part.

## 2. Understand the inputs

| name | shape | what it is | how you use it |
|---|---|---|---|
| `w` | `(d,)` | current weights, shared by every worker | the same `w` on every shard |
| `b` | scalar | current bias | the same `b` on every shard |
| `X_shards` | list of `K` arrays, each `(n_k, d)` | worker $k$'s rows | `X_shards[k].shape[0]` is $n_k$ |
| `y_shards` | list of `K` arrays, each `(n_k,)` | worker $k$'s targets | paired with `X_shards[k]` |
| `lr` | scalar | learning rate $\eta$ | one SGD step |

Details that are easy to miss:

- **Shard sizes differ.** Example 2 has shards of 3 and 1 rows. This is normal in practice: the last batch of an epoch rarely divides evenly across ranks.
- **A shard can be empty.** `X_shards[k]` then has shape `(0, d)`. The statement says to report zeros for that worker's gradient.
- **All workers see the same `(w, b)`.** Gradients are computed before anyone steps, which is what "synchronous" means.

## 3. The math

The loss is the MSE over all $n = \sum_k n_k$ rows, with residual $r_i = x_i^\top w + b - y_i$:

$$
L(w, b) = \frac{1}{n}\sum_{i=1}^{n} r_i^2 .
$$

**Deriving the gradient.** Each $r_i$ depends on $w$ through $x_i^\top w$, so $\partial r_i / \partial w = x_i$ and $\partial r_i / \partial b = 1$. By the chain rule, $\partial (r_i^2) / \partial w = 2 r_i x_i$, and summing:

$$
\nabla_w L = \frac{2}{n}\sum_{i=1}^{n} r_i\, x_i = \frac{2}{n} X^\top r, \qquad
\frac{\partial L}{\partial b} = \frac{2}{n}\sum_{i=1}^{n} r_i .
$$

**Splitting the sum.** The rows are partitioned into shards, so the sum over $i$ is a sum over shards of sums within a shard. Worker $k$ computes its local mean gradient

$$
g^w_k = \frac{2}{n_k}\sum_{i \in k} r_i x_i = \frac{2}{n_k} X_k^\top r_k .
$$

Multiply by $n_k / 2$ to recover its partial sum, add the partial sums, and divide by $n$:

$$
\nabla_w L = \frac{2}{n}\sum_{k=1}^{K}\sum_{i \in k} r_i x_i
= \frac{2}{n}\sum_{k=1}^{K} \frac{n_k}{2}\, g^w_k
= \sum_{k=1}^{K} \frac{n_k}{n}\, g^w_k .
$$

The same steps give $\partial L / \partial b = \sum_k \frac{n_k}{n} g^b_k$. The weights $\alpha_k = n_k / n$ are non-negative and sum to 1. The unweighted average uses $\alpha_k = 1/K$, and the two agree exactly when $n_k = n/K$ for every $k$.

**Why this is exactly the single-worker step.** The update is $w - \eta \nabla_w L$. Since the combined gradient *is* $\nabla_w L$, not an approximation of it, the result matches the one-machine step to floating-point rounding. The problem sets `rtol = 1e-6`, far looser than the rounding difference.

## 4. Trace an example by hand

**Example 2**: `w = [0]`, `b = 0`, `lr = 0.05`. Worker 0 has rows $x = 1, 2, 3$ with $y = 2, 4, 6$. Worker 1 has the single row $x = 4$, $y = 8$. So $n_0 = 3$, $n_1 = 1$, $n = 4$.

| quantity | worker 0 | worker 1 |
|---|---|---|
| `r = X_k @ w + b - y_k` | `[-2, -4, -6]`, shape `(3,)` | `[-8]`, shape `(1,)` |
| `X_k.T @ r` | `1·-2 + 2·-4 + 3·-6 = -28` | `4·-8 = -32` |
| `dw_k = (2/n_k) X_k.T @ r` | `-18.6667` | `-64` |
| `db_k = (2/n_k) sum(r)` | `-8` | `-16` |
| weight `n_k / n` | `0.75` | `0.25` |

Combined: `dw = 0.75 · -18.6667 + 0.25 · -64 = -14 - 16 = -30` and `db = 0.75 · -8 + 0.25 · -16 = -10`. The step gives `new_w = 0 - 0.05 · -30 = [1.5]` and `new_b = 0 - 0.05 · -10 = 0.5`. The returned `local_dw` is `[[-18.6667], [-64.]]`, shape `(2, 1)`, and `local_db` is `[-8., -16.]`.

Check it against one worker: all four rows have $r = -2x$, so $\frac{2}{4}\sum x r = \frac{1}{2}(-2 - 8 - 18 - 32) = -30$. Same number.

The unweighted average gives `dw = (-18.6667 - 64) / 2 = -41.3333`, so `new_w = [2.0667]` and `new_b = 0.6`. The single row on worker 1 has been counted as if it were half the batch.

**The hidden "empty shard" case** has shard sizes 4, 0 and 2, so the weights are $4/6$, $0$ and $2/6$. The local gradients from trace.py are `[1.0684, -2.8275]`, `[0, 0]` and `[-4.7119, -2.8501]`. The weighted combine is `[-0.8584, -2.8350]`, and with `lr = 0.1` the new weights are `[-0.223, 0.5578]`, `new_b = -0.0715945`. The unweighted mean divides by 3 and counts the idle worker's zeros as a real gradient, giving `[-0.1874, 0.4636]`.

## 5. Key idea: an idle worker must contribute nothing, not nan

When a shard has zero rows, its mean gradient is $0/0$. In NumPy, `np.mean` over an empty axis returns `nan` with a warning, and `X_k.T @ r` on a `(0, d)` array returns zeros, which you'd then divide by `0`. Either way you get `nan`. The weight $n_k / n$ is `0`, so you might hope the product vanishes, but IEEE arithmetic says `0 * nan = nan`, and one `nan` in the sum makes the whole update `nan`.

The fix is to never form that mean: skip the shard and leave its row of `local_dw` at zero. Real DDP faces the same issue when `drop_last=False` leaves a rank with no data. Frameworks either pad the batch, drop it, or use `join()` so the idle rank still takes part in the all-reduce with a zero contribution and the correct global count.

## 6. Plan before you code

```
counts  = [n_k for each shard]             # (K,)
n       = sum(counts)
for each worker k with n_k > 0:
    r_k       = X_k w + b - y_k            # (n_k,)
    dw[k]     = (2 / n_k) X_k^T r_k        # (d,)
    db[k]     = (2 / n_k) sum(r_k)
weights = counts / n                       # (K,), sums to 1
dw_all  = weights @ dw                     # (d,)
db_all  = weights @ db                     # scalar
return w - lr dw_all, b - lr db_all, dw, db
```

## 7. Build it one piece at a time

**Step 1: count the rows.** The counts drive the weights, so get them first, as floats so the division is exact.

```python
counts = np.array([Xk.shape[0] for Xk in X_shards], dtype=float)  # (K,)
n = counts.sum()                                                   # scalar, > 0 by the constraints
```

**Step 2: each worker's local gradient.** This is the linear-regression gradient from problem 11 (linear-regression-gradient-descent), applied to one shard.

```python
local_dw = np.zeros((K, d))      # (K, d); stays zero for empty shards
local_db = np.zeros(K)           # (K,)
for k in range(K):
    Xk, yk = X_shards[k], y_shards[k]   # (n_k, d), (n_k,)
    nk = Xk.shape[0]
    if nk == 0:
        continue
    r = Xk @ w + b - yk                 # (n_k,); b broadcasts as a scalar
    local_dw[k] = (2.0 / nk) * (Xk.T @ r)   # (d, n_k) @ (n_k,) -> (d,)
    local_db[k] = (2.0 / nk) * np.sum(r)
```

`Xk @ w` with `w` of shape `(d,)` gives `(n_k,)`, not `(n_k, 1)`. Keep `w` 1-D: if it were `(d, 1)`, `r` would broadcast against `yk` into an `(n_k, n_k)` matrix and every number downstream would be wrong.

**Step 3: combine with weights $n_k / n$.** A matrix-vector product does the weighted sum over workers in one line.

```python
weights = counts / n             # (K,)
dw = weights @ local_dw          # (K,) @ (K, d) -> (d,)
db = float(weights @ local_db)   # (K,) @ (K,) -> scalar
```

**Step 4: step and return.** Every worker would apply this same update, so the replicas stay identical.

```python
return w - lr * dw, float(b - lr * db), local_dw, local_db
```

## 8. Full solution

```python
# NumPy for the per-shard matrix products and the weighted combine
import numpy as np


# one synchronous data-parallel SGD step for linear regression with MSE
def data_parallel_sgd_step(w, b, X_shards, y_shards, lr):
    K = len(X_shards)  # number of workers
    d = w.shape[0]  # number of features
    counts = np.array([Xk.shape[0] for Xk in X_shards], dtype=float)  # rows per worker, (K,)
    n = counts.sum()  # global batch size; the full-batch loss divides by this

    local_dw = np.zeros((K, d))  # per-worker weight gradients; empty shards stay zero
    local_db = np.zeros(K)  # per-worker bias gradients
    for k in range(K):  # what each worker computes on its own shard
        Xk, yk = X_shards[k], y_shards[k]  # (n_k, d) and (n_k,)
        nk = Xk.shape[0]  # this worker's row count
        if nk == 0:  # an idle worker has no mean; never divide by zero
            continue  # its zeros carry weight 0 in the combine
        r = Xk @ w + b - yk  # residuals at the shared parameters, (n_k,)
        local_dw[k] = (2.0 / nk) * (Xk.T @ r)  # MSE gradient averaged over this shard, (d,)
        local_db[k] = (2.0 / nk) * np.sum(r)  # bias gradient averaged over this shard

    weights = counts / n  # n_k / n turns each local mean back into its share of the global mean
    dw = weights @ local_dw  # exact full-batch weight gradient, (d,)
    db = float(weights @ local_db)  # exact full-batch bias gradient
    # every replica applies the same step, so they stay in sync
    return w - lr * dw, float(b - lr * db), local_dw, local_db
```

## 9. How the test cases map to the code

| test case | expected `new_w`, `new_b` (from trace.py) | what it checks |
|---|---|---|
| Example 1 | `[0.4, 0.25]`, `0.4` | equal shards: weights are `0.5, 0.5`, same as a plain mean |
| Example 2 | `[1.5]`, `0.5` | shards of 3 and 1: weights `0.75, 0.25` |
| uneven shards K=4 | `[0.2754, -1.6178, -0.404]`, `0.296973` | sizes 5, 1, 3, 7 |
| empty shard | `[-0.223, 0.5578]`, `-0.0715945` | an idle worker reports zeros and gets weight 0 |
| single worker | `[0.003, -0.0485, 0.003]`, `0.06926` | `K = 1` reduces to plain full-batch GD |
| equal shards K=3 | `[0.2326, -0.5444]`, `0.93125` | control: weighted and unweighted agree |
| one row per worker | `[-0.4724, -0.154, 0.4725, -1.6534]`, `0.0549332` | `n_k = 1`: each local gradient is one row's gradient |
| very skewed shards | `[0.1726, -0.0268, 0.0717, -0.0436]`, `0.0333457` | 50 rows vs 1: the unweighted mean is badly off |
| eight workers, two idle | `[-0.2028, -0.2401, -1.5352, 1.7037, 0.4328, 0.3787]`, `0.704264` | uneven sizes plus two empty shards, `d = 6` |

## 10. Complexity

Each worker does $O(n_k d)$ work for its residuals and its gradient, so the total is $O(nd)$, the same as one machine. With $K$ real workers the wall-clock time drops to $O(\max_k n_k \cdot d)$, which is why the slowest (largest) shard sets the pace and why frameworks try to balance shards. The combine is $O(Kd)$ here. On a real cluster, a ring all-reduce moves about $2d$ values per worker regardless of $K$ or $n$, so communication scales with model size, not batch size. For a billion-parameter model that is gigabytes per step, which is why gradient bucketing and overlapping communication with the backward pass matter.

## 11. If you got Wrong Answer

- **Example 1 passes but Example 2 gives `new_w = [2.0667]`.** You averaged the local gradients with weight $1/K$ (`wrong_unweighted_mean.py`). It only agrees on equal shards. Weight by $n_k / n$.
- **Everything except "single worker" is off, and the step looks about $K$ times too big** (Example 1 gives `[0.8, 0.5]`). You summed the local gradients without dividing (`wrong_allreduce_sum.py`). `all_reduce` defaults to SUM; you still owe the division.
- **The step is about $K$ times too small** (Example 1 gives `[0.2, 0.125]`). Each worker divided by the global $n$ and you then averaged over $K$ (`wrong_global_n_local.py`). Divide once.
- **`nan` in "empty shard" and "eight workers, two idle", everything else passes.** You took a mean over a shard with zero rows (`wrong_empty_shard_nan.py`). Skip empty shards.
- **`local_dw` has the wrong shape.** It must be `(K, d)` with a zero row for each idle worker, in shard order, even if you compute the combined gradient another way.

## 12. Follow-ups an interviewer might ask

- *Real DDP divides by world size, not by $n_k / n$. When is that exact?* When every rank's local batch has the same size, which the `DistributedSampler` arranges by padding with repeated samples. Those repeats slightly overweight a few examples; `drop_last=True` avoids that by discarding the remainder.
- *How would you get exact weighting with uneven shards in practice?* All-reduce the **sums** instead of the means: each rank sends $\sum_{i\in k} r_i x_i$ and $n_k$, the collective adds both, and every rank divides by the global $n$. That is one extra scalar per all-reduce.
- *Is this the same as gradient accumulation?* Mathematically yes: accumulation splits the batch across time on one device instead of across devices. Problem 93 (gradient-accumulation-steps) has the same weighting trap with an uneven last micro-batch.
- *What breaks this equivalence?* Anything that depends on the batch as a whole: BatchNorm statistics are per-worker unless you use SyncBatchNorm, and per-worker gradient clipping (problem 55) clips a different vector than the global one.
- *What if the loss were a sum instead of a mean?* Then each worker's partial sum is already a share of the total, and the combine is a plain SUM all-reduce with no weights at all.
