# Analysis plan for the second run

Written and committed before the run it describes. Changes made after data collection starts
are listed under "Deviations" in [REPORT.md](REPORT.md).

## What is already known
The first run (commit `a88f626`, `results/triage.json`) used one model (Qwen3-0.6B), one task
and 120 items. A JSON schema raised decision validity from 34% to 100% and lowered correct
decisions from 27% to 13%. That run is treated as a pilot: it motivated this plan and its items
(seed 11) are not reused.

Lower accuracy under format restrictions has been reported before
([Tam et al. 2024](https://arxiv.org/abs/2408.02442)), and so have the two remedies tested here:
a reasoning field ahead of the answer, and reasoning first then formatting. This study makes no
claim of novelty. It checks whether they explain and repair the drop seen in this pipeline, on
SGLang's MLX backend with small local models.

## Question
Does the schema lower accuracy because it leaves the model no room to reason before it commits
to an answer?

## Design
Paired: every arm sees the same items. Four tasks with computed gold answers, 100 items each,
seed 2026: `refund` (threshold and multiplication), `credit` (subtraction, multiplication and a
cap), `warranty` (two conditions, then a route) and `priority` (rule-based classification, no
arithmetic).

The decision step receives the true facts, so extraction errors cannot leak into it.

| Arm | Reply instruction | Schema |
|---|---|---|
| `free` | JSON only, answer keys | none |
| `schema` | same prompt | answer keys |
| `schema_flipped` | same prompt | answer keys in reverse order |
| `free_field` | JSON only, `reasoning` then answer keys | none |
| `schema_field` | same prompt | `reasoning` (string), then answer keys |
| `free_cot` | think step by step, end with JSON | none |
| `reason_then_format` | second call that turns the `free_cot` reply into JSON | answer keys |

The two-step pipeline of the first run (extract, then decide from the extracted facts) is also
repeated in free and schema form.

Models (all already in the local cache): SmolLM2-135M-Instruct, Qwen3-0.6B, Qwen3.5-0.8B,
Qwen3.5-9B (4-bit). Temperature 0, `max_tokens` 768 in every arm, thinking disabled, requests
sent one at a time, radix cache disabled.

## Outcome
Primary: **strict correct**. The last top-level JSON object in the reply matches the answer
schema (after removing `reasoning`) and equals the gold answer. A server error or missing
object counts as incorrect.

Sensitivity: **lenient correct**. The last JSON object holds every gold key with the gold value
and type; extra keys are ignored. This checks that a result is not only a formatting penalty on
the unconstrained arms.

## Confirmatory tests
Per model, pooled over the four tasks (n = 400 pairs), two-sided exact McNemar:

| | Comparison | Predicted by "no room to reason" |
|---|---|---|
| H1 | `schema` vs `free` | schema lower (replication of the pilot) |
| H2 | `schema_field` vs `schema` | field higher |
| H3 | `reason_then_format` vs `schema` | higher |
| H4 | `schema_field` vs `free_field` | little or no cost once there is room |

The family is all 16 tests (4 hypotheses x 4 models), Holm-corrected at 0.05. Each difference is
reported with a 95% paired bootstrap interval.

**Decision rule, per model.** The explanation is *supported* if H2 and H3 are both significantly
positive. It is *partly supported* if only one is. It is *not supported* if neither is. H4 is read
from its interval: a non-significant result is not evidence of no cost.

## Exploratory (no confirmatory claim)
Per-task results, key order (`schema_flipped` vs `schema`), `free_cot` vs `reason_then_format`,
whether the `schema_field` gain is larger on the two arithmetic tasks, the end-to-end pipeline,
reply lengths, truncation and server errors.

## Fixed in advance
No item is dropped. Prompts are not edited after seeing accuracy on the evaluation items.
Plumbing is checked on a separate seed (999). A model that fails to serve is reported as such and
removed from the family, which is then re-corrected.
