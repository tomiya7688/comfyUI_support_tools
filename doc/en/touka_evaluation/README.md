# Touka Candidate Evaluation Contract (pure logic, stage 1)

[日本語](../../touka_evaluation/README.md)

## Summary

This is stage 1 of replacing the fixed hand-tuned Touka candidate score with an evaluator contract that has a name and version. It defines metrics, normalization to 0–1, explicit weights as data, the calibration record structure, and deterministic ranking with tie-break rules. All of it is implemented as pure functions over numeric inputs. No image processing is performed, and existing Touka call sites are not changed. The implementation is `shared/touka_evaluation/contract.py`. Related Issue: #444.

## Stage 1 scope

- In scope: metric definitions, normalization, weights, evaluator fingerprint, candidate evaluation, disagreement, deterministic ranking, pairwise accuracy and Top-K inclusion, adoption rule, calibration record.
- Out of scope: feature extraction from images, synthetic GT generation, the individual evaluators (mask/shape, appearance, temporal, artifact), migration of `touka_batch.py`, connection to Repair/Retry and Export, config-file externalization, and UI. These are remaining work for later stages (see below).

## Metrics and normalization

`MetricSpec` holds one metric's name, direction, and normalization range.

| Field | Meaning |
| --- | --- |
| `name` | Metric name (unique within an evaluator) |
| `direction` | `higher` (larger is better) or `lower` (smaller is better) |
| `scale_min` / `scale_max` | Normalization range. Values below the minimum score 0; values above the maximum score 1 (clipped) |

Normalization: compute `p = (value - scale_min) / (scale_max - scale_min)`. Use `p` for `higher` and `1 - p` for `lower`, then clip to 0 through 1. 1 is best.

## Weights and evaluator

`EvaluatorSpec` is immutable data with a `name`, a `version`, a tuple of `metrics`, and a tuple of `(metric name, weight)` pairs in `weights`.

- Weights must correspond exactly to the metrics.
- Each weight must be finite and at least 0, and the total must be positive.
- The total score is `score = Σ(weight × normalized point) / Σweight`, within 0 through 1.
- The former fixed coefficients live in this weight data. Whenever the formula or weights change, `version` must change.

`evaluator_fingerprint` serializes the evaluator definition as JSON with sorted keys and returns its SHA-256 hex digest. Results and calibration records store the fingerprint, so histories with the same name but different definitions can be told apart.

## Candidate evaluation result

`evaluate_candidate` takes a candidate ID and raw metric values (a mapping from metric name to number) and returns a `CandidateEvaluation`.

| Field | Meaning |
| --- | --- |
| `candidate_id` | Candidate identifier |
| `evaluator_name` / `evaluator_version` / `spec_fingerprint` | Provenance of the evaluator used |
| `score` | Total score (0 through 1) |
| `breakdown` | Pairs of metric name and normalized point, in definition order |

Missing metrics, unknown extra metrics, and non-numeric values raise `ValueError`. Defaults are never filled in.

## Disagreement and uncertainty

- `score_disagreement` returns the difference between the maximum and minimum scores that several evaluators give the same candidate.
- `is_uncertain` treats a candidate as uncertain when the disagreement is at or above a threshold.

## Deterministic ranking

`rank_candidates` sorts results from a single evaluator only.

1. Duplicate candidate IDs raise an error.
2. If the evaluator name, version, or fingerprint differ, it raises an error.
3. Sort by score descending, after rounding to 9 decimal places.
4. Candidates whose rounded scores are equal are ordered by candidate ID ascending.

The result does not depend on input order. An empty input returns an empty tuple.

## Calibration metrics

- `pairwise_ranking_accuracy(predicted, reference)`: the fraction of pairs where the predicted order matches the reference order (GT or human rating). Pairs with equal reference values are excluded. Pairs that are tied in the prediction get 0.5 credit, and reversed pairs get 0. It raises an error when no comparable pair exists.
- `top_k_inclusion_rate(samples, k)`: the fraction of samples where at least one correct candidate is among the first K entries of the ranking. With K=1 this is the Top-1 accuracy.

## Calibration record

`CalibrationRecord` is immutable data that stores a calibration result.

| Field | Meaning |
| --- | --- |
| `evaluator_name` / `evaluator_version` / `spec_fingerprint` | Provenance of the calibrated evaluator |
| `preset` | Target object or material preset name |
| `ground_truth_source` | Source of the ground truth (e.g. `synthetic_gt`, `curated_human`) |
| `sample_count` | Number of samples used (at least 1) |
| `pairwise_accuracy` / `top1_rate` / `top_k_inclusion_rate` | Rates from 0 through 1 |
| `top_k` | Number of top entries K used for inclusion (at least 1) |

`to_dict()` returns a dictionary suitable for storage.

## Adoption rule

`is_ranker_adoptable(candidate_accuracy, baseline_accuracy)` returns true only when the new ranker's pairwise accuracy is not below the old heuristic's. This is the minimal check for the Issue #444 requirement "do not adopt a ranker worse than the old heuristic".

## Stage 2: validation aggregation and adoption judgment

Stage 2 adds pure aggregation and judgment for checking ranking quality to `shared/touka_evaluation/validation.py`. Stage 1 `contract.py` is not changed.

- `failure_case_recall(samples)`: returns the fraction of truly failing cases that the ranker detected. Each sample is a pair (is failure, was flagged). If there are no actual failures, the recall is undefined and an error is raised.
- `false_improvement_rate(samples)`: returns the fraction of cases claimed as improved that were not actually improved. Lower is better. Returns 0 when there are no claims.
- `ValidationSummary`: holds a ranker's pairwise accuracy, Top-1 rate, failure recall, and false improvement rate. Every rate is validated to lie in 0 through 1.
- `adoption_violations(candidate, baseline)`: returns the names of metrics where the new ranker is worse than the old heuristic, in definition order. Only the false improvement rate is lower-is-better, so it counts as worse when it is higher than the baseline.
- `is_adoptable_on_validation(candidate, baseline)`: judges the ranker adoptable only when no metric is worse. A ranker that is worse on even one metric is not adopted.
- `summarize_calibration_by_preset(records)`: groups calibration records by (preset, evaluator name, version, fingerprint, K) and computes sample-weighted pairwise accuracy, Top-1 rate, and Top-K inclusion rate. Records with different versions or fingerprints are never mixed.

This stage still performs no image processing, synthetic GT generation, model calls, or file I/O. The implementation consists only of pure functions.

## Remaining work (later stages)

- Move the candidate score formula in `scripts/backend/touka_batch.py` to a heuristic-baseline `EvaluatorSpec` and switch the existing call sites.
- Synthetic GT generation and the mask/shape, appearance, temporal, and artifact evaluators (these involve image processing and belong to a separate stage).
- Connection to #20 `EvaluationResult` through an adapter, and to #81 orchestrator and #16 history optimizer.
- Move weights to a config, learned, or calibrated policy, and run calibration per object/material preset.
- Decide the calibration history storage and the operation for distinguishing versions when candidate scores are updated.
- Real-image and GPU validation is not confirmed. This stage does not perform it.

## Related

- Parent Issue: #444 (Touka candidate evaluation). Related: #20 (shared Quality Evaluator), #81 (Best-of-N), #16 (search budget optimization), #247 (Evaluation -> Repair/Retry)
- Implementation: `src/comfyui_support_tools/shared/touka_evaluation/contract.py` (stage 1), `src/comfyui_support_tools/shared/touka_evaluation/validation.py` (stage 2)
- Tests: `tests/test_touka_evaluation_contract.py`, `tests/test_touka_evaluation_validation.py`
