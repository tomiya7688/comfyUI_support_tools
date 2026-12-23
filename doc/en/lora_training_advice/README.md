# LoRA training advice and risk estimation (pure logic)

[日本語](../../lora_training_advice/README.md)

## Summary

This is the parent page for pure logic that inspects a dataset before LoRA training starts, makes its main risks visible, and decides a recommended training strategy. Implemented in stage 1 are only the dataset inspection (blocking errors and risks), strategy recommendation, Auto / Manual / Advanced override resolution, and a display facade. The UI, training execution, GPU use, and network access are left for later stages.

- Related Issue: [#280](https://github.com/tomiya7688/comfyUI_support_tools/issues/280) (parent: #274, related: #217)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Dataset inspection (blocking errors and risks), strategy recommendation, Auto / Manual / Advanced resolution, display facade (pure logic and unit tests) | This PR |
| 2 | Recommendation summary UI, risk summary UI, display of recommendation reasons | Later |
| 3 | Manual override UI, path to Advanced settings, resolved Training Profile preview screen | Later |
| 4 | Visual separation of warnings and hard errors on screen, connection to the training start button | Later |
| 5 | Obtaining aggregated values from image analysis (counts, duplicates, background, diversity, resolution, and so on) | Later |

## Design policy

- The input is only pre-aggregated numbers (`DatasetSummary`). Images are not read or measured here.
- Thresholds are defined as constants in `dataset_risk.py` and `strategy_resolver.py`, so numbers are not scattered through the processing code.
- Blocking errors (which stop training) and warnings (which show a reason but do not stop training) are returned as separate lists.
- The screen calls only the `advice.py` facade. It does not depend directly on the strategy resolution internals (`strategy_resolver.py`).
- Auto adopts the recommendation as is and accepts no overrides. Manual can override only the counts (repeats / epochs). Advanced can override all fields. The origin of each field (auto / manual / advanced) is kept.
- The numbers (thresholds and recommended counts or ranks) are initial values and will be tuned after verification on real hardware.

## Risk rules

| Risk (RiskKind) | Condition (default threshold) |
| --- | --- |
| overfitting | Effective sample count is below 20 |
| underfitting | Effective sample count is above 1000 |
| background_leakage | Background leak ratio is 0.3 or more |
| insufficient_diversity | Diversity score is below 0.4 |
| duplicate_dominance | Duplicate ratio is 0.3 or more |
| caption_quality | Missing caption ratio is 0.1 or more |
| insufficient_resolution | Median short side is below the recommended resolution of the family (sd1.5: 512px, sdxl: 1024px, unknown: 512px) |
| class_imbalance | With two or more classes, the largest class share is 0.8 or more |

The only blocking error is "zero images". The effective sample count is "image count minus duplicate count".

## Related

- Implementation: `src/comfyui_support_tools/shared/lora_training_advice/` (`dataset_risk.py`, `strategy_resolver.py`, `advice.py`)
- Tests: `tests/test_lora_training_advice.py`
- Training design itself: [Model training (LoRA)](../model_training.md)
