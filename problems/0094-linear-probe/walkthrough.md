## 1. What the problem is really asking

A linear probe is the most common first experiment in interpretability: freeze a model, collect its hidden activations on a labeled dataset, and fit a logistic regression on top. If the probe classifies well, the property is *linearly decodable* from that layer. Under the story, this is problem 13 (logistic-regression-gd) run twice, plus an accuracy count.

The second run is the part that makes it science rather than curve fitting. A probe with many input dimensions and few examples can fit nearly any labeling, including a random one. So you train a **control probe** on the same activations with the labels shuffled. If the control also scores 100%, the real probe's 100% tells you nothing. Hewitt and Liang (2019) call the gap between the two *selectivity*.

The judge compares a 4-tuple `(w, b, accuracy, control_accuracy)` with the reference at `rtol=1e-6`. `w` and `b` pin down the training trajectory (same init, same gradient, same update order), and the two accuracies pin down the threshold rule and the control.

## 2. Understand the inputs before writing anything

| name | what it is | how you use it |
|---|---|---|
| `acts` | float array `(n, d)` | the frozen activations; the probe's features $X$ |
| `labels` | int array `(n,)`, values 0 or 1 | the real targets; cast to float for the gradient |
| `perm` | int array `(n,)`, a permutation of `0..n-1` | control targets are `labels[perm]` |
| `lr` | float `> 0` | step size $\eta$ for both probes |
| `n_iters` | int, `0..1000` | exact number of updates for both probes |
| return | `(w, b, accuracy, control_accuracy)` | `w` shape `(d,)`; the rest are Python floats |

Details that are easy to miss:

- **The bias is required.** Real activations are not centered. In "concept direction" every column's mean is around 1.5; in "offset activations" it's around 4.
- **`labels[perm]`, not `acts[perm]`.** Row `i` of `acts` keeps its place, and the label at position `i` becomes `labels[perm[i]]`. Permuting the rows of `acts` instead pairs row `perm[i]` with label `i`, which is the *inverse* permutation, a different control.
- **`>= 0`, not `> 0`.** A logit of exactly 0 is class 1. With `n_iters = 0` every logit is exactly 0, so every prediction is 1 and accuracy is the fraction of positive labels.
- **The control is scored against its own labels.** It was trained to predict `labels[perm]`; its accuracy is measured there.
- **The randomness is passed in.** You never call `np.random` yourself, so the answer is fully determined by the inputs.

## 3. The math

The probe maps an activation row $x_i \in \mathbb{R}^d$ to a probability

$$
z_i = x_i^\top w + b, \qquad p_i = \sigma(z_i) = \frac{1}{1 + e^{-z_i}},
$$

and is trained on the mean binary cross-entropy

$$
L(w, b) = -\frac{1}{n} \sum_{i=1}^{n} \Big[ y_i \log p_i + (1 - y_i) \log (1 - p_i) \Big].
$$

**The sigmoid's derivative.** From $\sigma(z) = (1 + e^{-z})^{-1}$,

$$
\sigma'(z) = \frac{e^{-z}}{(1 + e^{-z})^2} = \sigma(z)\big(1 - \sigma(z)\big).
$$

**The gradient with respect to one logit.** Only term $i$ depends on $z_i$, and $\partial p_i / \partial z_i = p_i(1 - p_i)$:

$$
\frac{\partial L}{\partial z_i} = -\frac{1}{n}\left[\frac{y_i}{p_i} - \frac{1 - y_i}{1 - p_i}\right] p_i (1 - p_i) = -\frac{1}{n}\big[y_i(1 - p_i) - (1 - y_i) p_i\big] = \frac{p_i - y_i}{n}.
$$

**The parameter gradients.** Since $\partial z_i / \partial w = x_i$ and $\partial z_i / \partial b = 1$, summing over rows gives

$$
\nabla_w L = \frac{1}{n} X^\top (p - y) \in \mathbb{R}^d, \qquad \frac{\partial L}{\partial b} = \frac{1}{n} \sum_{i=1}^n (p_i - y_i).
$$

**The update**, from $w_0 = \mathbf{0}$, $b_0 = 0$, for $t = 0, \dots, T - 1$:

$$
w_{t+1} = w_t - \eta \nabla_w L(w_t, b_t), \qquad b_{t+1} = b_t - \eta \frac{\partial L}{\partial b}(w_t, b_t).
$$

Both gradients are evaluated at the *same* $(w_t, b_t)$.

