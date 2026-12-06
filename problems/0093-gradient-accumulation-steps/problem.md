Your GPU can only fit `micro_batch_size` rows at a time, but you want to train with batches `accum_steps` times larger. Implement **gradient accumulation** for linear regression over one pass of the data: run several small forward/backward passes, add up their gradients, and take one optimizer step per group, so that every step is **exactly** the step you would have taken on the large batch.

The model is $\hat y = Xw + b$, trained with plain SGD at learning rate $\eta$ = `lr` on the mean squared error.

**Micro-batches.** Split the rows of `X` (shape `(n, d)`) and `y` (shape `(n,)`) in order into consecutive micro-batches of `micro_batch_size` rows. Micro-batch $j$ holds rows `j*micro_batch_size` up to (not including) `(j+1)*micro_batch_size`. The last micro-batch holds whatever is left, so it can be **smaller**.

**Windows.** Group the micro-batches in order into windows of `accum_steps` micro-batches each. The last window holds whatever micro-batches are left, so it can have **fewer** than `accum_steps`. Every window, full or short, ends with exactly one optimizer step. No rows are dropped.

**One window.** Let $W$ be the set of rows in the window and $n_W = |W|$ its row count. The window's large-batch loss is

$$
L_W(w, b) = \frac{1}{n_W} \sum_{i \in W} \left( x_i^\top w + b - y_i \right)^2 .
$$

1. With $(w, b)$ held fixed for the whole window, process its micro-batches in order. For each one, compute the gradient of the MSE averaged over that micro-batch, scale it so that the sum over the window equals $\nabla L_W$, and add it to an accumulator that starts at zero for each window. Working out the scale is part of the task.
2. After the window's last micro-batch, update both parameters at once: $w \leftarrow w - \eta\, g^w$, $b \leftarrow b - \eta\, g^b$, where $(g^w, g^b)$ is the accumulated gradient.
3. Reset the accumulator and move to the next window with the updated parameters.

Return a tuple `(w, b)` after the last window: `w` is a float array of shape `(d,)` and `b` is a Python float. Don't modify the inputs in place.

**Constraints**

- `1 <= n <= 60`, `1 <= d <= 5`
- `1 <= micro_batch_size <= n`, `1 <= accum_steps <= 10`
- `w` has shape `(d,)`; `b` is a float; `lr > 0`
