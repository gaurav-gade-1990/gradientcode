## 1. What the problem is really asking

You want a batch of 512 rows, but only 64 fit in GPU memory. Gradient accumulation runs 8 forward/backward passes of 64 rows, adds up the gradients, and calls the optimizer once. Done right, that one step is **identical** to the step you'd take on all 512 rows at once. Done wrong, training still runs and the loss still goes down, so the bug hides for weeks.

Strip the story and the problem is two things:

- **Bookkeeping.** Cut the rows into micro-batches, group the micro-batches into windows, and step exactly once per window, including a short last window.
- **A weighted sum.** Each micro-batch hands you a gradient averaged over its own rows. The window needs the average over all of its rows, so each micro-batch is weighted by its share of the window's rows.

The judge grades only the final `(w, b)` after one pass. Because every step feeds the next, a mistake in any window, including the last one, shows up in the result.

## 2. Understand the inputs

| name | shape | what it is | how you use it |
|---|---|---|---|
| `X` | `(n, d)` | all rows, in training order | sliced into micro-batches in order |
| `y` | `(n,)` | targets | sliced the same way |
| `w`, `b` | `(d,)`, scalar | starting parameters | updated once per window |
| `lr` | scalar | learning rate $\eta$ | plain SGD |
| `micro_batch_size` | int | rows per forward/backward pass | the last micro-batch may be shorter |
| `accum_steps` | int | micro-batches per optimizer step | the last window may have fewer |

Details that are easy to miss:

- **Two different things can be short.** In Example 3 the last *micro-batch* is short (2, 2, 1 rows). In Example 2 the last *window* is short (one micro-batch where two were asked for). The hidden case "both short, many windows" has both.
- **Every window steps.** A short last window is not dropped.
- **Parameters are frozen inside a window.** Every micro-batch in a window computes its gradient at the same `(w, b)`.

## 3. The math

Let a window contain micro-batches $j = 1, \dots, J$ with $m_j$ rows each and $n_W = \sum_j m_j$ rows in total. Write $r_i = x_i^\top w + b - y_i$. The large-batch loss for the window is

$$
L_W(w, b) = \frac{1}{n_W}\sum_{i \in W} r_i^2 .
$$

**Deriving the gradient.** Since $\partial r_i/\partial w = x_i$ and $\partial r_i/\partial b = 1$, the chain rule gives $\partial(r_i^2)/\partial w = 2 r_i x_i$, so

$$
\nabla_w L_W = \frac{2}{n_W}\sum_{i\in W} r_i x_i, \qquad \frac{\partial L_W}{\partial b} = \frac{2}{n_W}\sum_{i \in W} r_i .
$$

**Splitting by micro-batch.** The micro-batch $j$ mean gradient is $g^w_j = \frac{2}{m_j} X_j^\top r_j = \frac{2}{m_j}\sum_{i\in j} r_i x_i$. Multiply by $m_j/2$ to recover the partial sum, add over $j$, and divide by $n_W$:

$$
\nabla_w L_W = \frac{2}{n_W}\sum_{j=1}^{J}\sum_{i\in j} r_i x_i
= \sum_{j=1}^{J} \frac{m_j}{n_W}\, g^w_j .
$$

The bias works the same way. So the scale for micro-batch $j$ is $s_j = m_j / n_W$.

**When is it $1/N$?** If all $J = N$ micro-batches have $m$ rows, $n_W = Nm$ and $s_j = m/(Nm) = 1/N$. That is where the usual `loss = loss / accum_steps` comes from. It is a special case:

| window | $m_j$ | correct $s_j$ | $1/\text{accum\_steps}$ | $1/J$ |
|---|---|---|---|---|
| full, all full | `m, m, m` | `1/3` each | `1/3` | `1/3` |
| short last micro-batch (Example 3) | `2, 2, 1` | `2/5, 2/5, 1/5` | `1/3` each | `1/3` each |
| short last window (Example 2, window 2) | `2` | `1` | `1/2` | `1` |

**Why the step must be inside the window, not per micro-batch.** The identity above holds only if every $g_j$ is evaluated at the same $(w, b)$. Step after micro-batch 1 and micro-batch 2's gradient is taken at a different point, so the sum is no longer $\nabla L_W$ at any single point.