**Accuracy.** The prediction is $\hat y_i = [z_i \ge 0]$, which equals $[p_i \ge 0.5]$ because $\sigma$ is increasing and $\sigma(0) = 0.5$. Accuracy is $\frac{1}{n}\sum_i [\hat y_i = y_i]$. Thresholding the logit rather than the probability avoids one rounding trap: for a logit like $-10^{-17}$, the computed sigmoid rounds to exactly `0.5`, so `p >= 0.5` would say class 1 while the true sign says class 0.

**The control.** With $\pi$ = `perm`, define $y^{\text{ctrl}}_i = y_{\pi(i)}$. Run the same training from zero to get $(w^c, b^c)$ and report $\frac{1}{n}\sum_i [\hat y^c_i = y^{\text{ctrl}}_i]$. The shuffled labels keep the same class balance as the real ones, so the control isolates one question: how well can this probe fit labels that carry *no* information about the activations?

**Stability.** Use the stable sigmoid from problem 13: compute $e = e^{-|z|} \in (0, 1]$ and return $1/(1+e)$ where $z \ge 0$ and $e/(1+e)$ elsewhere. Neither branch can overflow.

## 4. Trace an example by hand

**Example 2:** four activations on the axes, `labels = [1, 1, 0, 0]`, `perm = [1, 2, 3, 0]`, `lr = 1`, one step.

Real probe:

```python
X = [[1, 0], [0, 1], [-1, 0], [0, -1]]      # (4, 2)
z = X @ [0, 0] + 0                          # [0, 0, 0, 0]        (4,)
p = sigmoid(z)                              # [0.5, 0.5, 0.5, 0.5]
g = p - y                                   # [-0.5, -0.5, 0.5, 0.5]
dw = X.T @ g / 4                            # [(-0.5 - 0.5)/4, (-0.5 - 0.5)/4] = [-0.25, -0.25]   (2,)
db = g.mean()                               # 0.0
w = [0.25, 0.25];  b = 0.0
z = X @ w + b                               # [0.25, 0.25, -0.25, -0.25] -> predictions [1, 1, 0, 0]
accuracy = 1.0
```

Control probe: `labels[perm] = labels[[1, 2, 3, 0]] = [1, 0, 0, 1]`.

```python
g = 0.5 - [1, 0, 0, 1]                      # [-0.5, 0.5, 0.5, -0.5]
dw = X.T @ g / 4                            # [(-0.5 - 0.5)/4, (0.5 + 0.5)/4] = [-0.25, 0.25]
w_c = [0.25, -0.25];  b_c = 0.0
z = X @ w_c                                 # [0.25, -0.25, -0.25, 0.25] -> [1, 0, 0, 1]
control_accuracy = 1.0
```

The reference returns `([0.25, 0.25], 0, 1, 1)`. With four points in two dimensions, even the shuffled labeling is linearly separable, so the control is perfect too. That is the whole reason controls exist.

**Example 1** is the more realistic one: six 2-d points split by the first coordinate, 200 steps at `lr = 0.5`. The real probe ends at `w = [3.2151, 0.5988]`, `b = -4.86769`, with logits `[2.16, 5.08, 4.37, -2.66, -1.65, -3.97]`: all six correct, accuracy `1`. The control labels are `labels[[3, 0, 4, 1, 5, 2]] = [0, 1, 0, 1, 0, 1]`. Its probe reaches logits `[-0.30, -0.91, -0.57, 0.59, 0.27, 0.91]`, predictions `[0, 0, 0, 1, 1, 1]`, which match 4 of 6 shuffled labels: `control_accuracy = 0.666667`. A gap of a third is the evidence that the first coordinate really carries the label.

**"wide activations memorize"** shows the other side. With 24 rows and 20 dimensions, the reference reports `accuracy = 1` *and* `control_accuracy = 1`. A probe that wide can fit anything, so its perfect accuracy is not evidence of structure.

## 5. Key idea: write the trainer once

Every bug in the control comes from the control being written as a second, slightly different copy of the training code. Factor training and scoring into two helpers, `train_probe(X, y)` and `accuracy(X, y, w, b)`, and call each twice with different `y`. Then the control is guaranteed to use the same init, learning rate, iteration count, bias and threshold as the real probe, and the only thing that differs is the label vector, which is the point of a control.

## 6. Plan before you code

```
y      = labels as float                          # (n,)
w, b   = train(acts, y)                           # zeros init, n_iters GD steps
acc    = mean((acts @ w + b >= 0) == y)
y_ctrl = y[perm]                                  # move labels, not rows
w_c, b_c = train(acts, y_ctrl)                    # independent, same hyperparameters
ctrl   = mean((acts @ w_c + b_c >= 0) == y_ctrl)  # score against y_ctrl
return w, float(b), float(acc), float(ctrl)
```

