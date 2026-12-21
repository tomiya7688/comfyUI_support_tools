# Touka Burst / Multi-frame Registration and Evidence Fusion (Stage 1, pure logic)

[English](README.md) | [日本語](../../burst_registration/README.md)

> Summary: Given externally supplied per-frame translations, this pure function and its immutable data types align multiple frames to a reference coordinate system and fuse each pixel as a confidence-by-frame-weight weighted mean. Image loading, feature detection, motion estimation, inference, and GUI are out of scope. Existing Touka code is not changed.

Related Issue: #342 (Touka: Burst / Multi-frame Registration + Evidence Fusion). Parents: #14, #65, #81, #16.

## 1. Purpose

Burst photos and short video contain weak observations spread across frames. Stage 1 isolates only the alignment result and evidence fusion as pure functions. Motion estimation (ECC, Lucas-Kanade, optical flow, and so on) will be swapped in later, so the input is limited to externally supplied numbers.

## 2. Target modules

- Implementation: `src/comfyui_support_tools/shared/burst_fusion.py`
- Tests: `tests/test_burst_fusion.py`

## 3. Data types

| Type | Role |
| --- | --- |
| `FrameEvidence` | Immutable holder of one frame's pixel grid, per-pixel confidence (0 to 1), translation `(shift_x, shift_y)`, frame weight `weight` (0 or more), and `frame_index` |
| `FusedObservation` | Immutable holder of the fused pixel values `values` in reference coordinates, the per-pixel total evidence `evidence` (observation accumulation map), and `source_frame_indices` |

## 4. Fusion rules

1. A translation means: for reference coordinate `p`, the frame is observed at `p + shift`.
2. A frame contributes no evidence to a pixel whose source coordinate lies outside its grid.
3. Fractional translations use bilinear interpolation for both value and confidence.
4. Per-pixel weight is `confidence x frame weight`. Observations with weight 0 are not counted.
5. The fused value is the weighted mean `sum(w * v) / sum(w)`. A pixel with zero total evidence gets value 0 and `evidence` 0.
6. Pixels suspected of wrong alignment are excluded from fusion by lowering their confidence to 0 (confidence suppression).

## 5. Input validation (ValueError)

- Empty frame sequence or empty grid.
- Grid sizes that differ between frames.
- Duplicate, negative, or non-integer `frame_index`.
- Confidence outside 0 to 1.
- Negative frame weight, or non-finite translation or weight.
- `values` and `confidence` with different sizes.

## 6. Reproducibility

The functions are pure: they use no random numbers or external state. The same input yields the same result, and accumulation follows input order.

## 7. Out of scope for stage 1 (handled later)

- Image loading, automatic frame quality scoring, and translation estimation (global and local alignment).
- Occlusion and non-rigid deformation detection, ghosting detection, and fallback to single-frame output.
- Multi-frame super-resolution (SR), and keeping original, fused, and SR-enhanced evidence as separate provenance.
- Generator interface integration for #65 (shape and appearance reprojection) and #81 (Best-of-N).

## 8. Tests

Run `/usr/bin/python3.12 -m unittest tests/test_burst_fusion.py -v`. The tests cover zero-shift fusion, weight normalization, zero-weight exclusion, low-confidence suppression, integer and sub-pixel shifts, rejection of empty input, shape mismatch, duplicate IDs, and invalid values, plus determinism and immutability.
