import numpy as np


def activation_patching(x_clean: np.ndarray, x_corrupt: np.ndarray, W1: np.ndarray, b1: np.ndarray,
                        W2: np.ndarray, b2: np.ndarray, target: int) -> np.ndarray:
    z_clean = x_clean @ W1 + b1
    z_corrupt = x_corrupt @ W1 + b1
    base = (np.maximum(z_corrupt, 0.0) @ W2 + b2)[target]
    hidden = W1.shape[1]
    effects = np.zeros(hidden)
    for j in range(hidden):
        z = z_corrupt.copy()
        z[j] = z_clean[j]
        patched = (np.maximum(z, 0.0) @ W2 + b2)[target]
        effects[j] = patched - base
    return effects
