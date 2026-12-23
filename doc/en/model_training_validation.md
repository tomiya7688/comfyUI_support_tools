# Model training validation and result evaluation (#282)

[日本語](../モデル学習_検証と結果評価.md)

## Summary

Pure logic that defines per-target validation metrics (character, style, object, general) after training, judges measured values against pass thresholds, records failure reasons in a structured form, and suggests retraining candidates. In stage 1, validation image generation, training runs, and result persistence and comparison are not included. Parent issue: #274. This issue: #282.

## Status

| Item | Status |
| --- | --- |
| Per-target validation metrics and pass thresholds (preset) | Implemented in stage 1 (`scripts/backend/model_training_validation.py`) |
| Per-metric judgement, overall score, pass/fail | Implemented in stage 1 |
| Structured failure reasons (`FailureReason`) | Implemented in stage 1 |
| Retraining suggestions (`suggest_retraining`) | Implemented in stage 1 |
| Summary to JSON conversion (`summary_to_dict`) | Implemented in stage 1. Writing to storage is follow-up work |
| Validation image generation with a trained LoRA | Follow-up |
| Result persistence (with profile/version metadata) and comparison | Follow-up |

## Targets and metrics

Measured values are in the range 0 to 1. Each metric has its own direction. Overfit, underfit, and artifact frequency are problem rates, so lower values are better. Pass thresholds are initial values and will be tuned on real models.

| Target | Metrics (failure reason) |
| --- | --- |
| character | identity (identity_drift), outfit following (outfit_not_followed), pose diversity (pose_collapse), expression change (expression_flat), independence from background (background_leak) |
| style | style strength (style_too_weak), content preservation (content_lost), prompt flexibility (prompt_ignored) |
| object | object identity (identity_drift), viewpoint diversity (viewpoint_collapse), shape consistency (shape_drift), context generalization (context_dependence) |
| general | prompt adherence (prompt_ignored), overfit signs (overfit), underfit signs (underfit), artifact frequency (artifact) |

The strategy is limited to `lora` or `full`, the same set as the existing training plan.

## Judgement and summary

1. `evaluate_validation(target_type, strategy, scores)` checks that the target and strategy are supported, and rejects missing or extra metrics.
2. Each metric is judged against its threshold. A failed metric carries a failure reason.
3. The overall score is the mean of values aligned to the good direction. It is passed only when all metrics pass.
4. `ValidationSummary` holds the per-metric judgements, the failure reasons (in metric order), and the retraining suggestions.

## Retraining suggestions

Each failure reason maps to settings (`RetrainKnob`) and advice. Suggestions are merged per setting and direction (up or down), and the failure reasons that support each one are listed. Advice in opposite directions for the same setting is kept as separate suggestions, not mixed; for example, "raise learning rate" for underfit and "lower learning rate" for artifacts are shown separately, so one suggestion never claims to resolve failures in the opposite direction. The settings are `rank_alpha`, `learning_rate`, `steps_epochs`, `caption_policy`, `dataset_subset`, `regularization`, `synthetic_expansion`, and `duplicate_removal`.

For example, overfit lowers steps and rank, and underfit raises steps and learning rate. Suggestions are proposals only; retraining is not started automatically.

## Summary format

`summary_to_dict` returns a JSON-convertible dictionary with `preset_version`, `target_type`, `strategy`, `overall`, `passed`, `judgements` (`key`, `value`, `passed`, `failure`), `failures`, and `suggestions` (`knob`, `advice`, `reasons`).

## Tests

`tests/test_model_training_validation.py` checks the per-target metric definitions, threshold judgement, rejection of invalid values, missing or extra metrics and unsupported targets or strategies, failure reasons and suggestions, and JSON conversion. It does not use training, GPU, or network access.

## Follow-up (stage 2 and later)

- Validation image generation with a trained LoRA (uses the GPU, so it runs through the local reserved queue)
- Result persistence with profile/version metadata, and comparison between profiles/versions
- Tuning pass thresholds on real models
