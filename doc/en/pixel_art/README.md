# Pixel Art Creator Shared Core (pure logic)

[日本語](../../pixel_art/README.md)

## Summary

This provides only the deterministic pure logic of the shared foundation for Pixel Art Creator (Issue #377): grid determination (mapping to target cells and reducing each cell to one representative color), palette-limit quantization, size validation, and a conversion plan expressed as data (stage 2), and validation and adoption of candidates (stage 3). Model calls, UI, Application wiring, preview, and export are handled by later issues. Pillow loading and conversion live in a thin adapter; the core takes only pixel arrays as input.

## Scope

| Item | Status in this PR |
| --- | --- |
| `PixelGrid` (immutable RGBA grid) | Implemented (`shared/pixel_art_core.py`) |
| Size validation (8-256, custom WxH allowed within range) | Implemented |
| Grid determination and reduction (cell representative color) | Implemented |
| Palette-limit quantization (median cut) | Implemented |
| Pillow load/convert adapter | Implemented (`shared/pixel_art_image_io.py`) |
| Conversion plan (target size and palette limit as data) and its application | Implemented (`shared/pixel_art_plan.py`, stage 2) |
| Candidate validation and adoption (selecting a candidate that meets the plan) | Implemented (`shared/pixel_art_candidate.py`, stage 3) |
| Nearest-neighbor preview scaling (1x to 32x) | Out of scope (later) |
| Generation model calls (#372/#373) | Out of scope |
| UI, Application wiring, preview, export | Out of scope |
| monochrome, custom palette, palette import/export | Out of scope (later) |
| Evaluator (silhouette, clusters, etc.) | Out of scope (later) |

## Sizes

- Standard presets: 256, 192, 128, 96, 64, 32, 16, 8 (`SIZE_PRESETS`).
- Each side is an integer from 8 to 256; non-preset WxH values are accepted when within range.
- Input images may be any size. The target range is validated only for the reduction target.

## Grid determination

- An axis of length `source` is mapped to `target` cells. Cell `i` covers `[floor(i×source/target), floor((i+1)×source/target))`.
- When the target is larger than the source, empty ranges are widened to one pixel, so a source pixel is shared by several cells (nearest-neighbour style enlargement).
- Each cell picks one representative color.
  - Transparent pixels (alpha 0) count as one color regardless of RGB.
  - On a tie, the color that appears first inside the cell wins, so the result depends only on the input.

## Palette limit

- `max_colors` is `None` (no limit) or an integer from 1 to 256.
- Count RGB occurrences of opaque pixels (alpha ≠ 0). If the count is within the limit, return the input as is.
- Otherwise build representative colors by median cut:
  1. Put all colors in one box.
  2. Until the limit is reached, pick the box with the widest channel span, sort it by that channel, and split it at the occurrence-weighted median.
  3. Use the occurrence-weighted average of each box as a representative color, dropping duplicates.
- Replace each pixel with the nearest representative color (squared RGB distance; the first wins on ties). Alpha is kept.
- Transparent pixels are not counted and are left unchanged.

## Conversion plan (stage 2)

- `ConversionPlan`: an immutable record of the target width, height, and palette limit (`max_colors`; `None` means no limit). It is validated on creation with `validate_grid_size` and `validate_palette_limit`.
- `build_conversion_plan(width, height, max_colors=None)`: builds a validated plan. Out-of-range values raise `ValueError`.
- `apply_conversion_plan(grid, plan)`: applies the steps in this order (`PLAN_STEPS`).
  1. Reduce to the target size with `downsample_grid`.
  2. Bring the opaque colors of the reduced cells within the limit with `limit_palette`.
- Colors are counted on the reduced cells, not on the source image. Transparent pixels are not counted and are kept as they are.
- A plan holds no image or pixels. The same input and plan always give the same result. The input `PixelGrid` is never modified.
- The target size must be in the range 8-256 (follows the validation in `downsample_grid`).

## Candidate validation and adoption (stage 3)

- Pure logic that decides which candidates (a list of `PixelGrid`, for example generated or converted results) meet a conversion plan (`shared/pixel_art_candidate.py`).
- `validate_candidate(grid, plan)`: checks whether the candidate's width and height match the plan and whether the number of distinct opaque colors is within the limit. Returns `CandidateCheck` (`size_ok`, `palette_ok`, `color_count`; `conforms` is true when both hold). The candidate is not changed. Transparent pixels (alpha 0) are not counted as colors.
- `select_candidate(candidates, plan)`: returns the index of the first candidate in input order that `conforms`, or `None` if none does.
- `adopt_candidate(candidates, plan)`: returns the first conforming candidate as is. If none conforms, it returns `apply_conversion_plan` applied to the first candidate. Empty input raises `ValueError`.
- Selection depends only on input order; no randomness or time. The input `PixelGrid` is never modified.
- Alpha quality (handling of semi-transparent pixels) and structure estimation from images (grid detection) are out of scope for stage 3.

## Determinism and side effects

- The same input always gives the same output. No randomness, time, or dict insertion order affects the result.
- The input `PixelGrid` is never modified (it is immutable).

## Tests

- `tests/test_pixel_art_core.py`: size validation, cell bounds, reduction majority/tie/transparency, palette limit, determinism.
- `tests/test_pixel_art_plan.py`: plan creation and validation, immutability, output size, color limit and transparency after application, determinism.
- `tests/test_pixel_art_candidate.py`: candidate size and color checks, selection of the first conforming candidate, adoption with fallback conversion, empty input, determinism.
- `tests/test_pixel_art_image_io.py`: Pillow round trip and file loading.

## Follow-up issues

- #372 Text to Pixel Art, #373 Image to Pixel Art, and #374 Pixel Retouch will share this pure core.
- Of the parent Issue #377 Required and Acceptance items, these remain open:
  - UI and Application wiring (integration of the three entry points).
  - Generation model calls (the generation backend for #372 Text to Pixel Art).
  - Nearest preview (integer scaling at 1x, 4x, 8x, 16x, and 32x).
  - Transparent PNG output, metadata, and export.
  - monochrome, custom palette, and palette import/export.
  - Evaluator (silhouette, cluster coherence, etc.).
