import numpy as np


# Bug: scales each micro-batch correctly but calls the optimizer step inside the
# micro-batch loop. Later micro-batches then see parameters that already moved, so
# the window is no longer one large-batch step.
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

        for s in window:
            Xm = X[s:s + micro_batch_size]            # (m_j, d); last one may be short
            ym = y[s:s + micro_batch_size]            # (m_j,)
            m = Xm.shape[0]
            r = Xm @ w + b - ym                       # (m_j,), same (w, b) all window
            scale = m / n_window                      # micro-batch's share of the window
            w = w - lr * scale * (2.0 / m) * (Xm.T @ r)
            b = b - lr * scale * (2.0 / m) * np.sum(r)
    return w, float(b)