| variant | Example 1 control | "zero iterations" accuracy | "imbalanced labels" accuracy |
|---|---|---|---|
| reference | `0.666667` | `0.4` | `1` |
| no bias | `0.833333` | `0.4` | `0.666667` |
| real probe scored on shuffled labels | `0.333333` | `0.4` | `1` |
| control scored on real labels | `0` | `0.4` | `1` |
| `> 0` threshold | `0.666667` | `0.6` | `1` |

## 7. Build it one piece at a time

**Step 1: the stable sigmoid.** Exactly problem 13's.

```python
def sigmoid(z):
    e = np.exp(-np.abs(z))                                   # (n,), in (0, 1]
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))  # (n,)
```

**Step 2: the trainer.** One gradient, computed once per iteration and used for both parameters.

```python
def train_probe(X, y, lr, n_iters):
    n, d = X.shape
    w, b = np.zeros(d), 0.0                  # (d,), scalar
    for _ in range(n_iters):
        g = sigmoid(X @ w + b) - y           # (n, d) @ (d,) -> (n,); scalar b broadcasts
        w = w - lr * (X.T @ g) / n           # (d, n) @ (n,) -> (d,)
        b = b - lr * np.mean(g)              # scalar
    return w, float(b)
```

Leaving out `b` here is the plan's classic bug. On "imbalanced labels" (3 positives in 30, the positive rows shifted by +2.5) the reference reaches `b = -3.70636` and accuracy `1`; without a bias the probe can only cut through the origin and stalls at `0.666667`.

**Step 3: the scorer.**

```python
def accuracy(X, y, w, b):
    pred = (X @ w + b >= 0).astype(float)    # (n,) of 0.0 / 1.0
    return float(np.mean(pred == y))         # fraction correct, as a Python float
```

Comparing against `y` as floats is safe here because both sides are exactly `0.0` or `1.0`.

**Step 4: the two probes.**

```python
y = labels.astype(float)                     # (n,)
w, b = train_probe(acts, y, lr, n_iters)
y_ctrl = y[perm]                             # (n,): y_ctrl[i] = y[perm[i]]
w_c, b_c = train_probe(acts, y_ctrl, lr, n_iters)
```

The control weights are not returned, but they must be trained: an untrained "control" is no control at all.

## 8. Full solution

```python
# NumPy for exp, where and matrix-vector products
import numpy as np


# a sigmoid that never overflows: only exp(-|z|) is ever computed
def sigmoid(z):
    # e is in (0, 1], so neither branch below can overflow
    e = np.exp(-np.abs(z))
    # z >= 0 uses 1/(1+e^-z); z < 0 uses e^z/(1+e^z); both built from the safe e
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


# full-batch gradient descent on mean BCE from zeros; the same trainer serves both probes
def train_probe(X, y, lr, n_iters):
    # n rows of activations, d dimensions
    n, d = X.shape
    # the spec fixes the init: zero weights
    w = np.zeros(d)
    # and a zero bias (the probe must have one)
    b = 0.0
    # exactly n_iters updates
    for _ in range(n_iters):
        # dL/dz times n for every row, (n,); one g feeds both updates
        g = sigmoid(X @ w + b) - y
        # weight gradient of the mean loss, (d, n) @ (n,) -> (d,)
        dw = X.T @ g / n
        # bias gradient from the same g, so the update is simultaneous
        db = np.mean(g)
        # step the weights downhill
        w = w - lr * dw
        # step the bias downhill
        b = b - lr * db
    # bias as a Python float, as the return contract asks
    return w, float(b)


# fraction of rows whose thresholded prediction matches y
def accuracy(X, y, w, b):
    # class 1 when the logit is >= 0, so a logit of exactly 0 counts as 1
    pred = (X @ w + b >= 0).astype(float)
    # both sides are exact 0.0 / 1.0, so == is safe; return a Python float
    return float(np.mean(pred == y))


# train the real probe and a shuffled-label control; return (w, b, accuracy, control_accuracy)
def linear_probe(acts: np.ndarray, labels: np.ndarray, perm: np.ndarray, lr: float, n_iters: int) -> tuple:
    # int labels become float targets for the gradient
    y = labels.astype(float)
    # the real probe on the real labels
    w, b = train_probe(acts, y, lr, n_iters)
    # its accuracy on the rows it was trained on
    acc = accuracy(acts, y, w, b)
    # control targets: rows stay put, labels move, y_ctrl[i] = y[perm[i]]
    y_ctrl = y[perm]
    # an independent probe with the same init and hyperparameters, on the shuffled labels
    w_c, b_c = train_probe(acts, y_ctrl, lr, n_iters)
    # score the control against the labels it was trained on
    control_acc = accuracy(acts, y_ctrl, w_c, b_c)
    # the real probe's parameters plus both accuracies
    return w, b, acc, control_acc
```

