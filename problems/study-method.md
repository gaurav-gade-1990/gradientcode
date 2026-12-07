Learning sticks when you pull an idea back out of memory, not when you read it again. Re-reading and highlighting feel productive but do little. Every step below makes you recall, explain or apply something.

## The seven steps

1. **Skim and ask (2 min).** Read the title, headings and anchor. Write one question you expect the material to answer.
2. **Read in chunks.** One section at a time, no notes. After each, ask: what problem does this solve, what breaks without it, where have I seen it?
3. **Close it and write from memory (5 min).** A messy brain dump. Reopen and mark in red what you missed. The red items are the only things to study again.
4. **Make the concept card (7 lines max).** Built from your dump plus the red corrections, in your own words. Add a sketch if it has a flow.
5. **Say it out loud (2 min, recorded).** Explain it to a smart colleague. Every "um" or "basically" is a gap; reread that line only.
6. **Use it.** Solve a GradientCode problem or a design with it. Write three clarifying questions first. Log any mistake in your error log.
7. **Review on day 1, 3, 7 and 21.** Read only the CONCEPT line, recall the rest, check. Perfect moves the card on; any miss sends it back to day 1.

About 25–30 minutes per concept the first time, then about 6 minutes across all four reviews: it fits your daily Recall and Depth blocks.

## The blank template

Copy it for every concept.

```
1 SKIM (2 min)     My question before reading: _______________________

2 READ CHUNKS      After each chunk: What problem? What breaks without it? Where seen?

3 RECALL (5 min)   [closed book brain dump]
                   ________________________________________
                   RED (missed/wrong):
                   ________________________________________

4 CARD             CONCEPT:
                   WHY:
                   HOW (≤3 lines):
                   GOTCHA:
                   EXAMPLE:
                   CONNECTS TO:
                   INTERVIEW LINE:
                   + sketch if it has a flow

5 SAY IT (2 min)   Recorded? ☐   Stumbled on: _______________

6 APPLY            Problem/design: _______   My 3 clarifying questions:
                   1. ___  2. ___  3. ___
                   Error log line (if wrong): _______________________

7 REVIEW           ☐ Day 1   ☐ Day 3   ☐ Day 7   ☐ Day 21
```

The error log, one line per mistake:

```
date | problem | what I got wrong | the rule I'll use next time | redo on (date)
```

## Worked example: gradient accumulation

A real concept from Styx (Distributed Training 101), taken through every step.

### The original content

> **Problem:** The fine-tuning recipe for the retailer's 7B support model says batch 256 at 2,048 tokens each. Only 8 sequences fit on one GPU, and there are 8 GPUs, so each step sees 64. One engineer steps the optimizer after every 64, another adds up 4 micro-batches but forgets to divide the loss by 4, and the two runs disagree with each other and with the recipe.
>
> **Solution:** Use gradient accumulation: run N micro-batches, scale each loss by 1 / N (or by its share of the total tokens), let the gradients add up, take one optimizer step, then zero the gradients. The effective batch is micro-batch times accumulation steps times GPUs, here 8 × 4 × 8 = 256.
>
> **Why it works:** gradients add up across backward passes until they are zeroed, so 4 scaled micro-batches give the same gradient as one batch 4 times larger · activation memory depends only on the micro-batch · it is the same arithmetic as the big batch, so the learning rate, warm-up and schedule carry over · it buys no speed.
>
> **Steps:** accumulation steps = 256 / (8 × 8) = 4 · divide each loss by 4, or better, by the total tokens in all 4 micro-batches · step and zero only every 4th micro-batch, and count the LR schedule in optimizer steps · with DDP, run the first 3 micro-batches inside `no_sync` · check it matches a real 256 batch to about 1e-6.
>
> **Tradeoffs:** no speed-up · a missing 1/N acts like a 4× learning rate with SGD; with Adam it mostly cancels, but clipping fires on almost every step · BatchNorm only sees the micro-batch.
>
> **Trap:** Don't step or zero the gradients on every micro-batch, because you silently train at batch 64 with a learning rate tuned for 256.
>
> **Q&A:** *Is it exactly the same as the bigger batch?* Almost. BatchNorm breaks it, and dividing each micro-batch's mean by N weights tokens unevenly. That bug sat in a widely used training library until 2024.
>
> **Anchor:** Need the recipe's batch when it does not fit? Use gradient accumulation with the loss scaled by its share of the batch, because the optimizer should not be able to tell the difference.

### ① Skim and ask

Read only the Problem, the Anchor and the headings, then write:

> *"If the batch doesn't fit, why can't I just use a smaller batch? What exactly goes wrong?"*

### ② Read in chunks

Read Solution and Why it works only, then stop and answer in your head:

