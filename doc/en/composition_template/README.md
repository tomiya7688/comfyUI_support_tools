# Composition Template Pure Logic

[日本語](../../composition_template/README.md)

## Summary

As the first stage of Composition Template Extractor (Issue #355), this provides pure logic for normalizing composition templates, the save format, and applying a template when reusing it. No image analysis is performed; only numeric input data (normalized coordinates) is handled. A template holds no content, style, color, or character-specific information, and any dict containing such keys is rejected both on save and on load. Image analysis adapters (SAM, Pose, Depth, etc.), UI, the template library, prompt export, generation guidance, and integration with #348, #56, #82, #84, and #354 are handled in later stages.

## Scope

| Item | Status in the first stage |
| --- | --- |
| Normalized coordinates (pixel range to 0–1) | Implemented (`normalize_box`) |
| `SubjectRegion` (role, range, depth, facing, attention, relative scale, optional pose) | Implemented |
| `CompositionTemplate` (aspect ratio, shot, camera angle, horizon, vanishing points, regions, confidence, provenance) | Implemented |
| Save format (dict / JSON, schema_version 1, deterministic order) | Implemented |
| Rejection of forbidden keys (style, identity, color, etc.) | Implemented (both on save and on load) |
| Adaptation to another aspect ratio (`crop` / `fit`) | Implemented |
| `stretch` (distorting transform) | Forbidden (ValueError) |
| Projection of a template onto target pixel ranges | Implemented (`to_pixel_regions`) |
| Extraction from images (detection, segmentation, Pose, Depth, vanishing-point estimation) | Out of scope (later; input is numeric data) |
| Smart reflow of regions; separate foreground/midground/background fields | Out of scope (later). The lists are derived from role and depth layer |
| Visual weight, thirds, symmetry, diagonal-flow evaluation items | Out of scope (later) |
| Template library, JSON file input/output, UI | Out of scope (later) |
| Prompt export, generation guidance, integration with #348 / #56 / #82 / #84 / #354 | Out of scope (later) |

## Coordinate system

- Coordinates are normalized to 0–1, with the origin at the top-left (x increases rightward, y increases downward).
- A region range is `[x0, y0, x1, y1]`, and `x0 < x1` and `y0 < y1` are required.
- The horizon and vanishing points accept values outside 0–1 so that positions beyond the frame can be represented.
- The coordinates do not depend on the source resolution, so the same composition yields the same normalized coordinates.

## Save format

- Top-level keys are only `schema_version` (1), `aspect_ratio`, `shot_type`, `camera_angle`, `horizon`, `vanishing_points`, `regions`, `confidence`, and `extraction_provenance`.
- Region keys are only `role`, `bbox`, `depth_layer`, `depth_order`, `facing_direction`, `attention_weight`, `relative_scale`, and `pose_keypoints`.
- `pose_keypoints` is optional and is a list of `[name, x, y]`. Templates that are not of people may leave it empty.
- Output is built with sorted JSON keys, so the same template always produces the same string.
- Forbidden keys (`identity`, `character_id`, `style`, `artist`, `color`, `colors`, `palette`, `clothing`, `texture`, `object_appearance`, `source_object`, etc.) and unknown keys are rejected with ValueError.

## Adaptation (repositioning to another aspect ratio)

| Policy | Behavior |
| --- | --- |
| `crop` | If the target is narrower, crop the width; if wider, crop the height. The window is centered on the main subject and kept inside the image. If the main subject does not fit the window, raise ValueError. Regions outside the window are dropped, and partly outside regions are clipped. A horizon outside the window is treated as absent. |
| `fit` | Fit the whole composition inside the target with padding. Padding appears on the vertical or horizontal side, and no information is lost. |
| `stretch` | Forbidden. |

- Adaptation does not modify the input template; it returns a new template.
- Example: cropping a 16:9 template to 9:16 with `crop` centers the main subject in the window and scales only the horizontal coordinates.

## Projection (pixel ranges at the target size)

- `to_pixel_regions(template, width, height)` converts each region to an integer half-open pixel range at the target size.
- The start is floored and the end is ceiled, so every range is at least 1 px.
- If the template's aspect ratio differs from the target's, apply `adapt_template` first.

## Determinism and side effects

- Every function determines its result from its inputs alone. It uses no random numbers, clock, files, or network.
- Templates and regions are immutable (frozen).

## Tests

- `tests/test_composition_template.py`: normalization (resolution independence), value validation, save-format round trip, determinism and forbidden-key rejection, crop / fit / stretch rejection, horizon handling, and projection onto target resolutions.

## Follow-up Issues

- Image extraction adapters (detection, segmentation, Pose, Depth, vanishing points) generate the input for this template.
- Items of parent Issue #355's Required and Acceptance that this stage does not cover (UI, library, prompt export, generation guidance, use-case integration, evaluation) remain incomplete.