## 9. How the test cases map to the code

| test case | expected (from the reference) | what it checks |
|---|---|---|
| Example 1 | `([3.2151, 0.5988], -4.86769, 1, 0.666667)` | a real gap between probe and control |
| Example 2 | `([0.25, 0.25], 0, 1, 1)` | one exact step for each probe; `labels[perm]` indexing |
| zero iterations | `([0, 0, 0], 0, 0.4, 0.4)` | all logits are 0, so the `>= 0` rule predicts class 1 everywhere |
| concept direction | `b = -0.656845`, accuracies `0.875`, `0.608333` | 120 offset activations; the general case |
| offset activations | `b = -0.303442`, accuracies `0.833333`, `0.55` | rows centered near 4; needs the bias |
| wide activations memorize | `b = 1.03082`, accuracies `1`, `1` | 20 dimensions for 24 rows: the control fits random labels too |
| imbalanced labels | `b = -3.70636`, accuracies `1`, `0.866667` | 3 positives in 30; without a bias the probe stalls |
| identity permutation | `b = -2.25856`, accuracies `1`, `1` | `perm = arange(n)`: the control equals the real probe |

## 10. Complexity

- **Time:** $O(T\, n d)$ for each probe, so $O(2Tnd)$ in total: two matrix-vector products per step.
- **Memory:** $O(n + d)$ beyond the input.

In real interpretability work, $n$ is tens of thousands of tokens and $d$ is the model width (768 to 8192+), and you probe every layer. Full-batch gradient descent is too slow there; people use L-BFGS (scikit-learn's default) or minibatch Adam, with L2 regularization. The control matters more as $d$ grows: once $d$ approaches $n$, both probes hit 100% and only the gap means anything. Good practice is to report several shuffles (several `perm`s) and the mean and spread of the control accuracy, and to score on held-out rows rather than the training rows used here.

## 11. If you got Wrong Answer

- **`b` is `0` and accuracy is low on "imbalanced labels" (`0.666667` instead of `1`).** You left out the bias (`wrong_no_bias.py`). Example 2 passes because its data is symmetric about the origin and its bias gradient is 0.
- **`control_accuracy` is below chance, e.g. `0.333333` on Example 1.** You never trained a control: you scored the real probe against `labels[perm]` (`wrong_no_control_probe.py`). The control needs its own weights.
- **`control_accuracy` is `0` on Example 1.** You trained the control on `labels[perm]` but scored it against `labels` (`wrong_control_scored_on_true_labels.py`).
- **Only the control is off, slightly: `0.833333` instead of `0.666667` on Example 1.** You permuted the rows of `acts` instead of the labels (`wrong_shuffled_acts.py`). That pairs row `perm[i]` with label `i`, the inverse of the permutation asked for. Example 2 hides it only by luck: both pairings happen to be separable there.
- **Only "zero iterations" fails, with `0.6` instead of `0.4`.** Your threshold is `> 0` (`wrong_strict_threshold.py`). Logits of exactly 0 must count as class 1.

## 12. Follow-ups an interviewer might ask

- *Why not just report probe accuracy?* A high-capacity probe can fit anything. "wide activations memorize" gets 100% on both real and shuffled labels. Report selectivity (accuracy minus control accuracy), or compare against a probe on a random-init model's activations.
- *Why a linear probe and not an MLP?* An MLP probe can compute the property itself from the activations, so success says less about the model. Linear decodability is a stronger, more interpretable claim, and the probe direction $w$ can then be used for steering or ablation.
- *Does a good probe mean the model uses that feature?* No. Probing is correlational. To show the model *uses* the direction, intervene on it: ablate or patch it and measure the change in output. Problem 95 (activation-patching) does exactly that for single units.
- *How would you choose the regularization?* Cross-validate L2 strength on held-out rows, and keep the control's accuracy near chance. Hewitt and Liang recommend picking probe capacity by selectivity, not raw accuracy.
- *How does this relate to problem 13?* It *is* problem 13 (logistic-regression-gd), twice. The new content is the experimental design: a control with the same hyperparameters and a fixed, passed-in permutation so the result is reproducible.
