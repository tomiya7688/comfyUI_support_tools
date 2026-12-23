# Face Style Retouch (face-only drawing style change)

[日本語](../../face_style_retouch/README.md)

## Summary

This is the design page for a feature that changes only the face region of an existing image: line, shading, medium, era, and detail density. The goal is to keep expression, identity, head pose, gaze, hair, clothing, and background. This page covers **stages 1 and 2 of Issue #384 (pure logic that uses no image, model, or GUI)**, which are implemented. Face detection, mask generation, backend calls, and GUI are left for later stages. The Japanese page is canonical.

## Stage 1 scope (implemented)

| Item | Implementation |
| --- | --- |
| Drawing style target (line, shading, medium, era, density, strength, preserve flags) | `shared/face_style_retouch/style_target.py` |
| Edit scope (mode, target face selection, split of changed and kept axes, preserve-policy checks) | `shared/face_style_retouch/edit_scope.py` |
| Face region rectangle geometry (margin expansion, clipping to the image, overlap ratio, resolution check) | `shared/face_style_retouch/face_region.py` |
| Evaluation contract (style success and identity/expression preservation scored separately, hard reject) | `shared/face_style_retouch/evaluation_contract.py` |
| Unit tests | `tests/test_face_style_retouch.py` |

## Drawing style target (FaceStyleTarget)

The vocabulary matches the axes of #64 Style Analyzer. An axis left as `None` is not changed.

| Axis | Allowed values |
| --- | --- |
| `line_style` | `thin_line`, `thick_line`, `clean_lineart`, `rough_sketchy`, `soft_line`, `sharp_line` |
| `shading_style` | `cel_shading`, `flat_color`, `soft_shading`, `painterly`, `gradient_heavy`, `high_contrast_shading` |
| `medium` | `digital_anime`, `watercolor_like`, `oil_painterly_like`, `pencil_like`, `ink_like` |
| `era` | `retro_anime`, `anime_2000s`, `modern_anime`, `contemporary_illustration` |
| `detail_density` | `simplified`, `standard`, `detailed`, `highly_detailed`, `chibi_deformed` |

- `stylization_strength`: a finite number from 0.0 to 1.0 (default 0.5).
- Preserve flags (all True by default): `preserve_identity`, `preserve_expression`, `preserve_pose`, `preserve_gaze`, `preserve_hair`, `preserve_palette`.

## Edit modes and target faces

| Mode | Axes that may change |
| --- | --- |
| `line_only` | `line_style` |
| `shading_only` | `shading_style` |
| `density_only` | `detail_density` |
| `full_face_style` | all five axes |

- Face selection: `main` (the face with the largest area; on a tie, the one detected first), `all` (every face), `selected` (exactly one face), `selected_group` (two or more faces).
- `main` and `all` do not accept manual face numbers. Numbers must be 0 or more, less than the face count, and unique.
- Resolved face numbers are returned in ascending order. Applying one target to several faces unifies their drawing touch.

## Validation rules (resolve_face_edit)

