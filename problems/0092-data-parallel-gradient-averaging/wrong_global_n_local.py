import numpy as np


# Bug: each worker divides its local sum by the global n, then the results are
# averaged over K as DDP does. That double-divides: the step is K times too small.
def data_parallel_sgd_step(w, b, X_shards, y_shards, lr):
    K = len(X_shards)
    d = w.shape[0]
    n = sum(Xk.shape[0] for Xk in X_shards)
    local_dw = np.zeros((K, d))
    local_db = np.zeros(K)
    for k in range(K):
        Xk, yk = X_shards[k], y_shards[k]
        r = Xk @ w + b - yk
        local_dw[k] = (2.0 / n) * (Xk.T @ r)
        local_db[k] = (2.0 / n) * np.sum(r)
    dw = local_dw.mean(axis=0)
    db = float(local_db.mean())
    return w - lr * dw, float(b - lr * db), local_dw, local_db
