# Does the order of keys in a schema change accuracy?

A schema-constrained decoder writes an object's keys in the order the grammar gives them. In the
second run of this repository, one post hoc check found that on Qwen3-0.6B, one task and one
prompt wording, forcing `refund_total` before `eligible` scored 14% and the reverse order 35%.
This is the follow-up, with [the plan](preregistration_key_order.md) committed before any reply
was collected.

## Design
Each answer has a decision key and a key that follows from it (`eligible` then `refund_total`, for
example). Four tasks, 100 new items each, six checkpoints, two prompt wordings and two orders of
naming the keys in the prompt. The same prompt is sent with no schema, with a schema that forces
the decision key first, and with one that forces the dependent key first. The effect below is
strict accuracy with the decision key first minus with the dependent key first.

## Result
![Effect of key order by model and by task](../results/key_order/figure.svg)

| Model | Decision first - dependent first (points [95% CI]) | p (Holm over 10) |
|---|---|---|
| Qwen3-0.6B (where the lead was found) | +11.2 [+7.8, +14.8] | <0.0001 |
| Qwen3-0.6B-4bit | -2.2 [-4.8, +0.4] | 0.1212 |
| Qwen3.5-0.8B | +9.6 [+4.7, +14.4] | 0.0011 |
| Qwen3.5-0.8B-4bit | +10.8 [+6.6, +15.0] | <0.0001 |
| Qwen3.5-9B-4bit | +7.2 [+4.6, +10.0] | <0.0001 |
| SmolLM2-135M-Instruct | -3.1 [-5.8, -0.4] | 0.0593 |

| Task (averaged over models) | Decision first - dependent first | p (Holm over 10) |
|---|---|---|
| `refund` | +3.4 [+1.0, +5.8] | 0.0177 |
| `credit` | -2.8 [-4.5, -1.0] | 0.0150 |
| `warranty` | +14.6 [+10.5, +18.5] | <0.0001 |
| `priority` | +7.2 [+4.5, +9.9] | <0.0001 |

Against the rules fixed in advance:

- **"Generalises across models": met, narrowly.** It needed 3 of the 5 other checkpoints and got
  exactly 3. All three are Qwen3.5, and two of them are the same 0.8B model at two precisions.
- **"Is about which key is decided first": not met.** It needed all four tasks. `credit` goes the
  other way.

So putting the decision first helps in several of these settings, by about 7 to 11 points, and it
is not a general rule. Check both orders on your own model and task.

## Exploratory
None of this was a confirmatory test; intervals and p values are unadjusted.

- **The original cell holds on new items, and flips under quantisation.** With the pilot's
  wording and prompt order on `refund`, Qwen3-0.6B gains 20 points [12, 28]. The 4-bit copy of the
  same model loses 24 points [11, 37] there.
- **Against no schema** ([tables](../results/key_order/tables.md)): the decision-first schema was
  never lower, from +0.6 to +16.6 points (one interval includes zero). The dependent-first schema
  was lower in four checkpoints, by 3.1 to 7.0 points, and higher in two.
- **Declared order is not the explanation on `priority`.** Its schema declares the decision key
  first, and the flipped order is still the worse one. Most of that gap is the 9B model (98.2%
  against 72.0%).

## Limits
- Templated tickets, two-key answers, greedy decoding, one backend (SGLang MLX), small models.
- The two keys differ in type as well as role, so order and type are not fully separated.
- Intervals cover variation between items, not between models or wordings.
- Some cells are near the floor (`credit` on the small models) or the ceiling (`refund` on the
  9B), where an order effect has little room to show.
- The plan was committed to this repository, not filed with an outside registry.

## Related work
That format restrictions can lower accuracy is published
([Tam et al. 2024](https://arxiv.org/abs/2408.02442)), as are reasoning-first remedies
([CRANE](https://arxiv.org/abs/2502.09061)). Key order in particular is discussed in
[Castillo's replication notes](https://dylancastillo.co/posts/say-what-you-mean-sometimes.html)
and in practitioner posts. No novelty is claimed; this is a planned check on one backend.

## Reproduce
    make tables                                   # rebuilds the tables and figure, no model needed
    SGLANG=/path/to/sglang make key-order         # asks the models again

The run resumes from `results/key_order`; set a new `out` in
[configs/key_order.json](../configs/key_order.json) to measure afresh. All 480 repeat requests
returned identical text and no request returned a server error.
