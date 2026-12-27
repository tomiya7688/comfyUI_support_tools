# Touka Hard-case (real-image failure collection, classification, and evaluation)

[日本語](../../hard_case/README.md)

## Summary

This is pure logic for recording real-image failures, clustering them along several axes, and re-evaluating them against a fixed regression set. As stage 1 of Issue #341, it implements the failure-record schema, hardness signals, clustering, sample selection, confidence calibration evaluation, and regression-set summarizing and comparison. It does not include image loading, GPU inference, training, or evaluation on real data; those belong to later stages. The implementation is in `shared/hard_case/`.

## Stage 1 scope

| Module | Role |
| --- | --- |
| `failure_record.py` | Schema for one failure (input hash, metadata, candidate scores, selected and rejected candidates, tags, local relative reference) |
| `hardness.py` | Hardness signals (residual, low-confidence area ratio, candidate disagreement, temporal disagreement, artifact score) and a combined score |
| `clustering.py` | Multi-axis clusters keyed by the full signature (media kind, material, all tags) and representative cases |
| `sampling.py` | Priority (hardness, disagreement, confident errors, rare materials) and budgeted selection that interleaves clusters |
| `calibration.py` | Per-bin confidence summaries, expected calibration error, and a separate list of high-confidence errors |
| `regression.py` | Fixed regression-set cases, run summaries (Top-1/3/5, catastrophic rate, ECE), and run-to-run comparison |

## Design decisions

- Image bytes are not stored. Inputs are represented by a SHA-256 hash and a local relative reference; absolute paths and parent-directory references are rejected, so real images are never sent outside.
- Failures are not flattened into one label. A record may carry several tags, and the cluster signature includes all of them.
- Raw confidence is not treated as a probability. Correctness is aggregated per bin, and ECE and high-confidence errors are returned separately.
- Hardness signals may be unmeasured. Unmeasured signals are excluded from the weighted mean, and None is returned when none are measured.
- Every function is deterministic: the same input gives the same result.

## Later stages (not implemented)

- A local history store (saving and loading, for example as JSON Lines).
- Embedding and visual feature extraction, and clustering based on them.
- A fixed real-image regression set and automatic re-evaluation by Touka / Nuno.
- Export for retraining and reranking, and switching to conservative output at low confidence.
- Verification on real data and on GPU (not confirmed in this stage).

## Related

- Tests: `tests/test_hard_case_record_cluster_sampling.py`, `tests/test_hard_case_regression_calibration.py`
- Related Issue: #341 (parents #79, #14, #16, #81, #74)
