# Research guide

How to carry this study further. Results so far are in [REPORT.md](REPORT.md).

## Set-up
- `make test` needs only Python 3.12 or later and no model.
- `make reproduce` needs an `sglang` executable with the MLX backend (commit 28bf1376 was used).
  Point `SGLANG` at it. Models not in the Hugging Face cache are downloaded by SGLang.

## How an experiment is put together
| To change | Edit | Contract |
|---|---|---|
| Models, items, seed, token limit, arms | a new file in `configs/` | checked by `jsonflow/config.py` |
| Arms | `jsonflow/arms.py` | a builder `(task, head, reasoning) -> (prompt, schema or None)`, registered in `ARMS` |
| Tasks | `jsonflow/tasks.py` | a `Task` with policy, two schemas and a generator of `(ticket, facts, answer)` |
| Scoring | `jsonflow/validate.py` | pure functions of the reply text |
| Statistics | `jsonflow/analyze.py` | `CONFIRMATORY` and `EXPLORATORY` comparisons |

Every raw reply is kept in `results/<run>/<model>/<task>.jsonl`, so a new scoring rule or
comparison needs no model.

## Start a new run
1. Write down the hypotheses and the decision rule first, as in [ANALYSIS_PLAN.md](ANALYSIS_PLAN.md).
   Make the rule require the effect you set out to explain; the rule of the second run did not.
2. Copy `configs/v2.json` to `configs/<name>.json`. Set a new `out` directory and a new `seed`:
   the items of seed 2026 have now been looked at.
3. Try it on a few items: `python3 -m jsonflow.reproduce configs/smoke.json`.
4. Run it: `python3 -m jsonflow.reproduce configs/<name>.json`. It resumes if interrupted and
   refuses to mix settings in one directory.
5. Change `CONFIRMATORY` in `jsonflow/analyze.py` if the hypotheses changed, then
   `python3 -m jsonflow.analyze --root results/<name>`.

Changing `CONFIRMATORY` changes how `results/v2` is re-analysed, and `make test` will say so.
Keep the old comparisons, or give the new run its own analysis function.

## Open questions and the experiment for each

### 1. Is it the room to reason, or the extra tokens?
Cap the length of the reasoning field and vary the cap. In `jsonflow/arms.py`:

```python
def schema_field_capped(task, head, reasoning, limit=80):
    prompt, schema = schema_field(task, head, reasoning)
    schema["properties"]["reasoning"] = {"type": "string", "maxLength": limit}
    return prompt, schema

ARMS["schema_field_capped"] = Arm(schema_field_capped)
```

First confirm on a few replies that the backend enforces `maxLength`. If accuracy rises with the
cap and then levels off, length is part of the effect.

### 2. Why is a constrained reasoning field better than an unconstrained one on small models?
No model needed to start: compare the `free_field` and `schema_field` replies for the items that
differ. The raw text is in the JSONL files. Candidate causes to test are markdown before the
object, a reasoning string that drifts from the final keys, and repetition up to the token limit.
Then add an arm that forbids markdown in the prompt, without a schema.

### 3. Does showing the schema in the prompt change the result?
The prompts here name the keys but do not show the schema. Add `schema_shown` and `free_shown`
builders that append `json.dumps(task.answer_schema)` to `answer_prompt(task, head)`.

### 4. Why does key order matter, and why does it reverse?
The [key-order study](docs/writeup.md) found gains on some models and `credit` going the other way,
and a 4-bit Qwen3-0.6B that reverses the original cell. No model needed to start: split the replies
in `results/key_order` by gold decision and see which value each order gets wrong. Then plan a run
with answers whose two keys have the same type, to separate order from type.

### 5. How sensitive is the unconstrained baseline to wording?
`jsonflow/pilot_check.py` compares two wordings. Extend `requests` to a set of paraphrases, chosen
before the run, and report the spread of `free` next to the spread of `schema`.

### 6. Do the results hold for other backends and larger models?
`jsonflow/client.py` speaks the OpenAI chat API. For vLLM or SGLang on CUDA, start the server
yourself and call `jsonflow.experiment.run_model(url, settings, name)` with a model entry in the
config. Check that the schema is really applied before trusting any number: see the set-up trap
in the [README](README.md).

### 7. Do the findings survive harder, less templated tickets?
All tickets come from one template per task and state every fact. Add a task with distractor
facts or a fact that must be inferred, and keep the gold answer computed by code. Harder tasks are
also needed for the 9B model, which reaches 100% in every arm with room to reason.
