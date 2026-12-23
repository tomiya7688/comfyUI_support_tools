# Touka search budget and evaluation history (stage 1, pure logic)

[日本語](../touka_search_budget.md) | [English](#english)

## 日本語

The Japanese version is at [touka_search_budget.md](../touka_search_budget.md).

---

## English

## Summary

As stage 1 of Issue #16, this adds pure logic that stores and aggregates the evaluation history of Touka search runs and decides the search budget for Fast, Balanced, Quality, and Auto. It does not call the GPU, real inference, real models, or any UI. Candidate scoring stays with the existing evaluation (`touka_candidate_ranker.py` and related evaluators from #444). This feature only receives scoring results and records, aggregates, and decides budgets from them. The implementation is `scripts/backend/touka_evaluation_history.py` (history) and `scripts/backend/touka_search_budget.py` (budget).

## Stage 1 scope

| Scope | Content |
| --- | --- |
| Implemented | Evaluation record type, duplicate-free append, conversion to and from JSON-ready dicts, aggregation by generator, parameter, and difficulty band, same-input comparison of search settings, mean gain per refinement iteration, budget table for precision levels, Auto resolution, early-stop check, and gain-per-second check |
| Out of scope (later) | Measurement on GPU, real inference, or real models; UI; persistence of history files (JSONL read and write); connection to the #81 orchestrator; real temporal-window processing for video; VRAM measurement; computing Top-N metrics (the existing evaluation is used) |

## Division with existing evaluation

| Item | Owner |
| --- | --- |
| Candidate scoring, Top-1 and Top-K inclusion, rank agreement (`touka_candidate_ranker.py`) | Existing. This feature does not compute them |
| JSONL summary of history (`touka_evaluation_report.py`) | Existing. Averages by profile and preset. This feature adds aggregation by generator, parameter, and difficulty band |
| Record type, append, aggregation, and search budget for evaluation history | This feature (stage 1) |

The Top-N metrics (`top1_quality`, `top3_good_rate`, `top5_good_rate`, `best_of_n_quality`) are passed in by the caller from the existing evaluation. This feature does not recompute them.

## Evaluation history: EvaluationRecord

| Field | Type | Meaning |
| --- | --- | --- |
| `record_id` | str | Identifier unique within the history (duplicates are rejected on append) |
| `input_key` | str | Key identifying the same input (the unit for comparing search settings) |
| `input_difficulty` | float | Estimated input difficulty, 0.0 to 1.0 |
| `generator` / `backend` | str | Generator and backend used. Empty values are not allowed |
| `parameters` | dict | Search parameters. Normalized internally to name-sorted pairs and immutable. Values must be numbers, strings, bools, None, or tuples of these; mutable values such as list or dict are rejected |
| `candidate_count` / `iterations` | int | Number of candidates and refinement iterations. Zero or more |
| `top1_quality` / `best_of_n_quality` | float | Top-1 quality and best quality among N candidates. Finite numbers |
| `top3_good_rate` / `top5_good_rate` | float | Rate of including a good result. 0.0 to 1.0 |
| `failed` | bool | Whether the run failed. Failed runs are excluded from means |
| `runtime_seconds` / `vram_mb` | float | Runtime and peak VRAM. Zero or more |
| `iteration_gains` | tuple[float] | Quality gain per refinement iteration (in iteration order) |

Values out of range, empty identifiers, non-finite numbers (including NaN and infinity in `iteration_gains`), and mutable parameter values raise `ValueError`.

## Append and aggregation

- `EvaluationHistory.append(record)` returns a new history with the record added at the end and leaves the original unchanged. The same `record_id` is rejected.
- `to_dicts()` and `from_dicts()` convert to and from JSON-ready dicts. A dict whose schema tag `touka-evaluation-history-v1` does not match is rejected.
- `summarize(history, key_fn, input_key=None)` groups records by key and returns counts, failure rate, and means over successful records (Top-1, Top-3, Top-5, Best-of-N, runtime). Passing `input_key` compares only the search settings for that same input.
- `mean_iteration_gains(history)` returns the mean gain for each iteration index.
- `difficulty_band(record)` maps input difficulty to easy, medium, or hard (boundaries at 1/3 and 2/3).

## Search budget

| Precision level | Generators | Candidates | Iterations | top_k | Early-stop gain floor | Fusion | Extra backends | Video time window |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fast | 2 | 4 | 1 | 1 | 0.05 | no | no | 1.0 |
| balanced | 3 | 8 | 2 | 3 | 0.02 | yes | no | 1.0 |
| quality | 3 | 16 | 4 | 5 | 0.01 | yes | yes | 1.5 |

These are initial stage 1 values. They will be tuned later from measured history.

- `budget_for_level(level)` accepts only the three fixed levels (`auto` raises `ValueError`).
- `resolve_auto_level(confidence, difficulty, historical_gain_per_second=None)` selects fast when confidence ≥ 0.8 and difficulty ≤ 1/3, balanced when confidence ≥ 0.5 and difficulty ≤ 2/3, and quality otherwise. If the historical gain per second is below the floor (0.001), it lowers the level by one step.
- `decide_search_budget(request_level, ...)` returns a budget for a request of fast, balanced, quality, or auto.
- `should_stop_early(iteration_gains, min_gain, patience=1)` returns True when every one of the last `patience` gains is below `min_gain`.
- `quality_gain_per_second(...)` computes quality gain per extra second of compute, and `is_worth_more_compute(...)` checks whether it is worth it. A non-positive extra time raises `ValueError`.

## Tests

- `tests/test_touka_evaluation_history.py` (append, validation, dict round trip, aggregation, same-input comparison, iteration gains)
- `tests/test_touka_search_budget.py` (level increase, Auto resolution and downgrade, early stop, gain per second)

Run: `PYTHONPATH=src python -m unittest tests.test_touka_evaluation_history tests.test_touka_search_budget -q`

## Reasons for decisions

- Stage 1 has no external dependencies, and Auto uses only three inputs: confidence, difficulty, and historical gain. Persistence of history and connection to the #81 orchestrator are deferred to stage 2, after evaluator score calibration (#444) is in place.
- Top-N metrics in the history are not recomputed; the results of the existing evaluation are passed in, to avoid running the evaluation twice.
