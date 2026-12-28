# Analysis plan: does the order of keys in a schema change accuracy?

Written and committed before any reply of this study was collected.

## Where the question comes from

A post hoc check in the second run (`results/v2/pilot_check`) found that on one model
(Qwen3-0.6B), one task (`refund`) and one prompt wording, a schema that forced `refund_total`
before `eligible` scored 14% and the same schema with `eligible` first scored 35%. One model, one
task, found by looking at replies: a lead, not a result. This study tests it on new items.

## Design

Each task's answer has two keys, and one is decided by the other:

| Task | Decision key (the other follows from it) | Dependent key |
| --- | --- | --- |
| `refund` | `eligible` | `refund_total` |
| `credit` | `eligible` | `credit` |
| `warranty` | `covered` | `route` |
| `priority` | `priority` | `escalate` |

In three tasks the repository's schema declares the dependent key first. In `priority` it declares
the decision key first. So "decision first is better" and "the declared order is worse than the
flipped order" predict opposite signs on `priority`.

Every item is asked 12 times: 2 prompt wordings (`comma`: the second run's; `and`: the pilot's
style, one policy sentence per line, keys joined with "and") x 2 orders in which the prompt names
the keys x 3 output modes (no schema; schema with the decision key first; schema with the
dependent key first). The prompt is identical across the three output modes, so the two schema
modes differ only in the key order the grammar forces.

- Items: 100 per task, generator seed 4051. The second run used 2026 and the pilot 11.
- Models (all already cached; revisions pinned in `configs/key_order.json`): SmolLM2-135M-Instruct,
  Qwen3-0.6B, Qwen3-0.6B-4bit, Qwen3.5-0.8B, Qwen3.5-0.8B-4bit, Qwen3.5-9B-4bit. The 4-bit
  checkpoints are quantisations of two of the others, not independent model families.
- SGLang MLX, temperature 0, thinking off, `max_tokens` 128.

## Measure

Strict correct: the reply's JSON object is schema-valid and equal to the gold answer. An item's
effect is its mean strict score with the decision key first minus its mean with the dependent key
first, over the 4 wording x prompt-order cells.

## Confirmatory tests

One family of 10, Holm-adjusted, two-sided, alpha 0.05. Each is a sign-flip permutation test
(100,000 draws, seed 0) on item effects, with a 95% bootstrap interval over items.

- K1 (6 tests, one per model): the mean item effect over the 400 items is above zero.
- K2 (4 tests, one per task): the mean over the 400 items of that task is above zero, where an
  item's effect is first averaged over the 6 models. Items are the unit, so these intervals do not
  cover variation between models.

## Decision rules, fixed now

- **Generalises across models:** K1 is positive and significant in at least 3 of the 5 checkpoints
  other than Qwen3-0.6B (the discovery model).
- **Is about which key is decided first:** K2 is positive and significant in all 4 tasks,
  including `priority`.
- K2 positive on the other three tasks but negative on `priority` would instead point to the
  declared order, or to something about flags and values, and will be reported as such.
- If no model other than the discovery model shows the effect, the finding is reported as not
  replicating.

## Secondary, unadjusted, labelled exploratory

Each schema mode against no schema; the effect by wording and by prompt order; which key the
replies without a schema put first; the effect on lenient scoring.

## Limits known in advance

Templated tickets and two-key answers. The two keys differ in type (a flag and a value, or a
3-way choice and a flag), so order and type are not fully separated. Near-floor or near-ceiling
models cannot show much of an effect in either direction.
