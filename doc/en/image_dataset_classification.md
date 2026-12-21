# Image Dataset Classification and Sorting (Issue #369)

[日本語](../画像データセット分類.md)

## Summary

This provides `build_sort_plan`, a pure function that builds a copy/move sort plan and a manifest from classification results (multiple labels per image and per axis). It performs no model calls and no file operations; classification results are its input. Plans default to dry-run, and applying a plan that includes moves requires confirmation (`require_confirmation` in `shared/dry_run_contract.py`). Uncertain images are not forced into a single category; they go to an `uncertain` bucket.

## Scope

This document covers only plan generation from classification results. The following are out of scope for this step and remain as follow-up work.

- Recursive input-root scanning and file inventory (recurse_subfolders / include_hidden / follow_symlink)
- Classifiers (character, situation, background, style) and calls to #64 Style Analyzer
- Style embedding clustering, the review UI, cluster merge/split
- Executing copy/move on real files (this step only builds the plan)
- Persisting the manifest (JSON output), integration with #356 and #368

## Input

`ImageClassification` (immutable value)

| Field | Content |
| --- | --- |
| `source_path` | Source image path (must not be empty) |
| `labels` | Axis name to a tuple of labels (e.g. `{"situation": ("school", "sitting")}`) |
| `uncertain` | Whether to isolate the image as uncertain |
| `sidecar_paths` | Sidecars of the image (`.txt`, `.json`, etc.) |
| `manually_corrected` | Whether manually corrected (set by `apply_manual_corrections`) |

## Output

`SortPlan` (immutable value)

- `actions`: a sequence of `SortAction` (source, destination relative to the output root, copy/move, image/sidecar)
- `manifest`: one `SortManifestEntry` per image (source, destination, adopted labels, uncertain flag, manual-correction flag, skipped flag)
- `apply_plan`: an `ApplyPlan` with the operation count, destructive count, and bulk flag
- `dry_run`: defaults to `True`

## Layout

Selected by `layout`. For each axis in `axis_order`, the first label is adopted.

- `nested` (default): pairs of `<axis>/<label>`. Example: `character/character_a/situation/school/001.png`
- `flat`: labels joined with `__`. Example: `character_a__school/001.png`

## Uncertain and unclassified

- If an image's `uncertain` is True, or an axis has no candidates, that axis goes to `uncertain`.
- An image is never forced into a default label.

## Collisions and sidecars

- When the destination collides with an existing destination (`existing_destinations`) or with another planned destination, `collision="suffix"` (default) appends `_2`, `_3`, and so on. Nothing is overwritten.
- `collision="skip"` removes the colliding image from the plan and records it in the manifest as `skipped`.
- Sidecars use the same destination stem as their image (e.g. `001.png` and `001.txt` become `001_2.png` and `001_2.txt`). If a sidecar name does not start with the image stem, `ValueError` is raised.

## Safety

- Labels containing path separators, forbidden characters, `.` or `..` are rejected with `ValueError`.
- Move removes the source, so it is treated as destructive. `confirm_sort_plan(plan, confirmed=False)` raises `PermissionError`.
- Plan generation does not read or write files.

## Functions

| Function | Role |
| --- | --- |
| `build_sort_plan` | Builds a plan from classification results (pure function) |
| `apply_manual_corrections` | Applies manual corrections to classification results (the input is not modified) |
| `confirm_sort_plan` | Verifies the confirmation state before applying |
| `validate_label` | Checks that a label is safe as a path component |

## Verification

- `tests/test_image_dataset_sort_plan.py`: nested/flat layouts with two axes, uncertain isolation, collision suffixes and skip, sidecar stem tracking, move confirmation, manual correction, and rejection of invalid input.
- Large-scale verification with real files is not confirmed.
