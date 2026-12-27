# LoRA Dataset Curator / Caption Planner (design)

[日本語](../../dataset_curator/README.md) | [English](#english)

## English

### Summary

Instead of passing a LoRA training folder straight to a trainer, this design plans a train/validation split, a per-usage caption policy, and group-aware splitting for usages (character / clothing / style / object / pose), deterministically. This stage provides pure functions only: no file reads, no GPU, no training. It covers the split and caption-policy foundation of Issue #356.

### 1. Scope

| Item | Status |
| --- | --- |
| Per-usage caption policy (absorbed concepts / caption concepts / caption format) | Implemented (default table) |
| Deterministic group-aware train/validation split | Implemented |
| Plan from image count, ratio, and seed | Implemented |
| Dataset inventory, duplicate detection, outlier analysis, coverage matrix | Not implemented (later) |
| Sample weights, crop policy, fingerprint, trainer export, #55 probe integration | Not implemented (later) |

### 2. Contracts (`shared/contracts/dataset_curation.py`)

- `DatasetImageEntry(image_id, group_id)`: image ID and near-duplicate group ID.
- `DatasetCurationRequest(usage, images, validation_ratio, seed)`: planning input. Validates usage, non-empty unique images, and ratio (0 or more and less than 1).
- `CaptionPolicy(usage, absorbed_concepts, caption_concepts, caption_format)`: rejects concepts that appear in both absorbed and caption sets.
- `DatasetCurationPlan(usage, train_image_ids, validation_image_ids, caption_policy, warnings)`: train and validation must not overlap, and train must contain at least one image.

All are frozen dataclasses; validation failures raise `ValueError`.

### 3. Planning logic (`shared/dataset_curation_planner.py`)

1. Group images by `group_id`, sorted by image ID.
2. Shuffle the group IDs with `random.Random(seed)` (same input and seed give the same result).
3. Move whole groups to validation until the target `max(1, round(count × ratio))` is reached (0 when ratio is 0).
4. The last group always stays in train so train is never empty.
5. Return `validation_empty` if validation is empty, or `validation_short` if the target is not reached.

Images of one group never split between train and validation, which keeps near-duplicates out of validation.

### 4. Per-usage caption policy (defaults)

| Usage | Absorbed into LoRA | Kept in caption | Caption format |
| --- | --- | --- | --- |
| character | identity, face, unique_hairstyle, unique_accessory | pose, expression, camera, background, clothing | hybrid |
| clothing | garment_design | person_identity, pose, background, lighting | hybrid |
| style | line, coloring, shading, rendering | subject, composition, content | tags |
| object | object_identity, geometry | viewpoint, environment, lighting, composition | short_natural |
| pose | concept | pose, viewpoint, expression, background | tags |

The caption format is a default. It is expected to be revised by comparing real data in the #55 probe search.

### 5. Unconfirmed items

- This stage has unit tests only. Actual training and GPU use are not confirmed (未確認).
- Default caption formats and concept names are provisional and must be reviewed against real-data evaluation.
