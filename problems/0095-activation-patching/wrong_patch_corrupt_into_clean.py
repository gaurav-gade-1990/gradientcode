import numpy as np

# Bug: wrong direction. Runs the clean input and patches each unit's corrupted pre-activation into it
# (noising instead of denoising), then measures the change from the clean logit.


def activation_patching(x_clean, x_corrupt, W1, b1, W2, b2, target):
    z_clean = x_clean @ W1 + b1
    z_corrupt = x_corrupt @ W1 + b1
    base = (np.maximum(z_clean, 0.0) @ W2 + b2)[target]
    effects = np.zeros(W1.shape[1])
    for j in range(W1.shape[1]):
        z = z_clean.copy()
        z[j] = z_corrupt[j]
        effects[j] = (np.maximum(z, 0.0) @ W2 + b2)[target] - base
    return effects
