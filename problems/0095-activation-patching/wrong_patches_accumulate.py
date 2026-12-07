import numpy as np

# Bug: the corrupted pre-activations are patched in place without a copy, so each unit's patch stays
# in for every later unit. effects[j] then measures units 0..j patched together.


def activation_patching(x_clean, x_corrupt, W1, b1, W2, b2, target):
    z_clean = x_clean @ W1 + b1
    z = x_corrupt @ W1 + b1
    base = (np.maximum(z, 0.0) @ W2 + b2)[target]
    effects = np.zeros(W1.shape[1])
    for j in range(W1.shape[1]):
        z[j] = z_clean[j]
        effects[j] = (np.maximum(z, 0.0) @ W2 + b2)[target] - base
    return effects
