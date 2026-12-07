import numpy as np


def _data(rng, n, d):
    w_true = rng.normal(size=d)
    X = rng.normal(size=(n, d))
    y = X @ w_true - 0.4 + 0.1 * rng.normal(size=n)
    return X, y


def cases():
    rng = np.random.default_rng(93)
    out = [
        {"name": "Example 1", "hidden": False,
         "args": {"X": np.array([[1.0], [2.0], [3.0], [4.0]]), "y": np.array([2.0, 4.0, 6.0, 8.0]),
                  "w": np.array([0.0]), "b": 0.0, "lr": 0.05, "micro_batch_size": 1, "accum_steps": 4},
         "explanation": "Four micro-batches of one row form a single window, so the one step equals a full-batch gradient step on all four rows."},
        {"name": "Example 2", "hidden": False,
         "args": {"X": np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [2.0, 1.0], [1.0, -1.0], [0.0, 2.0]]),
                  "y": np.array([1.0, 2.0, 3.0, 4.0, 0.0, 4.0]),
                  "w": np.array([0.0, 0.0]), "b": 0.0, "lr": 0.1, "micro_batch_size": 2, "accum_steps": 2},
         "explanation": "Three micro-batches of 2 rows. Window 1 holds the first two (4 rows) and steps once; window 2 holds only the third (2 rows) and still steps."},
        {"name": "Example 3", "hidden": False,
         "args": {"X": np.array([[1.0], [2.0], [3.0], [4.0], [5.0]]), "y": np.array([1.0, 1.0, 1.0, 1.0, 1.0]),
                  "w": np.array([0.0]), "b": 0.0, "lr": 0.02, "micro_batch_size": 2, "accum_steps": 3},
         "explanation": "Micro-batches of 2, 2 and 1 rows in one window of 5 rows. The short micro-batch gets weight 1/5, not 1/3."},
    ]
    X, y = _data(rng, 8, 3)
    out.append({"name": "even split, one window", "args": {"X": X, "y": y, "w": np.zeros(3), "b": 0.0, "lr": 0.1,
                                                           "micro_batch_size": 2, "accum_steps": 4}})
    X, y = _data(rng, 12, 2)
    out.append({"name": "short last window", "args": {"X": X, "y": y, "w": rng.normal(size=2), "b": 0.3, "lr": 0.1,
                                                      "micro_batch_size": 2, "accum_steps": 4}})
    X, y = _data(rng, 10, 3)
    out.append({"name": "short last micro-batch", "args": {"X": X, "y": y, "w": np.zeros(3), "b": 0.0, "lr": 0.1,
                                                           "micro_batch_size": 4, "accum_steps": 3}})
    X, y = _data(rng, 24, 3)
    out.append({"name": "four full windows", "args": {"X": X, "y": y, "w": rng.normal(size=3), "b": 0.0, "lr": 0.1,
                                                      "micro_batch_size": 3, "accum_steps": 2}})
    X, y = _data(rng, 9, 2)
    out.append({"name": "accum_steps 1", "args": {"X": X, "y": y, "w": np.zeros(2), "b": 0.5, "lr": 0.1,
                                                  "micro_batch_size": 3, "accum_steps": 1}})
    X, y = _data(rng, 5, 2)
    out.append({"name": "window larger than data", "args": {"X": X, "y": y, "w": np.zeros(2), "b": 0.0, "lr": 0.2,
                                                            "micro_batch_size": 2, "accum_steps": 10}})
    X, y = _data(rng, 7, 4)
    out.append({"name": "micro-batch of one row", "args": {"X": X, "y": y, "w": rng.normal(size=4), "b": -0.2, "lr": 0.05,
                                                           "micro_batch_size": 1, "accum_steps": 3}})
    X, y = _data(rng, 35, 5)
    out.append({"name": "both short, many windows", "args": {"X": X, "y": y, "w": np.zeros(5), "b": 0.0, "lr": 0.05,
                                                             "micro_batch_size": 4, "accum_steps": 3}})
    X, y = _data(rng, 6, 2)
    out.append({"name": "one micro-batch is everything", "args": {"X": X, "y": y, "w": np.zeros(2), "b": 0.0, "lr": 0.1,
                                                                  "micro_batch_size": 6, "accum_steps": 3}})
    return out
