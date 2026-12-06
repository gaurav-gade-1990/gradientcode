Implement one step of **synchronous data-parallel SGD** for linear regression, the way DistributedDataParallel does it: the batch is split across $K$ workers, each worker computes a gradient on its own shard, the gradients are combined, and every worker applies the same update.

The model is $\hat y = Xw + b$. The loss is the mean squared error over the **whole** batch of $n = \sum_k n_k$ rows:

$$
L(w, b) = \frac{1}{n} \sum_{i=1}^{n} \left( x_i^\top w + b - y_i \right)^2 .
$$

Worker $k$ holds `X_shards[k]` of shape $(n_k, d)$ and `y_shards[k]` of shape $(n_k,)$. The shards can have **different sizes**, and a shard can be empty ($n_k = 0$).

1. **Local gradients.** Each worker computes the gradient of the MSE **averaged over its own shard**, at the current $(w, b)$:
$$
r_k = X_k w + b - y_k, \qquad
g^{w}_k = \frac{2}{n_k} X_k^\top r_k, \qquad
g^{b}_k = \frac{2}{n_k} \sum_i r_{k,i} .
$$
For an empty shard, report $g^{w}_k = \mathbf{0}$ and $g^{b}_k = 0$.
2. **Combine.** Combine the $K$ local gradients into one gradient $(g^w, g^b)$ that is **exactly** $\nabla L$ on the full batch, the gradient a single worker holding all $n$ rows would compute. Work out the weights yourself.
3. **Step.** $w \leftarrow w - \eta\, g^w$ and $b \leftarrow b - \eta\, g^b$, with $\eta$ = `lr`.

Return a tuple `(new_w, new_b, local_dw, local_db)`:

- `new_w`: float array of shape `(d,)`
- `new_b`: Python float
- `local_dw`: float array of shape `(K, d)`, row $k$ is $g^w_k$
- `local_db`: float array of shape `(K,)`, entry $k$ is $g^b_k$

Don't modify the inputs in place.

**Constraints**

- `1 <= K <= 8`, `1 <= d <= 6`
- `0 <= n_k <= 60`, and at least one shard is non-empty
- `X_shards[k]` always has shape `(n_k, d)`, even when `n_k = 0`
- `lr > 0`
