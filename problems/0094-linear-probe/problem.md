A **linear probe** asks whether a model's hidden activations linearly encode some property. You train a logistic regression classifier on frozen activations and report its accuracy. High accuracy alone is weak evidence, though: with enough dimensions a probe can fit almost any labeling. So you also train a **control probe** on the same activations with the labels shuffled. The gap between the two accuracies is what tells you the property is really there.

Implement both probes.

**The probe.** Given activations $X$ of shape $(n, d)$ and binary targets $y \in \{0, 1\}^n$, train $p = \sigma(Xw + b)$ on the mean binary cross-entropy with full-batch gradient descent, where $\sigma(z) = 1 / (1 + e^{-z})$. Start from $w = \mathbf{0}$ and $b = 0$, and run exactly `n_iters` iterations. Each iteration:

1. computes $p = \sigma(Xw + b)$ with the current parameters,
2. computes $\nabla_w L = \frac{1}{n} X^\top (p - y)$ and $\partial L / \partial b = \frac{1}{n} \sum_i (p_i - y_i)$,
3. updates both at once: $w \leftarrow w - \eta\, \nabla_w L$ and $b \leftarrow b - \eta\, \partial L/\partial b$.

The probe **must** have the bias $b$. Use a numerically stable sigmoid.

**Accuracy.** A probe predicts class 1 for row $i$ when its logit $x_i^\top w + b \ge 0$, and class 0 otherwise. Note the `>=`: a logit of exactly 0 is class 1. Accuracy is the fraction of rows whose prediction equals the target, measured on the same rows the probe was trained on.

**The control.** The shuffle is passed in as `perm`, a permutation of `0..n-1`. The control targets are

$$
y^{\text{ctrl}}_i = \texttt{labels}[\texttt{perm}[i]],
$$

that is, `labels[perm]`. Row $i$ of `acts` keeps its place; only the labels move. Train a second, independent probe on `(acts, labels[perm])` with the same initialization, `lr` and `n_iters`, and score it against `labels[perm]`.

Return a tuple `(w, b, accuracy, control_accuracy)`:

- `w`: float array of shape `(d,)`, the real probe's weights
- `b`: Python float, the real probe's bias
- `accuracy`: Python float in $[0, 1]$, the real probe's accuracy on `labels`
- `control_accuracy`: Python float in $[0, 1]$, the control probe's accuracy on `labels[perm]`

**Constraints**

- `1 <= n <= 200`, `1 <= d <= 32`
- `labels` is an int array of shape `(n,)` with values in `{0, 1}`
- `perm` is an int array of shape `(n,)` holding each of `0..n-1` exactly once
- `0 <= n_iters <= 1000`, `lr > 0`
