# Room to reason: a pre-specified follow-up on schema-constrained ticket decisions

## Summary
A pilot with one 0.6B model found that constraining a decision step to a JSON schema lowered
correct decisions from 27% to 13%. This follow-up tested the leading explanation, that the schema
leaves no room to reason, with four tasks, 400 items and four models on SGLang's MLX backend.

- **The drop did not reappear.** With the true facts as input, the schema was no worse than the
  same prompt without it in any of the four models.
- **Room to reason helps a lot on the three Qwen models.** A reasoning field ahead of the answer
  added 11 to 45 points over the answer-only schema, and reasoning first then formatting added
  11 to 56 points.
- **It does not help SmolLM2-135M**, where the reasoning field lowered accuracy by 14.5 points.
- So the pre-registered rule returns "supported" for three models. It should be read narrowly: it
  shows that answer-only decisions are limited by the lack of reasoning, **not** that the schema
  caused a loss, because there was no loss to explain.
- **The pilot's drop depended on wording and key order.** It returns with the pilot's prompt, and
  forcing the other key order removes it (post hoc, one model and task).

No claim of novelty is made. See [Related work](#related-work).

## Method
The design was fixed in [ANALYSIS_PLAN.md](ANALYSIS_PLAN.md) and merged before the data were
collected. In short:

- **Tasks.** `refund`, `credit` (both need arithmetic), `warranty`, `priority` (rules only). Gold
  answers are computed by code from the facts. 100 items each, seed 2026.
- **Input.** The decision step receives the true facts, so extraction errors cannot leak in. The
  two-step pipeline of the pilot is run separately.
- **Arms.** See the table in the plan. Temperature 0, `max_tokens` 768, thinking disabled, one
  request at a time, radix cache disabled.
- **Outcome.** *Strict correct*: the last top-level JSON object matches the answer schema (after
  removing `reasoning`) and equals the gold answer. *Lenient correct* ignores extra keys.
- **Tests.** Two-sided exact McNemar per model on 400 pairs, Holm correction over all 16 tests,
  95% paired bootstrap intervals.

**Environment.** SGLang at commit 28bf1376, MLX backend, mlx 0.33.0, mlx-lm 0.32.2, xgrammar
0.2.9, transformers 5.19.0, Apple M4 Max with 36 GB. Model revisions are pinned in
[configs/v2.json](configs/v2.json).

**Checks.** No request returned a server error. For each model and task, 20 replies of the
`schema` arm were requested again, and all 320 came back byte-identical.

## Results
![Strict correct rate by arm for each model](results/v2/figure.svg)

Strict correct (%), 400 items per cell. The full tables, including lenient scoring and per-task
results, are generated in [results/v2/tables.md](results/v2/tables.md).

| Arm | SmolLM2-135M | Qwen3-0.6B | Qwen3.5-0.8B | Qwen3.5-9B (4-bit) |
|---|---|---|---|---|
| `free` | 0.0 | 27.3 | 29.0 | 87.0 |
| `schema` | 15.5 | 31.0 | 29.0 | 88.8 |
| `schema_flipped` | 15.0 | 39.0 | 38.8 | 84.8 |
| `free_field` | 0.0 | 42.2 | 73.5 | 100.0 |
| `schema_field` | 1.0 | 70.8 | 74.0 | 100.0 |
| `free_cot` | 0.0 | 54.0 | 83.0 | 100.0 |
| `reason_then_format` | 15.5 | 54.0 | 85.2 | 100.0 |

For scale, always giving the most common gold answer scores 51% on `refund`, 26% on `credit`,
55% on `warranty` and 31% on `priority`.

### Confirmatory tests
Differences in percentage points with 95% intervals. p values are Holm-adjusted over 16 tests.

| Model | H1: `schema` - `free` | H2: `schema_field` - `schema` | H3: `reason_then_format` - `schema` | H4: `schema_field` - `free_field` |
|---|---|---|---|---|
| SmolLM2-135M | +15.5 [+12.0, +19.0], p<0.0001 | -14.5 [-18.0, -11.0], p<0.0001 | +0.0 [-3.5, +3.5], p=1.0000 | +1.0 [+0.2, +2.0], p=0.6250 |
| Qwen3-0.6B | +3.8 [+1.8, +5.8], p=0.0019 | +39.8 [+33.2, +46.0], p<0.0001 | +23.0 [+17.8, +28.2], p<0.0001 | +28.5 [+23.0, +34.0], p<0.0001 |
| Qwen3.5-0.8B | +0.0 [+0.0, +0.0], p=1.0000 | +45.0 [+39.2, +50.5], p<0.0001 | +56.2 [+51.5, +61.0], p<0.0001 | +0.5 [+0.0, +1.2], p=1.0000 |
| Qwen3.5-9B | +1.8 [+0.5, +3.2], p=0.0938 | +11.2 [+8.2, +14.2], p<0.0001 | +11.2 [+8.2, +14.2], p<0.0001 | +0.0 [+0.0, +0.0], p=1.0000 |

- **H1 (schema lower than free) is rejected in the predicted direction for no model.** Where
  there is a difference, the schema is higher.
- **H2 and H3** hold for all three Qwen models and fail for SmolLM2.
- **H4**: no model shows a cost of the schema once there is a reasoning field. For Qwen3-0.6B the
  constrained version is 28.5 points *better* than the unconstrained one.

### Exploratory observations
These were listed in the plan as exploratory; their p values are unadjusted.

- **Arithmetic.** On the Qwen models the reasoning-field gain is larger on the two arithmetic
  tasks than on the other two, by 59.5 points (0.6B), 36.0 (0.8B) and 17.5 (9B).
- **The format step is lossless or nearly so.** `reason_then_format` equals `free_cot` item for
  item on Qwen3-0.6B and the 9B model, and is higher on Qwen3.5-0.8B (+2.2) and SmolLM2 (+15.5).
- **A reasoning field is not the same as free reasoning.** On Qwen3.5-0.8B, `free_cot` (83.0%)
  beats `schema_field` (74.0%). On Qwen3-0.6B it is the other way round (54.0% against 70.8%).
- **Key order matters, with no consistent sign.** Reversing the keys changes accuracy by +8.0
  (0.6B), +9.8 (0.8B), -4.0 (9B) and -0.5 (SmolLM2) points.
- **End to end, the schema helps.** `pipeline_schema` beats `pipeline_free` in all four models,
  by 1.8 to 18.2 points. Extraction is a large part of it: on Qwen3-0.6B the extracted facts are
  exactly right for 62.5% of items free and 91.2% with the schema.
- **Unconstrained failures are partly format failures.** In the `free` arm Qwen3-0.6B returned no
  parsable object for 89 of 400 items, for example by writing `4 * 25` as a JSON value.

### SmolLM2-135M is at floor
Its non-zero scores should not be read as reasoning. On `priority` every one of its 100 `schema`
replies says urgent and escalate, which is right 30% of the time, about the share of that answer.
Its free replies mostly use the wrong keys, and many of its long replies hit the token limit
(321 of 400 in `free_field`). Its +15.5 on H1 is the schema supplying the format.

## What happened to the pilot
This check was not planned. It asks Qwen3-0.6B the pilot's 120 `refund` items with the true
facts, in the pilot's prompt wording and in this run's
([jsonflow/pilot_check.py](jsonflow/pilot_check.py),
[summary](results/v2/pilot_check/summary.json)). Strict correct:

| Wording | Free | Schema (`refund_total` first) | Schema (`eligible` first) |
|---|---|---|---|
| Pilot | 34.2% | 14.2% | 35.0% |
| This run | 5.8% | 5.8% | not run |

- **The drop is real under the pilot's wording:** -20.0 points [-28.3, -11.7].
- **It is gone under this run's wording.** The two differ by little more than "with the keys
  refund_total and eligible" against "with the keys refund_total, eligible". Without a schema
  that change moves accuracy by 28.3 points [+20.0, +37.5].
- **Forced key order accounts for it.** With the pilot's wording the unconstrained model put
  `eligible` first in 112 of 120 replies, while the schema forced `refund_total` first. After
  seeing this, one more arm forced `eligible` first: it recovered +20.8 points [+12.5, +30.0]
  and matched the unconstrained reply rate. With this run's wording the unconstrained model put
  `refund_total` first in all 120 replies, so the schema changed nothing about the order.
- Under this run's wording 110 of the 120 free replies were not parsable JSON, mostly the
  arithmetic-as-a-value failure.

A likely reading is that committing to a total before deciding eligibility is what hurts, which
would be a narrow form of "no room to reason": the boolean acts as one step of reasoning. This
rested on one model, one task and an arm added after looking at replies. It was then tested as
planned: the effect appears in some models and tasks and reverses in others
([docs/writeup.md](docs/writeup.md)).

## Deviations from the plan
- **Model loading.** One model could not be served offline by repository name, so the harness
  passes the cached snapshot directory of the pinned revision. Made before the evaluation run.
- **Qwen3.5 needed a shim.** SGLang's MLX backend did not serve Qwen3.5 as is. The run disables
  the radix cache (as planned) and loads a short import hook,
  [jsonflow/mlx_shim/sitecustomize.py](jsonflow/mlx_shim/sitecustomize.py). Found on the
  plumbing seed, before the evaluation run. All four models use the same server arguments.
- **Interrupted schedule.** The machine was shared, so the run was spread over a day with the
  server restarted between parts. The harness resumes from the saved replies.
- **Added after seeing the data**, and descriptive only: the figure, the most-common-answer
  baseline and the pilot check above, including its reversed-order arm.

## Limits
- **The decision rule was too weak.** It did not require the drop (H1) before calling the
  explanation supported. A better rule would.
- **Prompt and schema change together.** `schema_field` also asks the model to work step by step,
  so H2 measures the instruction plus the field.
- **Ceiling on the largest model.** The 9B model scores 100% in every arm with room to reason, so
  these tasks cannot separate those arms.
- **Templated tasks.** Each task has one ticket template that states every fact. Real tickets are
  messier.
- **One wording per arm, one backend, greedy decoding, four small models.** Nothing here shows the
  results hold for CUDA backends, larger models or sampling.
- **The schema is not shown in the prompt**, only its key names. Results may differ when it is.

## Related work
- [Tam et al. 2024, *Let Me Speak Freely?*](https://arxiv.org/abs/2408.02442) report that format
  restrictions can lower reasoning accuracy.
- [dottxt, *Say What You Mean*](https://blog.dottxt.ai/say-what-you-mean.html) argues that the
  result depends on prompts and schema design.
- [Castillo, *Say What You Mean... Sometimes*](https://dylancastillo.co/posts/say-what-you-mean-sometimes.html)
  revisits both and finds mixed effects, including from key order.
- [CRANE](https://arxiv.org/abs/2502.09061) lets the model reason freely before constraining the
  answer. [Thinking Before Constraining](https://arxiv.org/abs/2601.07525) studies a similar
  two-stage design.
- [Grammar-Aligned Decoding](https://arxiv.org/abs/2405.21047) and
  [Geng et al. 2023](https://arxiv.org/abs/2305.13971) treat constrained decoding itself, and
  [XGrammar](https://arxiv.org/abs/2411.15100) is the engine used here.
- [SchemaTax](https://github.com/alleyxd/SchemaTax) (a repository, not peer reviewed) measures a
  closely related question.

The remedies tested here are known. What this repository adds is a small, fully replayable paired
study on one backend, including a pilot result that did not survive.

## Reproduce
    make test                                    # checks committed tables against the raw replies
    make tables                                  # rebuilds tables and figure, no model needed
    SGLANG=/path/to/sglang make reproduce        # runs the models again