## 4. Trace an example by hand

**Example 3**: $x = 1, 2, 3, 4, 5$ (shape `(5, 1)`), $y = 1$ everywhere, `w = [0]`, `b = 0`, `lr = 0.02`, `micro_batch_size = 2`, `accum_steps = 3`. The starts are `0, 2, 4`, giving micro-batches of 2, 2 and 1 rows, all in one window with $n_W = 5$. At $w = b = 0$, every residual is $r = -1$.

| micro-batch | rows | $m_j$ | `Xm.T @ r` | mean `dw` = $(2/m_j)$ · that | mean `db` | scale $m_j/5$ |
|---|---|---|---|---|---|---|
| 1 | x = 1, 2 | 2 | `-3` | `-3` | `-2` | `0.4` |
| 2 | x = 3, 4 | 2 | `-7` | `-7` | `-2` | `0.4` |
| 3 | x = 5 | 1 | `-5` | `-10` | `-2` | `0.2` |

Accumulated: `acc_w = 0.4·-3 + 0.4·-7 + 0.2·-10 = -6` and `acc_b = -2`. One step: `w = 0 - 0.02·-6 = [0.12]`, `b = 0.04`. Check against the large batch: $\frac{2}{5}\sum x_i r_i = \frac{2}{5}(-15) = -6$. Same.

Weighting each micro-batch by $1/3$ gives `acc_w = -20/3`, so `w = [0.1333]`. The one-row micro-batch's gradient `-10` was counted as if it were a third of the data.

**Example 2**: six rows, `micro_batch_size = 2`, `accum_steps = 2`, `lr = 0.1`, starting from zeros. Three micro-batches, so window 1 holds micro-batches 1 and 2 (4 rows), and window 2 holds micro-batch 3 alone (2 rows).

| window | micro-batch | mean `dw` | mean `db` | scale | after the step |
|---|---|---|---|---|---|
| 1 | rows `[1,0],[0,1]` | `[-1, -2]` | `-3` | `2/4` | |
| 1 | rows `[1,1],[2,1]` | `[-11, -7]` | `-7` | `2/4` | `w = [0.6, 0.45]`, `b = 0.5` |
| 2 | rows `[1,-1],[0,2]` | `[0.65, -5.85]` | `-1.95` | `2/2` | `w = [0.535, 1.035]`, `b = 0.695` |

Window 2's residuals are computed with the parameters window 1 produced: `r = [0.65, -2.6]`. Scaling window 2 by `1/accum_steps = 0.5` would halve its step and give `[0.5675, 0.7425]`. Not resetting the accumulator would add window 1's gradient again and give `[1.135, 1.485]`.

## 5. Key idea: count rows, not micro-batches

The scale depends only on how many rows each micro-batch has relative to its window. That makes the general rule simpler than the special cases: compute `n_window` once per window, then use `m / n_window` for every micro-batch. You never need an `if` for "is this the last micro-batch" or "is this window short".

The same principle shows up in LLM training, where the loss is averaged over tokens and micro-batches carry different numbers of non-padding tokens. Weighting each micro-batch's mean loss by $1/N$ silently overweights short sequences. The fix is the same: weight by token count over the window's total token count.

## 6. Plan before you code

```
starts = [0, mbs, 2*mbs, ...] up to n          # one per micro-batch
for each group of accum_steps consecutive starts:   # one window
    n_window = rows from the first start to min(last start + mbs, n)
    acc_w, acc_b = zeros
    for each start s in the group:
        Xm, ym = rows s .. s+mbs                   # (m, d), (m,)
        r = Xm w + b - ym                          # (m,)
        acc += (m / n_window) * mean gradient
    w, b -= lr * acc                               # exactly one step
return w, b
```

## 7. Build it one piece at a time

**Step 1: list the micro-batches, then group them.** `range(0, n, micro_batch_size)` gives each micro-batch's first row. Slicing that list in chunks of `accum_steps` gives the windows, and Python slicing hands you a short last chunk for free.

