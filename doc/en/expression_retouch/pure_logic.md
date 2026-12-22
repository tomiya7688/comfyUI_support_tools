# Stage 1: Pure logic

[日本語](../../expression_retouch/pure_logic.md)

## Summary

Pure logic that builds target parameters from an expression preset, applies intensity, and decides a plan that keeps only the regions to edit. It converts a natural-language expression instruction with English keywords, selects a backend by capability requirements, and performs rejection and Top-N selection from candidate evaluation values. It does not handle images, masks, or models, and the same input always gives the same result. The implementation is in `shared/expression_retouch/`.

## Modules

| File | Responsibility |
| --- | --- |
| `expression_presets.py` | Expression parameters (`ExpressionParameters`), preset table, intensity interpolation, natural-language conversion (`parse_expression_prompt`), `ExpressionTarget` |
| `edit_request.py` | Edit regions, selection groups, parameter-to-region mapping, `ExpressionEditRequest`, `build_edit_plan` |
| `backend_routing.py` | `ExpressionRetouchBackend` capability declaration, `requirements_for`, `select_backend` |
| `candidate_ranking.py` | Candidate strength plan (`plan_candidates`), `CandidateScores` and final score, `rank_candidates` |

## Expression parameters

| Parameter | Range | Neutral | Region |
| --- | --- | --- | --- |
| `smile_strength` | -1 to 1 (negative lowers the mouth corners) | 0 | Mouth |
| `mouth_open` | 0 to 1 | 0 | Mouth |
| `mouth_asymmetry` | -1 to 1 | 0 | Mouth |
| `eye_openness_left` / `_right` | 0 to 1 (0 is closed) | 1 | Left eye / right eye |
| `eyebrow_raise_left` / `_right` | -1 to 1 | 0 | Eyebrows |
| `eyebrow_inward` | 0 to 1 | 0 | Eyebrows |
| `blush_strength` | 0 to 1 | 0 | Cheeks |
| `tear_strength` | 0 to 1 | 0 | Tears |
| `gaze_x` / `gaze_y` | -1 to 1 | 0 | Both eyes |

"Left" and "right" are as seen in the image and may not match the subject's own left and right.

## Presets

There are 15 presets: `neutral`, `slight_smile`, `smile`, `laugh`, `angry`, `sad`, `crying`, `surprised`, `embarrassed`, `worried`, `sleepy`, `wink_left`, `wink_right`, `smirk`, and `shout`. Each preset holds only the difference from neutral.

## Intensity

The expression intensity `intensity` (0 to 1) is a linear interpolation starting from the neutral value.

`value = neutral + (preset value − neutral) × intensity`

Intensity 0 gives neutral, and intensity 1 gives the preset itself.

## Natural-language conversion

`parse_expression_prompt` converts an English natural-language text into an `ExpressionTarget`.

1. Find expression keywords (for example smile, angry, sad, cry, wink left) in the lowercased text.
2. Choose the phrase that appears earliest. If positions tie, choose the longer phrase (so `slight smile` beats `smile`).
3. A `wink` without a side becomes `wink_right` (the default).
4. If `slight` modifies the text and the preset is not `slight_smile`, the intensity becomes 0.5.

Examples: `slight smile` gives `slight_smile`, `angry but cute` gives `angry`, `sad expression with teary eyes` gives `sad`, and `wink with an open-mouth smile` gives `wink_right`.

The limit is 200 characters. If no expression can be identified, `ValueError` is raised. Japanese expressions, compound instructions such as "open the mouth", and free per-parameter input are left for later stages.

## Edit regions

- Region names: `full_face`, `left_eye`, `right_eye`, `eyebrows`, `mouth`, `cheeks`, `tear_region`.
- Selection groups: `face_all` (whole face, no restriction), `eyes` (both eyes), `eyebrows`, `mouth`, `left_eye`, and `right_eye`.
- If the selection is empty, nothing is restricted. If a selection is given, parameters outside its regions are reset to neutral, and their names are kept in `dropped_parameters`.
- The required regions are the union of the regions of parameters that changed from neutral. A plan with no change has `is_noop` set.

## Edit plan

`build_edit_plan` creates an `ExpressionEditPlan` from an `ExpressionEditRequest`.

- `style_mode` (`anime` or `photo`)
- `parameters` (expression parameters after region restriction)
- `edit_regions` (required regions, sorted)
- `dropped_parameters` (names reset to neutral because they were outside the selection)

## Backend capability selection

`ExpressionRetouchBackend` declares `name`, `supports_anime`, `supports_photo`, `local_mask`, `identity_reference`, `instruction_edit`, `max_resolution`, and `recommended_vram_gb`.

- Requirements come from `requirements_for(style_mode, identity_strength, image_max_side)`. Local editing always requires a mask, and a reference image is required when identity strength is 0.5 or higher.
- `select_backend` returns the first backend that meets the requirements, in registry (priority) order. A duplicate name raises `ValueError`, and no capable backend also raises `ValueError`.

VRAM is a declared value. This stage does not measure it or decide whether execution is possible.

## Candidate strength plan

The candidate count is 1 to 3. The levels are:

| Candidate count | Levels used |
| --- | --- |
| 1 | standard |
| 2 | conservative, standard |
| 3 | conservative, standard, stronger |

| Level | Intensity scale | Denoise | Mask growth (px) | Identity weight |
| --- | --- | --- | --- | --- |
| conservative | 0.6 | 0.30 | 0 | 1.0 |
| standard | 0.8 | 0.45 | 4 | 1.0 |
| stronger | 1.0 | 0.60 | 8 | 0.8 |

Intensity is `min(1, expression intensity × intensity scale)`. Denoise and mask growth are declared values used by the backend execution stage (later).

## Scoring and Top-N

The final score is the following formula. Later evaluators supply each value.

`final score = expression match + identity preservation + locality + visual quality − non-target change − artifact penalty`

- Each value is in the range 0 to 1. Non-target change and artifact penalty are better when lower.
- Hard rejections are the following two.
  - `identity_drift`: identity preservation is below 0.5.
  - `non_target_change`: non-target change is above 0.3.
- `rank_candidates` sorts candidates that were not rejected by final score, highest first, and ties by label. It assigns ranks 1 onward to the top `top_n` (1 to 3). Rejected candidates go to `rejected`, sorted by label.

## Not implemented in this stage

These are not part of stage 1 and remain for Issue #353's completion criteria.

- Face detection, landmarks, face-part segmentation, mask generation, and manual mask refinement.
- Backend execution (masked inpaint, low-denoise img2img, instruction edit) and composite.
- Expression classification, measurement of eye, eyebrow, and mouth shapes, numeric identity and non-target change, and quality evaluation. This stage only receives evaluation values (`CandidateScores`) from outside.
- `ExpressionEditResult`, metadata/history storage, preview UI, and candidate grid.
- Workflow Preset integration, batch expression sheet, and direct free-form parameter input.
- Verification with real images and models. Not confirmed in this stage.

## Related

- Parent page: [Expression Retouch](README.md)
- Tests: `tests/test_expression_retouch.py`
