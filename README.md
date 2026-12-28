# jsonflow

A paired study of whether forcing a small model to answer in schema-valid JSON changes how often
its decision is right, on support-ticket tasks served by SGLang's MLX backend.

## Results
400 items per model across four tasks, greedy decoding, hypotheses written down before the run.

| Strict correct (%) | SmolLM2-135M | Qwen3-0.6B | Qwen3.5-0.8B | Qwen3.5-9B (4-bit) |
|---|---|---|---|---|
| Answer only, no schema | 0.0 | 27.3 | 29.0 | 87.0 |
| Answer only, schema | 15.5 | 31.0 | 29.0 | 88.8 |
| Schema with a reasoning field first | 1.0 | 70.8 | 74.0 | 100.0 |
| Reason freely, then format with the schema | 15.5 | 54.0 | 85.2 | 100.0 |

![Strict correct rate by arm for each model](results/v2/figure.svg)

- **In the planned run, the schema itself did not lower accuracy.** Schema minus free, same prompt: +15.5
  [+12.0, +19.0], +3.8 [+1.8, +5.8], +0.0 and +1.8 [+0.5, +3.2] points (the last is not
  significant after correction).
- **The pilot's opposite finding traces to key order.** With the pilot's prompt
  wording the schema still costs 20.0 points [11.7, 28.3] on its items, because it forces the total
  to be written before the eligibility decision. Forcing the other order recovers 20.8 points. This
  check was post hoc; the planned follow-up is below.
- **Answer-only replies are the bottleneck for the Qwen models.** A reasoning field ahead of the
  answer adds +39.8 [+33.2, +46.0], +45.0 [+39.2, +50.5] and +11.2 [+8.2, +14.2] points.
- **It backfires on SmolLM2-135M:** -14.5 [-18.0, -11.0]. That model is at floor; on one task it
  gives the same answer to all 100 items.

Brackets are 95% paired bootstrap intervals. All numbers are generated from the raw replies into
[results/v2/tables.md](results/v2/tables.md), and `make test` fails if they drift.

Lower accuracy under format restrictions, and reasoning-first remedies, are published work
([Tam et al. 2024](https://arxiv.org/abs/2408.02442), [CRANE](https://arxiv.org/abs/2502.09061)).
This repository claims no novelty.

## Follow-up: key order
A [plan committed first](docs/preregistration_key_order.md), then 100 new items per task on six
checkpoints. Putting the decision key (such as `eligible`) before the key that follows from it
added 7 to 11 points on four checkpoints, and did not on a 4-bit Qwen3-0.6B or SmolLM2-135M. It
helped on three tasks and hurt on `credit` (-2.8). The rule for "generalises across models" was met
narrowly; the rule for "it is about which key is decided first" was not.
[Write-up](docs/writeup.md).

## How it works
```mermaid
flowchart LR
    T[tasks.py<br>tickets and gold answers] --> E[experiment.py<br>runs every arm on every item]
    A[arms.py<br>prompt and schema per arm] --> E
    E <--> S[SGLang server<br>MLX backend, xgrammar]
    E --> R[(results/v2<br>raw replies)]
    R --> N[analyze.py<br>McNemar, Holm, bootstrap]
    N --> O[tables.md, summary.json, figure.svg]
```

## Quickstart
Checking the results needs Python 3.12 or later, no packages and no model:

```bash
git clone https://github.com/yogvidwankhede/jsonflow.git
```

```bash
cd jsonflow
```

```bash
make test
```

```bash
make tables
```

Running the models again needs an `sglang` executable with the MLX backend on Apple Silicon
(commit 28bf1376 was used). Pinned models that are not cached are downloaded by SGLang. Try two
items per task first, then the full run, which took about three hours of model time on an M4 Max:

```bash
SGLANG=/path/to/sglang make smoke
```

```bash
SGLANG=/path/to/sglang make reproduce
```

The full run resumes from whatever is already in `results/v2`, so to measure afresh, set a new
`out` directory in a copy of [configs/v2.json](configs/v2.json).

## A set-up trap on Apple Silicon
Without `--mlx-enable-sampling`, the MLX backend at this commit accepts a JSON schema but never
applies the token mask. Requests whose natural output leaves the schema fail with HTTP 500
("Grammar accept_token failed"); the rest succeed only by chance. `--device mps` raised
"Unsupported device: mps" on the same requests. The captured error is in
[results/grammar_failure_overlap_on.txt](results/grammar_failure_overlap_on.txt).

## Limits
- Templated tickets that state every fact, one wording per arm, greedy decoding, one backend.
- The reasoning-field arms also ask for step-by-step work, so the gain is the instruction and the
  field together.
- The 9B model reaches 100% with room to reason, a ceiling these tasks cannot see past.
- The pre-registered rule did not require the pilot's drop before calling "no room to reason"
  supported. Read it as: room to reason helps. There was no drop to explain.

## Read more
- [REPORT.md](REPORT.md): method, every test, what happened to the pilot, deviations.
- [ANALYSIS_PLAN.md](ANALYSIS_PLAN.md): the plan, committed before the run.
- [docs/writeup.md](docs/writeup.md): the key-order follow-up.
- [RESEARCH.md](RESEARCH.md): how to extend the study, and open questions with experiments.

## Licence, data and models
The code, documents and results here are under [Apache-2.0](LICENSE). To cite them, see
[CITATION.cff](CITATION.cff).

No third-party dataset is used or committed: the tickets and gold answers are generated by
`jsonflow/tasks.py`. The `results` files hold replies from models that are not included here.
The model cards of the pinned revisions of SmolLM2-135M-Instruct, Qwen3-0.6B, Qwen3.5-0.8B and
Qwen3.5-9B-4bit, and of the 4-bit Qwen3-0.6B and Qwen3.5-0.8B
conversions, declare Apache-2.0; their terms apply if you download them.