```python
starts = list(range(0, n, micro_batch_size))      # e.g. n=5, mbs=2 -> [0, 2, 4]
for g in range(0, len(starts), accum_steps):
    window = starts[g:g + accum_steps]            # last window may be shorter
```

**Step 2: count the window's rows.** The window runs from its first start to the end of its last micro-batch, clipped at `n` because that micro-batch may be short.

```python
    lo = window[0]
    hi = min(window[-1] + micro_batch_size, n)
    n_window = hi - lo                            # e.g. 5 in Example 3, not 6
```

**Step 3: accumulate scaled micro-batch gradients.** The accumulator is created inside the window loop, which is your `zero_grad()`.

```python
    acc_w = np.zeros_like(w)                      # (d,)
    acc_b = 0.0
    for s in window:
        Xm = X[s:s + micro_batch_size]            # (m, d); slicing past n just stops at n
        ym = y[s:s + micro_batch_size]            # (m,)
        m = Xm.shape[0]
        r = Xm @ w + b - ym                       # (m,); w is (d,), so this stays 1-D
        scale = m / n_window
        acc_w += scale * (2.0 / m) * (Xm.T @ r)   # (d, m) @ (m,) -> (d,)
        acc_b += scale * (2.0 / m) * np.sum(r)
```

`scale * (2 / m)` simplifies to `2 / n_window`. Keeping the two factors separate mirrors what a framework does: the backward pass gives you the micro-batch mean gradient, and you scale the loss before calling it.

**Step 4: step once, after the inner loop.** Indentation is the whole bug here: one level deeper and you step every micro-batch.

```python
    w = w - lr * acc_w                            # new array, input not modified
    b = b - lr * acc_b
```

## 8. Full solution

```python
# NumPy for slicing and the per-micro-batch matrix products
import numpy as np


# one pass of SGD on MSE linear regression, one optimizer step per window of micro-batches
def train_with_grad_accumulation(X, y, w, b, lr, micro_batch_size, accum_steps):
    n = X.shape[0]  # total rows
    w = np.array(w, dtype=float)  # private float copy so the caller's array is untouched
    b = float(b)  # plain float bias
    starts = list(range(0, n, micro_batch_size))  # first row of each micro-batch, in order

    for g in range(0, len(starts), accum_steps):  # each group of accum_steps micro-batches is a window
        window = starts[g:g + accum_steps]  # the last window may hold fewer micro-batches
        lo = window[0]  # first row of the window
        hi = min(window[-1] + micro_batch_size, n)  # one past its last row; the last micro-batch may be short
        n_window = hi - lo  # rows in the window: the large batch's loss divides by this

        acc_w = np.zeros_like(w)  # fresh accumulator each window, the zero_grad() step
        acc_b = 0.0  # bias accumulator
        for s in window:  # micro-batches in order, all at the same (w, b)
            Xm = X[s:s + micro_batch_size]  # (m, d) rows of this micro-batch
            ym = y[s:s + micro_batch_size]  # (m,) matching targets
            m = Xm.shape[0]  # actual size, smaller for the last micro-batch
            r = Xm @ w + b - ym  # residuals at the window's frozen parameters, (m,)
            scale = m / n_window  # this micro-batch's share of the window's rows
            acc_w += scale * (2.0 / m) * (Xm.T @ r)  # scaled micro-batch mean gradient, (d,)
            acc_b += scale * (2.0 / m) * np.sum(r)  # same for the bias

        w = w - lr * acc_w  # exactly one optimizer step per window, after every micro-batch
        b = b - lr * acc_b  # bias steps with the same accumulated gradient
    return w, float(b)  # parameters after the whole pass
```

## 9. How the test cases map to the code

