## Approach

The full-batch MSE gradient is a **sum over rows divided by $n$**. Splitting the rows across workers splits the sum, not the division. Each worker reports a gradient already divided by its own $n_k$, so to rebuild the full-batch gradient you undo that division and apply the global one:

$$
\nabla L = \frac{2}{n}\sum_{i=1}^{n} x_i r_i
= \sum_{k=1}^{K} \frac{n_k}{n}\cdot \underbrace{\frac{2}{n_k}\sum_{i \in k} x_i r_i}_{g_k}
= \sum_{k} \frac{n_k}{n}\, g_k .
$$

The weights $n_k / n$ sum to 1. They equal $1/K$ only when every shard has the same size, which is why DDP's "average over world size" is exact only for equal per-rank batches.

```python
counts = np.array([Xk.shape[0] for Xk in X_shards], dtype=float)
for k: if n_k > 0: r = X_k @ w + b - y_k; dw_k = (2/n_k) X_k.T @ r; db_k = (2/n_k) sum(r)
weights = counts / counts.sum()
dw, db = weights @ local_dw, weights @ local_db
return w - lr * dw, b - lr * db, local_dw, local_db
```

An empty shard contributes nothing to the sum, so leave its local gradient at zero. Don't compute a mean over zero rows: it is `nan`, and `0 * nan` is still `nan`.

## Common mistakes

- **Unweighted mean** (`wrong_unweighted_mean.py`). Averaging the local gradients with weight $1/K$ over-counts the rows on small shards. It matches only when the shards are equal, as in Example 1.
- **All-reduce SUM without dividing** (`wrong_allreduce_sum.py`). The collective adds; the step comes out about $K$ times too large.
- **Mean over an empty shard** (`wrong_empty_shard_nan.py`). One idle worker turns the whole update into `nan`.
- **Dividing twice** (`wrong_global_n_local.py`). Each worker divides by the global $n$ and the results are then averaged over $K$, so the step is $K$ times too small.

## Complexity

- **Time:** $O(nd)$ in total, $O(n_k d)$ on worker $k$, plus $O(Kd)$ to combine.
- **Space:** $O(Kd)$ for the local gradients. In a real cluster each worker holds only its own $d$ gradient values and the all-reduce moves $O(d)$ data per worker, independent of $n$.