1. The mode must be known.
2. `preserve_identity`, `preserve_expression`, `preserve_pose`, and `preserve_gaze` must not be False. False would change identity, expression, or pose, so this feature rejects it and hands it off to a separate retouch (for example #353).
3. At least one axis must be changed, and every changed axis must be editable in the mode.
4. At least one face must be detected, and the selection must satisfy the rules above.

The result (ResolvedFaceEdit) holds the mode, the target, the changed axes, the kept axes (the rest), and the target face numbers. The kept axes and changed axes together cover AXIS_NAMES exactly.

## Face region geometry (face_region)

- `FaceBox` is an integer rectangle in image coordinates. The right and bottom edges are exclusive.
- `expand_box` multiplies the longer side by the margin ratio, rounds to whole pixels (0.5 rounds up), expands on all four sides, and clips to the image.
- `clip_box` keeps the rectangle inside the image and rejects a rectangle that lies entirely outside.
- `overlap_ratio` is the shared area divided by the area of the rectangle itself. It can be used to judge overlap with hair (bangs).
- `is_resolution_sufficient` checks that the shorter side is at least `FACE_MIN_SIDE_PX` (provisionally 64 px).

Pixel masks, outlines, and precise hair boundaries are made in stage 2 or later. In this stage the rectangles are treated as coarse regions.

## Evaluation contract (evaluation_contract)

The evaluator (an image model or similar) provides individual scores from 0.0 to 1.0. This module does not produce evaluation values itself.

- `style_score` = `style_match` (the standalone measure of style success).
- `identity_expression_score` = the mean of identity and expression (the standalone measure of preservation).
- `total` = style + identity + expression + pose + boundary + general − non_target_change − artifact_penalty.
- Hard reject: identity below `IDENTITY_HARD_REJECT_THRESHOLD` (provisionally 0.5) gives `identity_drift`; expression below `EXPRESSION_HARD_REJECT_THRESHOLD` (provisionally 0.5) gives `expression_drift`.

The thresholds are provisional. Calibration on real images is not confirmed.

## Decisions made in stage 1 (and why)

- Face detection, mask generation, backends, and GUI are not included. The contract is fixed with pure logic first so that later stages can use the same contract.
- `main` is the face with the largest area, so the result does not depend on detector ordering.
- `selected` means exactly one face and `selected_group` means two or more, so the two meanings stay distinct. This is a reversible design choice.
- A `density_only` mode was added to represent the detail-density-only change listed in the Issue's preserve-first strategy.
- The thresholds and minimum resolution are provisional and will be re-decided on real images.

## Out of scope for stage 1 (remaining acceptance items)

- Face detection and parsing, landmarks, pixel masks, and blending at face and hair boundaries.
- Connection to #64 Style Analyzer (before/after axis evaluation).
- Natural-language instructions and style extraction from a reference image.
- Backend capability routing, candidate generation, Top-K, local repair, and batch or multi-face execution.
- The result and metadata schema (FaceStyleRetouchResult) and UI.
- Verification with real images and models (not confirmed).

Of the acceptance items in Issue #384, stage 1 covers only expressing these as contract data: the preservation policy (identity, expression, head pose, and gaze are not changed), the edit modes (line only, shading only, or full style), and the evaluation contract that reports style success and preservation separately. Achieving them on real images is not confirmed.

## Stage 2 scope (implemented)

Stage 2 adds only deterministic computation on top of the stage 1 contract. Face detection, masks, and model calls are not included.

| Item | Implementation |
| --- | --- |
| Instruction assembly and consistency check against preserved items | `shared/face_style_retouch/instruction_plan.py` |
| Quality-tier candidate plan (Fast / Standard / Quality / Overnight) and local repair route per failure reason | `shared/face_style_retouch/candidate_plan.py` |
| Normalization of multi-face scope and target sharing check | `shared/face_style_retouch/batch_scope.py` |
| Unit tests | `tests/test_face_style_retouch_stage2.py` |

- The instruction lists each changed axis as `line: thin line` and states the items to keep (identity, expression, head pose, gaze, hair, palette). The same input always produces the same text.
- `verify_face_style_instruction` returns a tuple of violation codes; an empty tuple means consistent. Codes are `axis_missing:<axis>`, `axis_unexpected:<axis>`, `axis_value_mismatch:<axis>`, `keep_missing:<item>`, `text_missing_keep:<item>`, and `keep_violation:<item>`. An instruction that asks to change identity, expression, pose, or gaze is a `keep_violation`.
- Provisional tier values: Fast uses 1 backend, 1 candidate, and no repair. Standard uses 3 candidates, Top-K 1, and 1 repair round. Quality uses 2 backends, 8 candidates, Top-K 2, and 2 repair rounds. Overnight uses 3 backends, 12 candidates, Top-K 3, and 3 repair rounds, with reference and no-reference variants and global re-ranking.
- `route_local_repair` returns a route name for `identity_drift`, `expression_drift`, `hair_changed`, `boundary_seam`, `skin_tone_mismatch`, or `style_too_weak`. Each route repairs only the face region.
- A target is shareable only when the edit mode and the whole style target (including preservation flags and strength) match.

### Decisions made in stage 2 (and why)

- The instruction text is in English, because the natural-language examples in the Issue are in English and this matches the backend instruction vocabulary (a reversible choice).
- Candidate counts, Top-K, and repair rounds are provisional values derived from the Issue wording. They will be re-decided on real images.
- The failure reasons and repair routes copy the "Local repair" table in the Issue.
- Parsing free-form natural-language instructions is not included. Externally made instructions are checked with the verification function.

### Out of scope for stage 2

- Face detection, face parsing, masks, and boundary blending.
- Connection to #64 Style Analyzer and style extraction from reference images.
- Real backend calls, candidate generation and evaluation runs, and local repair execution.
- Result and metadata schema (FaceStyleRetouchResult), and UI.
- Verification on real images and models (not confirmed).

## Related

- Parent issue: [Issue #384 Face Style Retouch](https://github.com/tomiya7688/comfyUI_support_tools/issues/384)
- Related: #24 Semantic Tag Retouch, #353 Expression Retouch, #64 Style Analyzer
- Implementation: `src/comfyui_support_tools/shared/face_style_retouch/`
- Tests: `tests/test_face_style_retouch.py`
