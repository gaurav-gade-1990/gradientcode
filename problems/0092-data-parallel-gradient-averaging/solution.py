import numpy as np


def data_parallel_sgd_step(w, b, X_shards, y_shards, lr):
    K = len(X_shards)
    d = w.shape[0]
    counts = np.array([Xk.shape[0] for Xk in X_shards], dtype=float)  # (K,)
    n = counts.sum()

    local_dw = np.zeros((K, d))
    local_db = np.zeros(K)
    for k in range(K):
        Xk, yk = X_shards[k], y_shards[k]
        nk = Xk.shape[0]
        if nk == 0:
            continue                                   # no rows, no mean: leave zeros
        r = Xk @ w + b - yk                            # (n_k,)
        local_dw[k] = (2.0 / nk) * (Xk.T @ r)          # (d,)
        local_db[k] = (2.0 / nk) * np.sum(r)

    weights = counts / n                               # (K,), n_k / n, sums to 1
    dw = weights @ local_dw                            # (d,) full-batch gradient
    db = float(weights @ local_db)
    return w - lr * dw, float(b - lr * db), local_dw, local_db
