## Approach

Activation patching is a controlled experiment on a network. Run the corrupted input, swap in one unit's clean value, and measure how far the target logit moves. Repeat for every unit, each time starting from the untouched corrupted run.

The patch site is the pre-activation $z = xW_1 + b_1$. For unit $j$, build $\tilde z$ = a copy of $z^{\text{corr}}$ with entry $j$ replaced by $z^{\text{clean}}_j$, then finish the forward pass through the ReLU and the second layer:

$$
\text{effect}_j = \big(\operatorname{ReLU}(\tilde z^{(j)}) W_2 + b_2\big)[t] - \big(\operatorname{ReLU}(z^{\text{corr}}) W_2 + b_2\big)[t].
$$

Every other unit is unchanged, so in this two-layer model the effect simplifies to

$$
\text{effect}_j = \big(\operatorname{ReLU}(z^{\text{clean}}_j) - \operatorname{ReLU}(z^{\text{corr}}_j)\big)\, W_2[j, t].
$$

The loop below runs the patched forward passes explicitly, which is how patching works on a real model, where no closed form exists.

```python
def activation_patching(x_clean, x_corrupt, W1, b1, W2, b2, target):
    z_clean = x_clean @ W1 + b1                       # (hidden,)
    z_corrupt = x_corrupt @ W1 + b1                   # (hidden,)
    base = (np.maximum(z_corrupt, 0.0) @ W2 + b2)[target]
    effects = np.zeros(W1.shape[1])
    for j in range(W1.shape[1]):
        z = z_corrupt.copy()
        z[j] = z_clean[j]
        effects[j] = (np.maximum(z, 0.0) @ W2 + b2)[target] - base
    return effects
```

## Common mistakes

- **Wrong direction.** Patching corrupted values into the clean run (noising) and measuring from the clean logit answers a different question. In this model it returns exactly the negative of the right answer.
- **Patching the pre-activation into the post-activation slot.** Writing $z^{\text{clean}}_j$ into $h = \operatorname{ReLU}(z^{\text{corr}})$ skips the ReLU for that unit. A clean value of $-1$ goes in as $-1$ instead of $0$. Patch $z$ and *then* apply the ReLU.
- **No copy.** `z = z_corrupt` followed by `z[j] = ...` mutates the shared array, so unit $j$'s result includes every earlier patch.
- **Wrong baseline.** The effect is patched minus *corrupted*. Subtracting the clean logit measures how far you still are from clean, not how much this unit moved you.

## Complexity

- **Time:** $O(d_{\text{in}} H + H^2 n_{\text{out}})$ for the explicit loop ($H$ forward passes through the second layer), or $O(d_{\text{in}} H + H)$ with the closed form.
- **Space:** $O(H)$.
