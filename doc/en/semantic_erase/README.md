# Semantic Erase Retouch Pure Logic (Stage 1)

[日本語](../../semantic_erase/README.md)

## Summary

This provides only the deterministic pure logic of Semantic Erase Retouch (Issue #385) that can be verified without models or a GPU. It covers the semantic erase target (`SemanticEraseTarget`), tag and range validation, binary mask validation, candidate filtering by confidence, range, and protected regions together with match policies, the history record, and the decision rule for the next action after a residual check. Detectors, segmenters, inpaint backends, evaluators, and UI are handled in later stages. Checks on real images and models are not yet confirmed.

## Scope

| Item | Stage 1 status |
| --- | --- |
| Query normalization (tag and natural-language input form) | Implemented (`normalize_tag`) |
| `SemanticEraseTarget` (target type, match policy, fill policy, preserve rules, threshold) | Implemented (`build_target`) |
| Range constraint `RectRange` (half-open rectangle, center-point test) | Implemented |
| Binary mask `MaskSpec` (size validation, bounding box) | Implemented |
| Range and mask size validation against the target image | Implemented (`validate_target_for_image`) |
| Candidate `RegionCandidate` and erase plan `plan_matches` | Implemented |
| Exclusion by protected regions, confidence, and range | Implemented |
| History record `EraseRecord` (non-destructive invariant) | Implemented (`build_erase_record`) |
| Next-action decision after a residual check `decide_residual_action` | Implemented (decision rule only) |
| Natural-language to `SemanticEraseTarget` (Semantic Query Resolver) | Out of scope (stage 2 or later) |
| GroundingDINO / SAM 2 / Grounded SAM 2 / CLIPSeg adapters | Out of scope (stage 2 or later) |
| VLM and face/body parsing fallback for attributes and states (bruise, tear, etc.) | Out of scope (stage 2 or later) |
| LaMa / MAT / BrushNet / PowerPaint / diffusion inpaint backends and router | Out of scope (later) |
| Mask dilation, expansion, and soft-boundary candidate generation | Out of scope (later; stage 1 defines only the mask shape) |
| Actual fill policy processing; fill, preservation, and boundary evaluators | Out of scope (later) |
| Residual re-detection with the same query | Out of scope (later; stage 1 has only the threshold rule) |
| Local repair, Best-of-N, Fast/Standard/Quality/Overnight | Out of scope (later) |
| Batch, history storage, undo/redo, and UI | Out of scope (later) |
| Evaluation on real images and models | Not confirmed |

## Value sets

- Target type: `object`, `attribute`, `state`, `mark`, `text`, `artifact`.
- Match policy: `remove_all`, `remove_selected`, `remove_all_except_selected`, `review_before_erase`.
- Fill policy: `auto` (default), `restore_natural_skin`, `restore_cloth`, `restore_background`, `neutral_clean`, `custom_prompt`.
- Preserve rules: `identity`, `expression`, `hair`, `clothing`, `background`, `style` (duplicates not allowed).
- Confidence threshold: a number from 0 to 1 (default 0.5).
- Query: whitespace collapsed and lowercased; non-empty and at most 200 characters.
- Fill prompt: at most 500 characters. Required for `custom_prompt`, optional otherwise.

## Range and protected region rules

- A range constraint is a half-open rectangle `[left, right) × [top, bottom)`.
- A candidate belongs to a range by its center point, so that candidates straddling the boundary are decided deterministically.
- A protected region excludes a candidate if its rectangle overlaps at least one pixel (safe side).
- Exclusion order: confidence below threshold, then out of range, then protected. Reasons are `low_confidence`, `out_of_range`, and `protected`.
- A selection policy is rejected when the selected ID is not among the eligible candidates.

## History record

- `EraseRecord` represents one operation. Status is `applied`, `needs_review`, `rejected` (all candidates excluded), or `no_match`.
- `original_kept` must always be true. A record that overwrites the original image cannot be created (non-destructive).

## Residual check rule

- If the residual confidence is below the threshold, the action is `accept`.
- If it is at or above the threshold and attempts remain, the action is `expand_mask_retry` (local retry with a larger mask).
- When the attempt limit is reached, the action is `report_residual`.
- Full-image regeneration is never chosen.

## Determinism and side effects

- All functions are pure. There is no randomness, clock access, file I/O, or model call.
- Data classes are immutable and inputs are not modified.

## Tests

- `tests/test_semantic_erase_core.py`: normalization, range and mask, target validation, image size validation, candidate planning (policies, exclusion, duplicates), history, and residual decisions.

## Acceptance left for later stages (#385)

- Actual behavior such as deleting a target by tag only, or narrowing candidates by tag and range, is confirmed when detectors and backends are connected. Stage 1 provides only the pure rules and types used for those decisions.
- Not done yet: natural-language input, detector adapters, attribute fallback, backends, evaluators, local repair, batch, UI, and history storage.
