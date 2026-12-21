# LoRA loss curve evaluation (Validation / Result Evaluation, stage 1)

[日本語](../../lora_validation/README.md)

## Summary

Provides a deterministic pure function and immutable data type that judge the best step and signs of overfitting or underfitting from numeric series in LoRA training logs (training loss and validation loss by step). This is stage 1 of Issue #282. It does not include running training, GUI, file I/O, or image-generation validation. For the same input, the judgement always returns the same result.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Validation of loss series (integer steps, finite values, ascending steps) | Implemented (`validate_loss_series`) |
| Best step (minimum validation loss; ties keep the earlier step) | Implemented (`evaluate_loss_curve`) |
| Overfitting signs (trailing consecutive rise of validation loss and its start step) | Implemented |
| Suspected underfitting (small relative improvement of training loss) | Implemented |
| Strict monotonic decrease of validation loss | Implemented |
| Validation image generation, strategy presets, score aggregation | Out of scope (later) |
| Retraining suggestions, profile/version comparison, result persistence | Out of scope (later) |
| GUI, file I/O, running training | Out of scope |

## Input and output

- Input: `train_losses` and `validation_losses`, each a sequence of `(step, loss)`.
- Output: `CurveAssessment` (immutable data type).

| Field | Meaning |
| --- | --- |
| `status` | `ok` or `insufficient_data` |
| `best_step` / `best_loss` | Point with the best validation loss (`None` if not judged) |
| `overfit_detected` | Whether there are signs of overfitting |
| `overfit_start_step` | Step where the validation loss started rising (`None` if no sign) |
| `underfit_suspected` | Whether training loss improved little, suggesting underfitting |
| `validation_monotonic_decreasing` | Whether validation loss strictly decreases monotonically |
| `reasons` | Tuple of reason codes (`overfit_validation_rising`, `underfit_train_flat`, `insufficient_validation_points`) |

## Judgement rules

1. Validate both series. Steps are integers (bool not allowed), at least 0, and strictly ascending. Loss values are finite numbers (bool not allowed).
2. If the number of validation points is below `min_validation_points` (default 3), return `insufficient_data` and skip the overfit and underfit checks.
3. Best: the point with the minimum validation loss. On ties, the earlier point is chosen.
4. Overfit: if the number of consecutive trailing rises of validation loss is at least `overfit_patience` (default 3), overfitting is suspected. The start is the point where the rise began.
5. Underfit: if the relative improvement of training loss `(first − last) ÷ |first|` is below `underfit_min_relative_improvement` (default 0.05), underfitting is suspected. If the first value is 0, or there are fewer than 2 points, the improvement is treated as 0.

The thresholds (3 points, 3 rises, 5%) are initial values. They will be tuned on real data in a later stage.

## Design position

The judgement is a pure function in `src/comfyui_support_tools/shared/lora_validation_curve.py`. It depends on no I/O, training, or GUI, and later validation execution and result evaluation will feed it inputs.

## Verification

- `tests/test_lora_validation_curve.py` checks short series, monotonic decrease, the overfit shape, a rise shorter than the threshold, underfitting, tie-breaking on the best step, invalid input, and immutability and determinism.
