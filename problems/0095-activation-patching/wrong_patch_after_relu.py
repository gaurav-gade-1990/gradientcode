import numpy as np

# Bug: the clean pre-activation is written into the post-ReLU hidden vector, so the patched unit
# skips the nonlinearity. A clean pre-activation of -2 goes in as -2 instead of relu(-2) = 0.


def activation_patching(x_clean, x_corrupt, W1, b1, W2, b2, target):
    z_clean = x_clean @ W1 + b1
    h_corrupt = np.maximum(x_corrupt @ W1 + b1, 0.0)
    base = (h_corrupt @ W2 + b2)[target]
    effects = np.zeros(W1.shape[1])
    for j in range(W1.shape[1]):
        h = h_corrupt.copy()
        h[j] = z_clean[j]
        effects[j] = (h @ W2 + b2)[target] - base
    return effects
