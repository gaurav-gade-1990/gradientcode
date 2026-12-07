import numpy as np

# Bug: the control permutes the rows of acts instead of the labels. That pairs acts[perm[i]] with labels[i],
# which is a different random relabeling from the one the spec asks for (acts[i] with labels[perm[i]]).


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
    return float(np.mean((X @ w + b >= 0).astype(float) == y))


def linear_probe(acts, labels, perm, lr, n_iters):
    y = labels.astype(float)
    w, b = train_probe(acts, y, lr, n_iters)
    Xc = acts[perm]
    w_c, b_c = train_probe(Xc, y, lr, n_iters)
    return w, b, accuracy(acts, y, w, b), accuracy(Xc, y, w_c, b_c)
