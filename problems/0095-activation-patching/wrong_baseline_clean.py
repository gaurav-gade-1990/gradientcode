import numpy as np

# Bug: measures the patched logit against the clean run's logit instead of the corrupted run's.


def activation_patching(x_clean, x_corrupt, W1, b1, W2, b2, target):
    z_clean = x_clean @ W1 + b1
    z_corrupt = x_corrupt @ W1 + b1
    base = (np.maximum(z_clean, 0.0) @ W2 + b2)[target]
    effects = np.zeros(W1.shape[1])
    for j in range(W1.shape[1]):
        z = z_corrupt.copy()
        z[j] = z_clean[j]
        effects[j] = (np.maximum(z, 0.0) @ W2 + b2)[target] - base
    return effects
