## 1. What the problem is really asking

Interpretability research wants causal answers: *which* internal units make the model produce this output? Looking at activations only shows correlation. Activation patching (also called causal tracing or interchange intervention) turns it into an experiment. You have two inputs that differ in the thing you care about, a **clean** one where the model does the behavior and a **corrupted** one where it doesn't. You run the corrupted input, overwrite one unit with the value it had on the clean input, and see how much of the clean behavior comes back.

Stripped of the story, this is a forward pass run $H + 1$ times: once unpatched, then once per hidden unit with a single entry of the pre-activation vector swapped. The answer is a vector of differences, one per unit.

The judge compares your `(hidden,)` float array with the reference at `rtol=1e-6`. Three things have to be exactly right: the direction (clean into corrupted), the site (the pre-activation, before the ReLU), and the baseline (subtract the corrupted run's logit).

## 2. Understand the inputs before writing anything

| name | what it is | how you use it |
|---|---|---|
| `x_clean` | float array `(d_in,)` | the input that shows the behavior; source of patch values |
| `x_corrupt` | float array `(d_in,)` | the input that doesn't; the run you patch into |
| `W1`, `b1` | `(d_in, hidden)`, `(hidden,)` | first layer: $z = xW_1 + b_1$ |
| `W2`, `b2` | `(hidden, n_out)`, `(n_out,)` | second layer: $\ell = hW_2 + b_2$ |
| `target` | int in `[0, n_out)` | which logit to measure |
| return | float array `(hidden,)` | `effect[j]` for each unit |

Details that are easy to miss:

- **The patch site is $z$, before the ReLU.** The ReLU still runs *after* the patch, on the patched vector.
- **One unit at a time.** Each patch starts from a fresh copy of the corrupted pre-activations.
- **The baseline is the corrupted run.** A positive effect means restoring that unit pushes the target logit up, toward the clean value.
- **`W2` is `(hidden, n_out)`**, so the target's readout weights are the column `W2[:, target]`.

## 3. The math

Write $t$ for `target`, $\phi(u) = \max(u, 0)$ for the ReLU, applied elementwise. The forward pass for any input $x$ is

$$
z = xW_1 + b_1 \in \mathbb{R}^H, \qquad h = \phi(z) \in \mathbb{R}^H, \qquad \ell = hW_2 + b_2 \in \mathbb{R}^{n_{\text{out}}}.
$$

Run it on both inputs to get $z^{\text{clean}}$, $z^{\text{corr}}$ and the corrupted target logit $\ell^{\text{corr}}_t$.

**The patched run for unit $j$.** Define $\tilde z^{(j)} = z^{\text{corr}} + (z^{\text{clean}}_j - z^{\text{corr}}_j)\, e_j$, where $e_j$ is the $j$-th unit vector. That is the corrupted vector with entry $j$ replaced. Continue the forward pass:

$$
\tilde h^{(j)} = \phi\big(\tilde z^{(j)}\big), \qquad \tilde\ell^{(j)}_t = \tilde h^{(j)} W_2[:, t] + b_2[t].
$$

**The effect** is $\text{effect}_j = \tilde\ell^{(j)}_t - \ell^{\text{corr}}_t$.

**A closed form.** $\phi$ acts on each entry separately, so $\tilde h^{(j)}$ differs from $h^{\text{corr}}$ only in entry $j$, where it is $\phi(z^{\text{clean}}_j)$. The bias $b_2[t]$ and every other term cancel:

$$
\text{effect}_j = \big(\phi(z^{\text{clean}}_j) - \phi(z^{\text{corr}}_j)\big)\, W_2[j, t].
$$

Two consequences:

1. **The effects add up exactly.** Summing over $j$ gives $\sum_j \text{effect}_j = (h^{\text{clean}} - h^{\text{corr}}) W_2[:, t] = \ell^{\text{clean}}_t - \ell^{\text{corr}}_t$. In a two-layer net, single-unit patches fully decompose the clean-corrupted gap. In deeper nets they don't, because later nonlinearities mix units; that's why patching is done by running the model rather than with a formula.
2. **Pre and post patching agree here.** Because $\phi$ is elementwise, patching $z_j$ and then applying $\phi$ gives the same $h$ as patching $h_j$ with $\phi(z^{\text{clean}}_j)$. What does *not* agree is the mix-up: writing $z^{\text{clean}}_j$ (a pre-activation) into the post-activation vector. That skips $\phi$ on unit $j$, and differs whenever $z^{\text{clean}}_j < 0$.

No exponentials or divisions appear, so there are no stability concerns.

## 4. Trace an example by hand

**Example 1:** `x_clean = [1, 0]`, `x_corrupt = [0, 1]`, `target = 0`.

```python
W1 = [[1, -1, 2], [-1, 1, 0.5]];  b1 = [0, 0, 0]          # (2, 3), (3,)
W2 = [[1, 0], [2, 1], [-1, 1]];   b2 = [0, 0.5]           # (3, 2), (2,)

z_clean   = [1, 0] @ W1 + b1     # [ 1, -1, 2  ]          (3,)
z_corrupt = [0, 1] @ W1 + b1     # [-1,  1, 0.5]          (3,)
h_corrupt = relu(z_corrupt)      # [ 0,  1, 0.5]          (3,)
base = h_corrupt @ W2[:, 0] + 0  # 0*1 + 1*2 + 0.5*-1 = 1.5
```

Now patch each unit into a fresh copy of `z_corrupt`:

| unit | patched `z` | `relu(z)` | target logit | effect |
|---|---|---|---|---|
| 0 | `[1, 1, 0.5]` | `[1, 1, 0.5]` | `1 + 2 - 0.5 = 2.5` | `+1` |
| 1 | `[-1, -1, 0.5]` | `[0, 0, 0.5]` | `-0.5` | `-2` |
| 2 | `[-1, 1, 2]` | `[0, 1, 2]` | `2 - 2 = 0` | `-1.5` |

The reference returns `[1, -2, -1.5]`. The sum is `-2.5`, which is exactly the clean logit (`-1`) minus the corrupted one (`1.5`), as section 3 predicts.

Unit 1 is the one that teaches the site. Its clean pre-activation is `-1`. Patched correctly, the ReLU turns it into `0`, for an effect of `(0 - 1) * 2 = -2`. If you write `-1` straight into `h`, the effect becomes `(-1 - 1) * 2 = -4`, which is what `wrong_patch_after_relu.py` returns.

**"both runs negative":** `z_clean = [-2, -1]`, `z_corrupt = [0.5, -2]`, readout column `[3, 1]`, corrupted logit `1.5`. Unit 0 turns off on the clean input, so restoring it removes `0.5 * 3`: effect `-1.5`. Unit 1 is negative on both inputs, so the ReLU outputs 0 either way and the effect is exactly `0`. The reference is `[-1.5, 0]`. Any version that forgets the ReLU after patching gets a nonzero value for unit 1.

## 5. Key idea: copy, patch, rerun

The structure of every patching experiment, in any framework, is the same three moves: take the cached activations of the run you are patching *into*, copy them, overwrite one site with the value from the run you are patching *from*, and run the rest of the network. The copy matters. NumPy assignment `z = z_corrupt` makes a second name for the same array, so `z[j] = ...` would edit `z_corrupt` itself, and unit `j + 1`'s run would still have unit `j`'s patch in it. In PyTorch the same bug appears as a forward hook that modifies the cached tensor in place.

## 6. Plan before you code

```
z_clean   = x_clean   @ W1 + b1                 # (H,)
z_corrupt = x_corrupt @ W1 + b1                 # (H,)
base = (relu(z_corrupt) @ W2 + b2)[target]      # scalar
for j in 0..H-1:
    z = copy(z_corrupt); z[j] = z_clean[j]      # patch the pre-activation
    effects[j] = (relu(z) @ W2 + b2)[target] - base
return effects                                  # (H,)
```

| variant | Example 1 | Example 2 |
|---|---|---|
| reference | `[1, -2, -1.5]` | `[-1.5, -2]` |
| corrupted into clean | `[-1, 2, 1.5]` | `[1.5, 2]` |
| clean `z` written into `h` | `[1, -4, -1.5]` | `[-1.5, -4]` |
| patches accumulate (no copy) | `[1, -1, -2.5]` | `[-1.5, -3.5]` |
| baseline is the clean logit | `[3.5, 0.5, 1]` | `[2, 1.5]` |

## 7. Build it one piece at a time

**Step 1: the two pre-activations.**

```python
z_clean = x_clean @ W1 + b1        # (d_in,) @ (d_in, H) -> (H,); b1 adds elementwise
z_corrupt = x_corrupt @ W1 + b1    # (H,)
```

Only the first layer depends on the input, so compute it once per input, not once per unit.

**Step 2: the baseline.**

```python
base = (np.maximum(z_corrupt, 0.0) @ W2 + b2)[target]   # (H,) @ (H, n_out) -> (n_out,) -> scalar
```

This is the corrupted run's target logit, the zero point every effect is measured from.

**Step 3: one patched run per unit.**

```python
effects = np.zeros(W1.shape[1])            # (H,)
for j in range(W1.shape[1]):
    z = z_corrupt.copy()                   # fresh corrupted pre-activations, (H,)
    z[j] = z_clean[j]                      # the patch, before the nonlinearity
    effects[j] = (np.maximum(z, 0.0) @ W2 + b2)[target] - base
```

The ReLU runs on the patched `z`, so a negative clean value is clipped to 0 the same way it would have been on the clean run.

**Step 4 (optional): vectorize.** Stack all $H$ patched vectors into an $(H, H)$ matrix, `Z = np.tile(z_corrupt, (H, 1)); Z[np.arange(H), np.arange(H)] = z_clean`, then `effects = (np.maximum(Z, 0) @ W2 + b2)[:, target] - base`. That's one matrix product instead of a loop, which is how batched patching is done on GPUs.

## 8. Full solution

```python
# NumPy for the matrix products and the elementwise ReLU
import numpy as np


# effect on the target logit of patching each hidden unit's clean pre-activation into the corrupted run
def activation_patching(x_clean: np.ndarray, x_corrupt: np.ndarray, W1: np.ndarray, b1: np.ndarray,
                        W2: np.ndarray, b2: np.ndarray, target: int) -> np.ndarray:
    # clean pre-activations, (hidden,): the values we will patch in
    z_clean = x_clean @ W1 + b1
    # corrupted pre-activations, (hidden,): the run we patch into
    z_corrupt = x_corrupt @ W1 + b1
    # the unpatched corrupted target logit: every effect is measured from here
    base = (np.maximum(z_corrupt, 0.0) @ W2 + b2)[target]
    # number of hidden units, one effect each
    hidden = W1.shape[1]
    # output buffer, (hidden,)
    effects = np.zeros(hidden)
    # patch each unit on its own
    for j in range(hidden):
        # a fresh copy, so earlier patches don't leak into this run
        z = z_corrupt.copy()
        # overwrite unit j with its clean value, before the nonlinearity
        z[j] = z_clean[j]
        # finish the forward pass: ReLU, then the second layer, then the target logit
        patched = (np.maximum(z, 0.0) @ W2 + b2)[target]
        # patched minus corrupted: how far this unit moves the logit
        effects[j] = patched - base
    # one effect per hidden unit
    return effects
```

## 9. How the test cases map to the code

| test case | expected (from the reference) | what it checks |
|---|---|---|
| Example 1 | `[1, -2, -1.5]` | direction, baseline, and a negative clean value clipped by the ReLU |
| Example 2 | `[-1.5, -2]` | a non-zero `b1` and `b2`, `target = 1` |
| identical inputs | all 16 effects `0` | clean equals corrupted, so nothing moves; skipping the ReLU breaks even this |
| wide mlp, wide mlp last class | 16 effects summing to `1.1064` and `0.3204` | general case; the readout column changes with `target` |
| mostly dead clean units | `[0, 0, 1.0275, 0, -0.0296, 0]` | 4 of 6 clean pre-activations are negative |
| both runs negative | `[-1.5, 0]` | a unit off on both inputs has effect exactly 0 |
| single hidden unit | `[-3.9]` | `hidden = 1`: the one effect equals the whole clean-corrupted gap |

## 10. Complexity

- **Time:** $O(d_{\text{in}} H)$ for the two first-layer passes, plus $H$ second-layer passes at $O(H\, n_{\text{out}})$ each: $O(d_{\text{in}} H + H^2 n_{\text{out}})$. The closed form in section 3 cuts the second part to $O(H)$.
- **Memory:** $O(H)$, or $O(H^2)$ for the vectorized version.

On a real transformer, each patch is a full forward pass from the patched layer onward, and you patch every layer, position and head, so the count of forward passes is the cost that matters. Two standard ways to cut it: batch many patched runs into one forward pass (step 4), and *attribution patching*, which replaces each patch with a first-order Taylor estimate $(a^{\text{clean}} - a^{\text{corr}}) \cdot \partial \ell_t / \partial a$ computed from one backward pass. In this two-layer model, that estimate is exact for units whose ReLU doesn't switch on or off between the two runs.

## 11. If you got Wrong Answer

- **Every effect has the wrong sign: `[-1, 2, 1.5]` on Example 1.** You ran the clean input and patched corrupted values in, measuring from the clean logit (`wrong_patch_corrupt_into_clean.py`). That's noising, a valid experiment but not this one. In this model it is exactly the negative of the answer.
- **Only units with a negative clean pre-activation are off: `-4` instead of `-2` for unit 1 of Example 1, and nonzero values on "identical inputs".** You wrote the clean pre-activation into the post-ReLU vector (`wrong_patch_after_relu.py`). Patch `z`, then apply the ReLU.
- **The first effect is right and later ones drift: `[1, -1, -2.5]` on Example 1.** You patched in place without copying (`wrong_patches_accumulate.py`), so unit `j`'s run includes units `0..j-1`'s patches.
- **Every effect is shifted by the same amount: `[3.5, 0.5, 1]` on Example 1.** You subtracted the clean logit instead of the corrupted one (`wrong_baseline_clean.py`). The shift is the full gap, `2.5`.
- **Shape error on `W2`.** The readout column for the target is `W2[:, target]` (shape `(hidden,)`), not `W2[target]`.

## 12. Follow-ups an interviewer might ask

- *What's the difference between denoising and noising?* Denoising (this problem) patches clean into corrupted and asks which units are *sufficient* to restore the behavior. Noising patches corrupted into clean and asks which are *necessary*. In deep networks with redundancy they can disagree sharply; here they're exact negatives because the effects are additive.
- *How do you pick the corrupted input?* Change only the feature you are studying (swap one name, one number) so the clean-corrupted gap isolates it. Gaussian noise on embeddings (the original ROME causal tracing) is an alternative but can push activations off-distribution.
- *Why patch the pre-activation and not the post-activation?* For an elementwise nonlinearity on a single unit they're equivalent (section 3). The choice matters for non-elementwise steps such as LayerNorm or softmax attention, and for patching subspaces rather than single units.
- *How would you normalize effects across prompts?* Divide by the total gap $\ell^{\text{clean}}_t - \ell^{\text{corr}}_t$ to get the fraction of the behavior each unit restores, or use the logit difference between the correct and the distractor token as the metric.
- *How does this relate to probing?* A probe (problem 94, linear-probe) shows information is *decodable* from a layer. Patching shows the model *uses* it. Strong interpretability claims usually need both.
