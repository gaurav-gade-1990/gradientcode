import numpy as np


# Bug: averages the micro-batch mean gradients with equal weight 1 / (micro-batches
# in the window). A short last micro-batch gets the same weight as a full one.
def train_with_grad_accumulation(X, y, w, b, lr, micro_batch_size, accum_steps):
    n = X.shape[0]
    w = np.array(w, dtype=float)
    b = float(b)
    starts = list(range(0, n, micro_batch_size))      # first row of each micro-batch

    for g in range(0, len(starts), accum_steps):
        window = starts[g:g + accum_steps]            # micro-batches in this window
        lo = window[0]
        hi = min(window[-1] + micro_batch_size, n)
        n_window = hi - lo                            # rows in the window

        acc_w = np.zeros_like(w)                      # (d,) fresh accumulator
        acc_b = 0.0
        for s in window:
            Xm = X[s:s + micro_batch_size]            # (m_j, d); last one may be short
            ym = y[s:s + micro_batch_size]            # (m_j,)
            m = Xm.shape[0]
            r = Xm @ w + b - ym                       # (m_j,), same (w, b) all window
            scale = 1.0 / len(window)
            acc_w += scale * (2.0 / m) * (Xm.T @ r)   # (d,)
            acc_b += scale * (2.0 / m) * np.sum(r)

        w = w - lr * acc_w                            # one step per window
        b = b - lr * acc_b
    return w, float(b)
