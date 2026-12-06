import numpy as np

# Bug: predicts class 1 only when the logit is strictly positive (p > 0.5), so a logit of exactly 0 counts as class 0.


def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


def train_probe(X, y, lr, n_iters):
    n, d = X.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(n_iters):
        g = sigmoid(X @ w + b) - y
        w, b = w - lr * X.T @ g / n, b - lr * np.mean(g)
    return w, float(b)


def accuracy(X, y, w, b):
    return float(np.mean((X @ w + b > 0).astype(float) == y))


def linear_probe(acts, labels, perm, lr, n_iters):
    y = labels.astype(float)
    w, b = train_probe(acts, y, lr, n_iters)
    w_c, b_c = train_probe(acts, y[perm], lr, n_iters)
    return w, b, accuracy(acts, y, w, b), accuracy(acts, y[perm], w_c, b_c)
