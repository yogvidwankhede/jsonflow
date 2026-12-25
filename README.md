# jsonflow

Does forcing a model to emit valid JSON make its answers better or worse?
A two-step support-ticket pipeline (extract facts, then decide a refund), run twice on the same
120 items against an SGLang server: free-form, and constrained by a JSON schema.

## Results
Qwen3-0.6B, thinking disabled, temperature 0, SGLang MLX backend (commit 28bf1376), Apple M4 Max.

| Metric | Free | Constrained | McNemar p |
|---|---|---|---|
| Extraction valid and correct | 0.825 | 1.000 | < 0.001 |
| Decision valid | 0.342 | 1.000 | < 0.001 |
| Decision correct | 0.267 | 0.133 | 0.004 |

**Finding.** The schema fixed every format failure, but correct decisions fell by half:
22 items were right only free-form, 6 only with the schema. A valid-output rate alone would
report this change as a pure improvement. One plausible reason, not tested here, is that the
schema leaves the model no room to reason before answering.

## A setup trap on Apple Silicon
Without `--mlx-enable-sampling`, the MLX backend accepts a JSON schema but never applies the
token mask. Requests whose natural output leaves the schema fail with HTTP 500
("Grammar accept_token failed"); the rest succeed only by chance. `--device mps` raised
"Unsupported device: mps" on the same requests. The captured error is in
[results/grammar_failure_overlap_on.txt](results/grammar_failure_overlap_on.txt).

## Run
The table above came from the harness at commit `a88f626`. A larger second run is specified in
[ANALYSIS_PLAN.md](ANALYSIS_PLAN.md):

    SGLANG=/path/to/sglang make reproduce    # serves each model in configs/v2.json and runs it
    make test

## Limits
The pilot covers one very small model and one synthetic task.