| Question | Answer |
|---|---|
| What problem does this solve? | The recipe needs batch 256; the hardware holds 64. |
| What breaks without it? | You train at 64 with an LR tuned for 256: not the recipe. |
| Where have I seen this? | A fine-tuning job that ran out of GPU memory and someone shrank the batch. |

Then Steps and Trap, then Tradeoffs and Q&A, the same way.

### ③ Close it and write from memory

A realistic first attempt:

```
grad accumulation
- batch too big for GPU → split into micro-batches
- run N of them, grads add up, step once, then zero
- divide loss by N
- effective batch = micro × N × GPUs = 8×4×8 = 256
- no speedup, only memory
- trap: stepping every micro-batch = wrong batch size
- something about Adam?? and clipping
- DDP thing... no_sync?
```

Reopen and mark in red what you missed:

```
✗ Missing 1/N with Adam → Adam mostly cancels the scale, BUT clipping fires ~every
  step and the logged grad norm is 4× too high
✗ Better scaling: divide by TOTAL TOKENS across all micro-batches, not by N
  (otherwise short tickets count more). A real 2024 library bug.
✗ Count the LR schedule in optimizer steps, not micro-batches
✗ no_sync on the first N-1 micro-batches → one all-reduce per step (75% less traffic)
✗ BatchNorm breaks exactness; LayerNorm (transformers) is fine
```

### ④ The concept card

```
CONCEPT:   Gradient accumulation
WHY:       Recipe needs batch 256, GPUs hold 64 → fake the big batch
HOW:       N micro-batches → scale loss → grads sum → step once → zero
           N = target / (micro × GPUs) = 256 / (8×8) = 4
GOTCHA:    Scale by share of TOTAL TOKENS, not 1/N (2024 bug: short seqs overweighted)
           Missing scale → clipping fires every step, logged norm 4× too high
EXAMPLE:   8 seqs × 4 accum × 8 GPUs = 256
CONNECTS:  Data parallelism: same weighted-average maths across GPUs instead of time
INTERVIEW: "It's the big-batch step done in pieces: the optimizer shouldn't be
            able to tell the difference, and I prove that by comparing gradients."
```

```
micro 1 ──┐
micro 2 ──┼──► grads SUM (each scaled by its token share) ──► ONE step ──► zero
micro 3 ──┤        (no_sync: no all-reduce yet)            (all-reduce here)
micro 4 ──┘
```

### ⑤ Say it out loud

> "Say the recipe needs batch 256 but only 64 fit across my GPUs. I run 4 micro-batches, scale each loss by its share of the tokens, let the gradients add up, then take one optimizer step and zero. It's the same step as the big batch, so the learning rate and schedule carry over. It's not faster, it just fits. The classic bug is scaling by one over N with variable-length text: short sequences get overweighted. I verify by comparing against a real big-batch step on a small model."

Play it back. Stumbled on why Adam hides the missing scale? Reread that one line.

### ⑥ Use it

Open [0093 gradient-accumulation-steps](/problems/gradient-accumulation-steps). Before coding, write the clarifying questions:

```
1. Can the last micro-batch be short? Can the last window be short?   → yes, both
2. Does the last partial window still take a step?                      → yes, no dropped rows
3. Should each step equal the large-batch step on that window's rows?   → yes
```

The card's gotcha already warns you that 1/N is wrong with uneven micro-batches: exactly what the hidden test "short last micro-batch" checks. If you still miss it:

```
Dec 15 | 0093 grad-accum | divided by accum_steps; last window was short |
       scale = rows_in_micro / rows_in_window | redo Dec 18, Dec 25
```

### ⑦ Review

| When | What you do |
|---|---|
| Day 1 | Recall the whole card from the CONCEPT line. Missed the token-scaling gotcha? It stays on day 1. |
| Day 3 | Recall the card and re-derive N = 256 / (8×8) without looking. |
| Day 7 | Answer cold: "Is accumulation identical to the big batch?" (Almost: BatchNorm and per-micro-batch means break it; normalise by total tokens.) |
| Day 21 | Mix it with related cards: data parallelism vs accumulation vs activation checkpointing, when to use each. |

## Clarifying questions to ask on every problem and design

1. **Scale:** how much data, how many users, how fast must it respond?
2. **Edge cases:** empty, malformed or huge input? What if the model is wrong?
3. **Success:** which metrics and evals show it works?
4. **Constraints:** cost, privacy, deadline, existing systems?
5. **Failure:** what happens when it breaks at 2 a.m.?

## Five rules

1. Close the material and write from memory before taking any note.
2. Every card has a gotcha line and an interview line.
3. A problem isn't solved until you've solved it cold, days later.
4. Ask three clarifying questions before solving anything.
5. Review on day 1, 3, 7 and 21; a miss goes back to day 1.
