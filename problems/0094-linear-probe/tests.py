import numpy as np


def cases():
    rng = np.random.default_rng(94)

    # A concept written along one direction of a 6-d activation space, with a constant offset so the bias matters.
    n, d = 120, 6
    direction = rng.normal(size=d)
    labels_a = (rng.random(n) < 0.5).astype(int)
    acts_a = rng.normal(size=(n, d)) + np.outer(2.0 * labels_a - 1.0, direction) * 0.6 + 1.5
    perm_a = rng.permutation(n)

    # Offset activations: every row shifted far from the origin, labels split by a threshold on one coordinate.
    acts_b = rng.normal(size=(60, 3)) * 0.5 + np.array([4.0, 4.0, 4.0])
    labels_b = (acts_b[:, 0] > 4.2).astype(int)
    perm_b = rng.permutation(60)

    # High dimension, few samples: a probe can fit even random labels, which is what the control exposes.
    acts_c = rng.normal(size=(24, 20))
    labels_c = (rng.random(24) < 0.5).astype(int)
    perm_c = rng.permutation(24)

    # Imbalanced labels: 3 positives out of 30.
    acts_d = rng.normal(size=(30, 4))
    labels_d = np.zeros(30, dtype=int)
    labels_d[[2, 11, 25]] = 1
    acts_d[labels_d == 1] += 2.5
    perm_d = rng.permutation(30)

    return [
        {"name": "Example 1", "hidden": False,
         "args": {"acts": np.array([[2.0, 1.0], [3.0, 0.5], [2.5, 2.0], [0.5, 1.0], [1.0, 0.0], [0.0, 1.5]]),
                  "labels": np.array([1, 1, 1, 0, 0, 0]),
                  "perm": np.array([3, 0, 4, 1, 5, 2]), "lr": 0.5, "n_iters": 200},
         "explanation": "The real labels are split by the first coordinate, so the probe gets all 6 right. "
                        "The control trains a fresh probe on labels[perm] = [0, 1, 0, 1, 0, 1] and scores it against those same shuffled labels."},
        {"name": "Example 2", "hidden": False,
         "args": {"acts": np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]]),
                  "labels": np.array([1, 1, 0, 0]),
                  "perm": np.array([1, 2, 3, 0]), "lr": 1.0, "n_iters": 1},
         "explanation": "One step from zero. Every p is 0.5, so p - y = [-0.5, -0.5, 0.5, 0.5], dw = X^T (p - y) / 4 = [-0.25, -0.25], and after the step w = [0.25, 0.25] and b = 0."},
        {"name": "zero iterations", "args": {"acts": rng.normal(size=(5, 3)), "labels": np.array([1, 0, 0, 1, 0]),
                                              "perm": np.array([4, 3, 2, 1, 0]), "lr": 0.1, "n_iters": 0}},
        {"name": "concept direction", "args": {"acts": acts_a, "labels": labels_a, "perm": perm_a, "lr": 0.1, "n_iters": 300}},
        {"name": "offset activations", "args": {"acts": acts_b, "labels": labels_b, "perm": perm_b, "lr": 0.05, "n_iters": 400}},
        {"name": "wide activations memorize", "args": {"acts": acts_c, "labels": labels_c, "perm": perm_c, "lr": 0.5, "n_iters": 300}},
        {"name": "imbalanced labels", "args": {"acts": acts_d, "labels": labels_d, "perm": perm_d, "lr": 0.3, "n_iters": 150}},
        {"name": "identity permutation", "args": {"acts": acts_d[:12], "labels": labels_d[:12], "perm": np.arange(12),
                                                   "lr": 0.3, "n_iters": 50}},
    ]
