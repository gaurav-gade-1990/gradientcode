**Activation patching** is how interpretability researchers find which internal units cause a behavior. You run a model on a *clean* input (where it behaves the way you're studying) and on a *corrupted* input (where it doesn't). Then, one unit at a time, you rerun the corrupted input with that unit's activation overwritten by its value from the clean run, and watch how much the output moves back toward the clean behavior.

Implement it for one hidden layer of a two-layer MLP.

**The model.** For an input $x$ of shape `(d_in,)`:

$$
z = x W_1 + b_1, \qquad h = \operatorname{ReLU}(z) = \max(z, 0), \qquad \ell = h W_2 + b_2,
$$

with `W1` of shape `(d_in, hidden)`, `b1` of shape `(hidden,)`, `W2` of shape `(hidden, n_out)` and `b2` of shape `(n_out,)`. So $z$ and $h$ have shape `(hidden,)` and the logits $\ell$ have shape `(n_out,)`. The **target logit** is $\ell[\texttt{target}]$.

**The patch site** is the pre-activation $z$, *before* the ReLU. Let $z^{\text{clean}}$ and $z^{\text{corr}}$ be the pre-activations of the two inputs. Patching unit $j$ means running the corrupted input with

$$
\tilde z_k = \begin{cases} z^{\text{clean}}_j & k = j \\ z^{\text{corr}}_k & k \ne j \end{cases}
$$

and then continuing the forward pass from $\tilde z$ as usual: $\tilde h = \operatorname{ReLU}(\tilde z)$, $\tilde \ell = \tilde h W_2 + b_2$. Only unit $j$ changes; every other unit keeps its corrupted value. Each unit is patched on its own, starting from the unpatched corrupted run.

**The effect** of unit $j$ is the patched target logit minus the corrupted target logit:

$$
\text{effect}_j = \tilde \ell^{(j)}[\texttt{target}] - \ell^{\text{corr}}[\texttt{target}].
$$

A positive effect means restoring that unit's clean value pushes the target logit up.

Return a float array of shape `(hidden,)` holding $\text{effect}_j$ for $j = 0, \dots, \text{hidden} - 1$.

**Constraints**

- `1 <= d_in, hidden, n_out <= 64`
- `x_clean` and `x_corrupt` have shape `(d_in,)`
- `0 <= target < n_out`
