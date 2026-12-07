import numpy as np


# Bug: averages the K local gradients with weight 1/K. That is the full-batch
# gradient only when every shard has the same size.
def data_parallel_sgd_step(w, b, X_shards, y_shards, lr):
    K = len(X_shards)
    d = w.shape[0]
    local_dw = np.zeros((K, d))
    local_db = np.zeros(K)
    for k in range(K):
        Xk, yk = X_shards[k], y_shards[k]
        nk = Xk.shape[0]
        if nk == 0:
            continue
        r = Xk @ w + b - yk
        local_dw[k] = (2.0 / nk) * (Xk.T @ r)
        local_db[k] = (2.0 / nk) * np.sum(r)
    dw = local_dw.mean(axis=0)
    db = float(local_db.mean())
    return w - lr * dw, float(b - lr * db), local_dw, local_db
