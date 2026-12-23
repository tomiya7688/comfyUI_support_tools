# Touka Material / Transmission Estimator (Stage 1: pure logic)

## Summary

This page defines the stage 1 deliverable of Issue #343: pure functions and immutable data types that deterministically compute local transmittance, scattering, surface color, and uncertainty. The input is an externally supplied grid of per-region luminance and color statistics. Image loading, model inference, and GUI are out of scope. Existing Touka processing code is not changed.

## Purpose

Even "white fabric over a subject" needs different mixing models for thin fabric, thick fabric, gloss, or wrinkles. Instead of one fixed alpha per pixel, this stage provides an estimate that can express transmission differences between regions. Stage 1 only fixes the shared input/output contract used by later stages (generator conditioning, #79 GT training, #81 comparison).

## Input

- `LocalStatsCell`: statistics for one region.
  - `mean_rgb`: mean R, G, B (each 0 to 255).
  - `luma_std`: standard deviation of luminance (0 to 255).
  - `edge_strength`: mean edge strength (0 to 255).
- `LocalStatsGrid`: row-major list of regions. `width` and `height` are integers of at least 1, and the cell count must equal `width × height`.

Out-of-range values, non-finite values, and type mismatches are rejected with `ValueError`.

## Output

`MaterialEstimate` (row-major; every sequence has length `width × height`):

| Field | Meaning | Computation |
|---|---|---|
| `transmittance` | Local transmittance index (0 to 1) | Luminance (weighted sum with BT.601 weights) divided by the reference luminance, clamped to 0 to 1 |
| `scattering` | Scattering strength index (0 to 1) | 1 minus edge strength divided by 255. Weak edges are treated as blur, i.e. stronger scattering |
| `surface_color` | Estimated surface color (RGB, 0 to 255) | The input mean color is used as is |
| `uncertainty` | Uncertainty (0 to 1) | Luminance standard deviation divided by 128, clamped to 0 to 1 |
| `conservative` | Whether to recommend falling back to conservative candidates | True when the mean uncertainty is 0.5 or more |

`transmittance` and `scattering` are proxy indices, not physically calibrated values. They are for later comparison and conditioning.

## Function

`estimate_material(grid, reference_luma=255.0)`:

- `reference_luma` is the luminance treated as full transmission. It accepts values greater than 0 and at most 255.
- No random numbers or external state are used, so the same input always gives the same result.

## Implemented and not yet implemented

- Implemented: immutable input/output types, the five indices above, the conservative flag, and range validation.
- Not yet (later stages): intrinsic decomposition, shading and specular estimation, texture frequency, statistics computed from images or video, connection to generator parameters, the #79 GT training adapter, #81 multi-estimator comparison, and A/B evaluation on real data.

## Related

- Implementation: `src/comfyui_support_tools/shared/touka_material_estimator.py`
- Tests: `tests/test_touka_material_estimator.py`
- Parent Issue: #343 (related: #14, #65, #78, #79, #81)
- Japanese version: [Touka 素材・透過推定（日本語）](../../touka/material_estimator.md)
