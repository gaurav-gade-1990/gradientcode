## Approach

A window of micro-batches is just a large batch processed in pieces. Its loss is the mean over **all of its rows**, so its gradient is a sum over rows divided by $n_W$. Each micro-batch's mean gradient divides by its own size $m_j$, so its share of the window gradient is

$$
\nabla L_W = \frac{2}{n_W}\sum_{i\in W} r_i x_i = \sum_{j \in W} \frac{m_j}{n_W}\, g_j ,
\qquad g_j = \frac{2}{m_j} X_j^\top r_j .
$$

When every micro-batch is full and the window is full, $m_j / n_W = 1 / \text{accum\_steps}$, which is the familiar `loss / accum_steps`. With a short last micro-batch or a short last window it is not.

The loop: hold $(w, b)$ fixed for the whole window, add the scaled micro-batch gradients into a zeroed accumulator, step once, reset.

```python
starts = range(0, n, micro_batch_size)
for each window of accum_steps starts:
    n_window = rows covered by the window
    acc_w, acc_b = 0, 0
    for each micro-batch (Xm, ym) of size m in the window:
        r = Xm @ w + b - ym
        acc_w += (m / n_window) * (2 / m) * Xm.T @ r
        acc_b += (m / n_window) * (2 / m) * r.sum()
    w, b = w - lr * acc_w, b - lr * acc_b
```

## Common mistakes

- **No scaling** (`wrong_no_scaling.py`). Summing the micro-batch mean gradients makes every step about `accum_steps` times too large.
- **Stepping every micro-batch** (`wrong_step_every_microbatch.py`). `optimizer.step()` inside the inner loop means later micro-batches see parameters that already moved. It is no longer one large-batch step.
- **`loss / accum_steps` everywhere** (`wrong_fixed_one_over_accum_steps.py`). A short last window is scaled down as if the missing micro-batches were there with zero gradient.
- **Equal weight per micro-batch** (`wrong_mean_of_microbatch_means.py`). Dividing by the number of micro-batches gives a short last micro-batch the same weight as a full one. This is the bug Hugging Face fixed in late 2024 for token-level losses.
- **Dropping the short last window** (`wrong_drop_last_window.py`) and **never zeroing the accumulator** (`wrong_no_zero_grad.py`).

## Complexity

- **Time:** $O(nd)$ for one pass, the same as large-batch training; accumulation trades no compute, only peak memory.
- **Space:** $O(d)$ for the accumulator plus $O(\text{micro\_batch\_size}\cdot d)$ for the live micro-batch, instead of $O(\text{micro\_batch\_size}\cdot\text{accum\_steps}\cdot d)$ for the full batch.
