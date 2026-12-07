import numpy as np


def cases():
    rng = np.random.default_rng(95)

    # A wider MLP with random weights.
    d_in, hidden, n_out = 8, 16, 5
    W1_w = rng.normal(size=(d_in, hidden)) / np.sqrt(d_in)
    b1_w = rng.normal(size=hidden) * 0.1
    W2_w = rng.normal(size=(hidden, n_out)) / np.sqrt(hidden)
    b2_w = rng.normal(size=n_out) * 0.1
    xc_w = rng.normal(size=d_in)
    xr_w = rng.normal(size=d_in)

    # A negative first-layer bias: most clean pre-activations are below zero, so ReLU zeroes them.
    W1_n = rng.normal(size=(4, 6))
    b1_n = np.full(6, -0.5)
    W2_n = rng.normal(size=(6, 3))
    b2_n = np.zeros(3)
    xc_n = rng.normal(size=4)
    xr_n = rng.normal(size=4) + 1.0

    x_same = rng.normal(size=d_in)

    return [
        {"name": "Example 1", "hidden": False,
         "args": {"x_clean": np.array([1.0, 0.0]), "x_corrupt": np.array([0.0, 1.0]),
                  "W1": np.array([[1.0, -1.0, 2.0], [-1.0, 1.0, 0.5]]), "b1": np.array([0.0, 0.0, 0.0]),
                  "W2": np.array([[1.0, 0.0], [2.0, 1.0], [-1.0, 1.0]]), "b2": np.array([0.0, 0.5]),
                  "target": 0},
         "explanation": "Pre-activations: clean [1, -1, 2], corrupted [-1, 1, 0.5]. The corrupted run has h = [0, 1, 0.5] "
                        "and target logit 0 + 2 - 0.5 = 1.5. Patching unit 0 sets its pre-activation to 1, so h = [1, 1, 0.5] "
                        "and the logit becomes 2.5: effect +1. Unit 1's clean value -1 goes through ReLU to 0: effect -2. "
                        "Unit 2 goes from 0.5 to 2: effect (2 - 0.5) * -1 = -1.5."},
        {"name": "Example 2", "hidden": False,
         "args": {"x_clean": np.array([2.0, 1.0, 0.0]), "x_corrupt": np.array([1.0, 1.0, 1.0]),
                  "W1": np.array([[0.5, -1.0], [1.0, 0.5], [-1.0, 1.0]]), "b1": np.array([0.0, 0.5]),
                  "W2": np.array([[1.0, -1.0, 0.0], [0.5, 2.0, 1.0]]), "b2": np.array([0.1, 0.2, 0.3]),
                  "target": 1}},
        {"name": "identical inputs", "args": {"x_clean": x_same, "x_corrupt": x_same.copy(), "W1": W1_w, "b1": b1_w,
                                               "W2": W2_w, "b2": b2_w, "target": 2}},
        {"name": "wide mlp", "args": {"x_clean": xc_w, "x_corrupt": xr_w, "W1": W1_w, "b1": b1_w,
                                       "W2": W2_w, "b2": b2_w, "target": 0}},
        {"name": "wide mlp last class", "args": {"x_clean": xc_w, "x_corrupt": xr_w, "W1": W1_w, "b1": b1_w,
                                                  "W2": W2_w, "b2": b2_w, "target": 4}},
        {"name": "mostly dead clean units", "args": {"x_clean": xc_n, "x_corrupt": xr_n, "W1": W1_n, "b1": b1_n,
                                                      "W2": W2_n, "b2": b2_n, "target": 1}},
        {"name": "both runs negative",
         "args": {"x_clean": np.array([1.0, 1.0]), "x_corrupt": np.array([-1.0, 0.5]),
                  "W1": np.array([[-1.0, 1.0], [-1.0, -2.0]]), "b1": np.array([0.0, 0.0]),
                  "W2": np.array([[3.0], [1.0]]), "b2": np.array([0.0]), "target": 0}},
        {"name": "single hidden unit",
         "args": {"x_clean": np.array([0.5, -0.5, 2.0]), "x_corrupt": np.array([-0.5, 0.5, 0.0]),
                  "W1": np.array([[1.0], [-1.0], [0.25]]), "b1": np.array([-0.2]),
                  "W2": np.array([[2.0, -3.0]]), "b2": np.array([1.0, 1.0]), "target": 1}},
    ]
