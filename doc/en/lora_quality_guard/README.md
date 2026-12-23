# LoRA Quality Guard (weight cap suggestion, stage 1)

[日本語](../../lora_quality_guard/README.md)

## Summary

As stage 1 of Issue #288, this provides pure, deterministic functions and immutable data types that suggest capping a LoRA's applied weight, based on the weight and an external quality score. It contains no inference, GUI, or I/O. The caller supplies the quality score as a number (0.0 to 1.0); this stage does not compute it.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Weight validation (0.0 to 2.0; NaN, infinity, bool, and non-numbers rejected) | Implemented (`shared/lora_quality_guard.py`) |
| Quality score validation (0.0 to 1.0; NaN, infinity, bool, and non-numbers rejected) | Implemented |
| Weight cap derived from the quality score | Implemented |
| Suggestion that suppresses a weight above the cap | Implemented |
| Immutable result (`QualityGuardSuggestion`) | Implemented |
| LoRA type classification, recommended weight bands, total-weight control across LoRAs | Out of scope (later stage) |
| Computing the quality score (image analysis, quality inspection) | Out of scope (supplied by the caller) |
| Generation config adjustment, regeneration, inference calls, GUI, I/O | Out of scope (later stage) |

## Cap

| Quality score | Weight cap |
| --- | --- |
| 0.7 or higher (`QUALITY_THRESHOLD`) | 1.0 (`SAFE_WEIGHT_CAP`) |
| Below 0.7 | 1.0 × quality score ÷ 0.7, rounded to two decimals; floor 0.2 (`MIN_WEIGHT_CAP`) |

## How a suggestion is made

1. Validate the weight (0.0 to 2.0) and the quality score (0.0 to 1.0). Out-of-range, non-finite, or non-numeric values raise `ValueError`.
2. Derive the cap from the quality score.
3. Set the suggested weight to `min(weight, cap)`.
4. Set `reduced` to true when the suggested weight is lower than the input.

The same input always gives the same result. The result is a `QualityGuardSuggestion` (frozen dataclass) and cannot be changed after creation.

## Boundary conditions

- Weights 0.0 and 2.0 are accepted; anything above 2.0 is rejected.
- A quality score of 0.7 is included in the threshold and gets the safe cap (1.0).
- Even with a quality score of 0.0, the cap is not below 0.2.

## Later stages

Recommended weight bands per LoRA type, total-weight control across multiple LoRAs, base model compatibility, generation config adjustment, and post-generation quality checks with retry are handled in later stages.
