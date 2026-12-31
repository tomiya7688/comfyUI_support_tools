# Training data count band strategy design (Dataset-aware Training Mode)

[日本語](../../dataset_strategy_rules/README.md) | [English](#english)

## Summary

The number of training images decides the LoRA training strategy, from `one_shot` to `very_large`. The base decision uses the count only. If duplicates and composition diversity are low, the strategy is lowered by one step, and only downward. Users choose one of three modes: Auto, Manual, or Advanced. A training profile is built per strategy, and the resolution and caption format change per model family (sd15, sdxl, flux, qwen_image). Risks are shown before training. Pseudo-data expansion is limited to the small-count strategies and is used only when the user opts in.

This page is the design reference (the Japanese version is canonical). Tuning the default values with real training, running on real datasets, and checking generation in ComfyUI and A1111 are not done yet (see "Unfinished items").

## English

### 1. Purpose and scope

- Purpose: decide the training strategy and training profile from image count and quality facts, using pure functions. Show risks such as overfitting and underfitting to the user before training starts.
- Scope: analysis (`dataset_analysis`), strategy decision (`training_strategy_resolver`), count bands (`dataset_strategy`), profiles (`training_profiles`), risks (`training_risk`), expansion eligibility (`pseudo_expansion`), and the entry point that combines them (`dataset_training_plan`).
- Out of scope: actual training runs, image generation, and the GUI display range (the split with #280 is pending a decision).

### 2. Count bands

`resolve_strategy_name` maps a count to a strategy name. Each band is a closed interval that includes both ends, with no overlap and no gap. Boundary values (20, 100, 1000) belong to the lower band.

| Strategy | Image count |
|---|---|
| `one_shot` | 1 |
| `low_shot` | 2 to 5 |
| `few_shot` | 6 to 20 |
| `standard` | 21 to 100 |
| `large` | 101 to 1000 |
| `very_large` | 1001 or more |

- Zero or negative values raise `ValueError`. Values that are not int, including `bool`, raise `TypeError`.
- The same input always gives the same output.
- Stage 1 uses the count only. It does not use image quality information.

### 3. Downward one-step adjustment for duplicates and diversity

The base strategy is decided by the count alone. It is lowered by one step, to the next lighter strategy, only when the information ratio below is less than `LOW_INFORMATION_RATIO` (0.5).

- Information ratio = composition diversity (`composition_factor`) × (1 − duplicate ratio (`duplicate_ratio`))
- The adjustment only goes downward. Small counts are never made heavier.
- When the base is `one_shot` (the lightest), no adjustment is made.
- The reason is written to `reasons` as text and shown to the user.

### 4. Selection modes (Auto / Manual / Advanced)

| Mode | How the strategy is chosen | Extra settings | Argument rules |
|---|---|---|---|
| Auto | Decided automatically from the count base and adjustment | None | `manual_strategy` must not be given |
| Manual | The user names the strategy. The automatic suggestion is kept in `reasons` | None | `manual_strategy` is required. Value must be one of the six strategies |
| Advanced | Same strategy as Auto, with extra settings applied on top | Yes (`advanced_overrides`) | `manual_strategy` must not be given. Extra settings are accepted only in advanced mode |

- The target type (`target_type`) is one of `character`, `person`, `outfit`, `object`, `style`, or `concept`.
- Invalid mode, target, or strategy names raise `ValueError`.

### 5. Profiles per model family

Profiles are built with `resolve_training_profile(strategy, target, model family, overrides)`. Values are merged in this order: strategy base values, target overrides, model family overrides, then Advanced overrides.

- Model families (`MODEL_FAMILIES`): `sd15`, `sdxl`, `flux`, `qwen_image`
- Model family overrides, for example: resolution (512 for sd15, 1024 otherwise), whether the text encoder is trained, and caption format (`tags` for sd15 and sdxl, `natural_language` for flux and qwen_image)
- Strategy base values, for example: learning rate, epochs, rank, optimizer (AdamW8bit), and the default for pseudo expansion (enabled for one_shot and low_shot)
- Profiles can be saved and restored as JSON (`profile_to_json`, `profile_from_json`).
- The numbers are initial values. Tuning them requires GPU training verification (see Unfinished items).

### 6. Risk display

`estimate_risks` returns a level (low, medium, or high) and a reason for each of the following eight items. `format_recommendation` combines them with the recommendation reasons into display text.

- `overfitting` (higher when the effective sample count is low)
- `underfitting` (medium when a large strategy has low caption coverage)
- `background_leakage`
- `insufficient_diversity`
- `duplicate_dominance`
- `caption_quality` (high when caption coverage is low, medium when quality is low)
- `insufficient_resolution` (judged by the median short side)
- `class_imbalance`

### 7. Adoption gate for pseudo-data expansion

Pseudo-data expansion can be enabled only for the small-count strategies (`one_shot` and `low_shot`). The check has two steps.

1. Eligibility: `is_expansion_enabled(strategy, user opt-in)`. It is true only when the strategy is a small-count strategy and the user opted in. The default is not selected.
2. Adoption of generated candidates: `judge_synthetic_candidates`. A candidate is adopted only when it meets all of these thresholds.
   - Identity (consistency of the person or character) is 0.8 or more
   - Attribute retention is 0.7 or more
   - Artifact score (fewer breakdowns, higher is better) is 0.8 or more
   - Composition novelty is 0.2 or more
   - Thresholds must be in the range 0 to 1. Out-of-range values raise `ValueError`.

The evaluation scores themselves come from the generation environment such as ComfyUI. Producing those scores is outside the scope of this design.

### 8. Entry point and return value

`plan_dataset_training` builds analysis, strategy, profile, risks, expansion eligibility, and display text in one call and returns a `TrainingPlan`. The same input always gives the same result, with no side effects.

### 9. Verification items and pass criteria

| Item | Pass criterion | Status |
|---|---|---|
| Count band boundaries | Every boundary value (1, 2, 5, 6, 20, 21, 100, 101, 1000, 1001) returns the expected strategy. Bands are contiguous | Confirmed by unit tests (`test_dataset_strategy.py`) |
| Invalid input | Zero, negative, bool, and non-int are rejected | Confirmed by unit tests |
| Downward adjustment for redundant data | Large data with low duplicate or diversity goes one step lighter. Small counts are not made heavier | Confirmed by unit tests (`test_training_strategy_plan.py`) |
| Manual / Advanced argument rules | Invalid combinations are rejected | Confirmed by unit tests |
| Profile coverage | Every strategy and model family builds. Unknown override keys are rejected. JSON round trip restores the same values | Confirmed by unit tests |
| Plan entry point | Strategy, expansion eligibility, and display text per mode are as expected | Confirmed by unit tests |
| Analysis input checks | Analysis inputs are validated and the same input gives the same result | Confirmed by unit tests (`test_dataset_analysis.py`) |
| Threshold values | 0.8, 0.7, 0.8, 0.2, and the information ratio 0.5 are valid on real data | Not confirmed. Needs real-data verification |
| Profile numeric values | Initial values such as learning rate converge in real training | Not confirmed. Waiting for GPU |

Unit tests confirm the behavior of the pure functions. They do not confirm the quality of results on real data or real training.

### 10. Unfinished items (kept as not confirmed)

- Tuning by real training: adjusting learning rate, epochs, and thresholds needs real training on a GPU. Not confirmed until a GPU environment is available. Real training runs through the reserved local queue.
- Threshold verification on real data: whether the adopted thresholds (0.8, 0.7, 0.8, 0.2) and the information ratio 0.5 are valid on real data is not confirmed. Real-data verification is needed.
- Runs on real data: analysis and strategy decisions on real image sets are not confirmed until checked in a real environment.
- Generation checks in ComfyUI and A1111: checking candidate evaluation for pseudo expansion and training results needs a real environment (ComfyUI and A1111).
- GUI display range: which items appear in the GUI is undecided. It depends on the split with #280 and is pending a decision.

### 11. Related

- Implementation: `src/comfyui_support_tools/shared/dataset_strategy.py`, `dataset_analysis.py`, `training_strategy_resolver.py`, `training_profiles.py`, `training_risk.py`, `pseudo_expansion.py`, `dataset_training_plan.py`
- Tests: `tests/test_dataset_strategy.py`, `tests/test_dataset_analysis.py`, `tests/test_training_strategy_plan.py`
- Issues: #274 (Dataset-aware Training Mode), #280 (split with GUI display)
