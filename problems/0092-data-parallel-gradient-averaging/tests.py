import numpy as np


def _shards(rng, sizes, d, scale=1.0):
    w_true = rng.normal(size=d)
    Xs, ys = [], []
    for nk in sizes:
        X = rng.normal(size=(nk, d)) * scale
        Xs.append(X)
        ys.append(X @ w_true + 0.5 + 0.1 * rng.normal(size=nk))
    return Xs, ys


def cases():
    rng = np.random.default_rng(92)
    out = [
        {"name": "Example 1", "hidden": False,
         "args": {"w": np.array([0.0, 0.0]), "b": 0.0,
                  "X_shards": [np.array([[1.0, 0.0], [0.0, 1.0]]), np.array([[1.0, 1.0], [2.0, 0.0]])],
                  "y_shards": [np.array([1.0, 2.0]), np.array([3.0, 2.0])],
                  "lr": 0.1},
         "explanation": "Two workers with two rows each. With equal shards, the full-batch gradient is the plain average of the two local gradients."},
        {"name": "Example 2", "hidden": False,
         "args": {"w": np.array([0.0]), "b": 0.0,
                  "X_shards": [np.array([[1.0], [2.0], [3.0]]), np.array([[4.0]])],
                  "y_shards": [np.array([2.0, 4.0, 6.0]), np.array([8.0])],
                  "lr": 0.05},
         "explanation": "Worker 0 holds 3 rows and worker 1 holds 1, so their local gradients get weights 3/4 and 1/4. A plain 1/2, 1/2 average over-counts worker 1's single row."},
    ]
    Xs, ys = _shards(rng, [5, 1, 3, 7], 3)
    out.append({"name": "uneven shards K=4", "args": {"w": rng.normal(size=3), "b": 0.2, "X_shards": Xs, "y_shards": ys, "lr": 0.1}})
    Xs, ys = _shards(rng, [4, 0, 2], 2)
    out.append({"name": "empty shard", "args": {"w": rng.normal(size=2), "b": -0.3, "X_shards": Xs, "y_shards": ys, "lr": 0.1}})
    Xs, ys = _shards(rng, [6], 3)
    out.append({"name": "single worker", "args": {"w": np.zeros(3), "b": 0.0, "X_shards": Xs, "y_shards": ys, "lr": 0.05}})
    Xs, ys = _shards(rng, [4, 4, 4], 2)
    out.append({"name": "equal shards K=3", "args": {"w": rng.normal(size=2), "b": 1.0, "X_shards": Xs, "y_shards": ys, "lr": 0.1}})
    Xs, ys = _shards(rng, [1, 1, 1, 1, 1], 4)
    out.append({"name": "one row per worker", "args": {"w": rng.normal(size=4), "b": 0.0, "X_shards": Xs, "y_shards": ys, "lr": 0.02}})
    Xs, ys = _shards(rng, [50, 1], 4)
    out.append({"name": "very skewed shards", "args": {"w": np.zeros(4), "b": 0.0, "X_shards": Xs, "y_shards": ys, "lr": 0.05}})
    Xs, ys = _shards(rng, [9, 0, 0, 13, 2, 11, 1, 6], 6, scale=2.0)
    out.append({"name": "eight workers, two idle", "args": {"w": rng.normal(size=6), "b": 0.7, "X_shards": Xs, "y_shards": ys, "lr": 0.01}})
    return out
