import numpy as np


def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1.0 / (1.0 + e), e / (1.0 + e))


def train_probe(X, y, lr, n_iters):
    n, d = X.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(n_iters):
        g = sigmoid(X @ w + b) - y
        dw = X.T @ g / n
        db = np.mean(g)
        w = w - lr * dw
        b = b - lr * db
    return w, float(b)


def accuracy(X, y, w, b):
    pred = (X @ w + b >= 0).astype(float)
    return float(np.mean(pred == y))


def linear_probe(acts: np.ndarray, labels: np.ndarray, perm: np.ndarray, lr: float, n_iters: int) -> tuple:
    y = labels.astype(float)
    w, b = train_probe(acts, y, lr, n_iters)
    acc = accuracy(acts, y, w, b)
    y_ctrl = y[perm]
    w_c, b_c = train_probe(acts, y_ctrl, lr, n_iters)
    control_acc = accuracy(acts, y_ctrl, w_c, b_c)
    return w, b, acc, control_acc
