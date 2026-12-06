import numpy as np


# Bug: takes the mean over every shard, including an empty one. np.mean of zero rows
# is nan, and nan * (0 / n) is still nan, so one idle worker poisons the whole step.
def data_parallel_sgd_step(w, b, X_shards, y_shards, lr):
    K = len(X_shards)
    counts = np.array([Xk.shape[0] for Xk in X_shards], dtype=float)
    n = counts.sum()
    dws, dbs = [], []
    for Xk, yk in zip(X_shards, y_shards):
        r = Xk @ w + b - yk
        dws.append(2.0 * np.mean(Xk * r[:, None], axis=0))
        dbs.append(2.0 * np.mean(r))
    local_dw = np.array(dws).reshape(K, w.shape[0])
    local_db = np.array(dbs)
    weights = counts / n
    dw = weights @ local_dw
    db = float(weights @ local_db)
    return w - lr * dw, float(b - lr * db), local_dw, local_db
