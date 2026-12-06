import numpy as np

# Bug: the probe has no bias term, so it can only draw hyperplanes through the origin.


def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


def train_probe(X, y, lr, n_iters):
    n, d = X.shape
    w = np.zeros(d)
    for _ in range(n_iters):
        g = sigmoid(X @ w) - y
        w = w - lr * X.T @ g / n
    return w, 0.0


def accuracy(X, y, w, b):
    return float(np.mean((X @ w + b >= 0).astype(float) == y))


def linear_probe(acts, labels, perm, lr, n_iters):
    y = labels.astype(float)
    w, b = train_probe(acts, y, lr, n_iters)
    y_ctrl = y[perm]
    w_c, b_c = train_probe(acts, y_ctrl, lr, n_iters)
    return w, b, accuracy(acts, y, w, b), accuracy(acts, y_ctrl, w_c, b_c)
