import numpy as np

# Bug: no control probe is trained. The real probe is just scored against the shuffled labels,
# which measures nothing about how much a probe can memorize.


def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


def linear_probe(acts, labels, perm, lr, n_iters):
    y = labels.astype(float)
    n, d = acts.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(n_iters):
        g = sigmoid(acts @ w + b) - y
        w, b = w - lr * acts.T @ g / n, b - lr * np.mean(g)
    pred = (acts @ w + b >= 0).astype(float)
    return w, float(b), float(np.mean(pred == y)), float(np.mean(pred == y[perm]))