| test case | expected `w`, `b` (from trace.py) | what it checks |
|---|---|---|
| Example 1 | `[1.5]`, `0.5` | 4 one-row micro-batches in one window equal one full-batch step |
| Example 2 | `[0.535, 1.035]`, `0.695` | the short last window still steps, with scale `1` |
| Example 3 | `[0.12]`, `0.04` | micro-batches of 2, 2, 1: scales `0.4, 0.4, 0.2` |
| even split, one window | `[0.1103, -0.1816, 0.2085]`, `-0.155073` | the textbook case where `1/accum_steps` is right |
| short last window | `[-0.2202, 0.6789]`, `-0.092552` | windows of 4 and 2 equal micro-batches |
| short last micro-batch | `[0.2056, -0.0886, 0.1506]`, `0.0228791` | one window of 4, 4, 2 rows |
| four full windows | `[1.2999, -0.4403, 1.1824]`, `-0.23491` | the accumulator must reset each window |
| accum_steps 1 | `[-0.6134, -1.0531]`, `-0.27273` | reduces to plain mini-batch SGD |
| window larger than data | `[-0.1052, -0.1246]`, `0.0523066` | one short window of 2, 2, 1 rows: a full-batch step |
| micro-batch of one row | `[-0.1667, -0.2257, -0.8321, 0.6736]`, `-0.217921` | windows of 3, 3, 1 rows |
| both short, many windows | `[0.0389, -0.3355, 0.1213, 0.0832, -0.0413]`, `-0.0629118` | 35 rows: last window is 4, 4, 3 |
| one micro-batch is everything | `[0.3316, -0.364]`, `-0.146395` | a single micro-batch in a window asking for 3 |

## 10. Complexity

One pass is $O(nd)$ time, the same arithmetic as large-batch training on the same rows: accumulation buys nothing in compute. What it buys is memory. Activations scale with the rows in one forward pass, so peak memory is $O(\text{micro\_batch\_size}\cdot d)$ for the data plus $O(d)$ for the accumulator, instead of $O(\text{micro\_batch\_size}\cdot\text{accum\_steps}\cdot d)$. For a neural network the accumulator is a full copy of the gradients, the same size as the model. The cost is wall-clock time: `accum_steps` sequential passes run slower than one big parallel pass on hardware that could fit it. In practice you combine both: data parallelism across GPUs (problem 92) and accumulation on each GPU, giving an effective batch of world size × micro-batch size × accumulation steps.

## 11. If you got Wrong Answer

- **Example 1 gives `[6.]` instead of `[1.5]`.** You added micro-batch gradients without scaling (`wrong_no_scaling.py`). The step is `accum_steps` times too big.
- **Example 1 gives `[1.1487]`.** You stepped inside the micro-batch loop (`wrong_step_every_microbatch.py`). Move the update out one level.
- **Example 2 gives `[0.5675, 0.7425]` and Example 3 gives `[0.1333]`.** You scaled by `1 / accum_steps` (`wrong_fixed_one_over_accum_steps.py`), which is wrong for both a short window and a short micro-batch.
- **Example 2 passes but Example 3 gives `[0.1333]`.** You scaled by `1 / (micro-batches in the window)` (`wrong_mean_of_microbatch_means.py`). Weight by rows.
- **Example 2 gives `[0.6, 0.45]`.** You skipped the short last window (`wrong_drop_last_window.py`); those are the parameters after window 1 only.
- **Example 2 gives `[1.135, 1.485]`.** The accumulator was never reset (`wrong_no_zero_grad.py`).

## 12. Follow-ups an interviewer might ask

- *Is accumulation exactly equivalent to a larger batch for a real network?* For the gradient, yes, if the scaling is right. BatchNorm is the exception: its statistics are computed per micro-batch, so they are noisier. LayerNorm and RMSNorm work per example and are unaffected.
- *How do you combine it with DDP without wasting bandwidth?* Skip the all-reduce on all but the last micro-batch of each window (`model.no_sync()` in PyTorch), so gradients are synchronized once per optimizer step. Problem 92 (data-parallel-gradient-averaging) covers the weighting across workers.
- *What about gradient clipping and the learning-rate schedule?* Both act once per optimizer step, on the accumulated gradient. Clip after accumulation (problem 55), and advance the scheduler (problem 54) once per window, not per micro-batch.
- *For token-level cross-entropy, what is $n_W$?* The number of non-padding tokens in the window, not the number of sequences. Count it before the window starts, or accumulate summed losses and divide once at the end.
- *Does it change Adam?* No. Adam (problem 52) sees one gradient per step, the accumulated one, so its moment estimates match large-batch training.
