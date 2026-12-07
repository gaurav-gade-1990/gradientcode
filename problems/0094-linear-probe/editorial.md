## Approach

A probe is logistic regression on activations. The only new parts are the control and the bookkeeping, so write the trainer once and call it twice.

With $z = Xw + b$ and $p = \sigma(z)$, the gradient of the mean cross-entropy with respect to the logits is $(p - y)/n$, so

$$
\nabla_w L = \frac{1}{n} X^\top (p - y), \qquad \frac{\partial L}{\partial b} = \frac{1}{n} \sum_i (p_i - y_i).
$$

Predict 1 when $z \ge 0$, which is the same as $p \ge 0.5$. Threshold the logit, not the probability: it avoids a rounding question and is cheaper.

The control keeps every activation row in place and moves the labels: $y^{\text{ctrl}} = $ `labels[perm]`. It is trained from scratch with the same hyperparameters and scored against the labels it was trained on. If the control also scores high, the probe is memorizing, not reading out a property.

```python
def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))

def train_probe(X, y, lr, n_iters):
    n, d = X.shape
    w, b = np.zeros(d), 0.0
    for _ in range(n_iters):
        g = sigmoid(X @ w + b) - y
        w, b = w - lr * X.T @ g / n, b - lr * np.mean(g)
    return w, float(b)

def accuracy(X, y, w, b):
    return float(np.mean((X @ w + b >= 0).astype(float) == y))

def linear_probe(acts, labels, perm, lr, n_iters):
    y = labels.astype(float)
    w, b = train_probe(acts, y, lr, n_iters)
    y_ctrl = y[perm]
    w_c, b_c = train_probe(acts, y_ctrl, lr, n_iters)
    return w, b, accuracy(acts, y, w, b), accuracy(acts, y_ctrl, w_c, b_c)
```

## Common mistakes

- **No bias.** Activations are rarely centered. A probe through the origin can't place its boundary between clusters that sit away from zero. On "imbalanced labels" it stalls at 0.67 accuracy instead of 1.
- **No control probe.** Scoring the real probe against shuffled labels is not a control. The control has to be *trained* on the shuffled labels to measure how much a probe of this size can memorize.
- **Scoring the control against the real labels.** It was trained on `labels[perm]`; score it there.
- **Shuffling `acts` instead of `labels`.** `acts[perm]` with `labels` pairs row `perm[i]` with label `i`, which is the inverse permutation of the one asked for.
- **`> 0` instead of `>= 0`.** With `n_iters = 0` every logit is exactly 0 and every prediction must be 1.

## Complexity

- **Time:** $O(T\, n d)$ for $T$ iterations, twice (real and control).
- **Space:** $O(n + d)$ beyond the input.
