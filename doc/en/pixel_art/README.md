# Pixel Art Creator Shared Core (pure logic)

[日本語](../../pixel_art/README.md)

## Summary

This provides only the deterministic pure logic of the shared foundation for Pixel Art Creator (Issue #377): grid determination (mapping to target cells and reducing each cell to one representative color), palette-limit quantization, and size validation. Model calls, UI, Application wiring, preview, and export are handled by later issues. Pillow loading and conversion live in a thin adapter; the core takes only pixel arrays as input.

## Scope

| Item | Status in this PR |
| --- | --- |
| `PixelGrid` (immutable RGBA grid) | Implemented (`shared/pixel_art_core.py`) |
| Size validation (8-256, custom WxH allowed within range) | Implemented |
| Grid determination and reduction (cell representative color) | Implemented |
| Palette-limit quantization (median cut) | Implemented |
| Pillow load/convert adapter | Implemented (`shared/pixel_art_image_io.py`) |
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

## Determinism and side effects

- The same input always gives the same output. No randomness, time, or dict insertion order affects the result.
- The input `PixelGrid` is never modified (it is immutable).

## Pixel Retouch pure logic (#374 stage 1)

As the first stage of Pixel Retouch / Cleanup (Issue #374), `shared/pixel_retouch_core.py` provides deterministic pure logic. UI, Application wiring, and generation of auto-repair candidates are handled later.

- `apply_pixel_edits(grid, edits)`: returns a new grid with only the specified pixels replaced at 1px granularity. Out-of-range or duplicate coordinates and invalid pixels raise errors.
- `snap_to_palette(grid, palette)`: moves the RGB of opaque pixels to the nearest palette color (squared RGB distance; ties go to the first color). Alpha and transparent pixels are unchanged.
- `find_isolated_pixels(grid)`: returns, in row-major order, the coordinates of opaque pixels with no 4-neighbor of the same RGBA. Nothing is deleted; the result is only used to present candidates.

The input grid is not modified. The same input always gives the same result. Tests are in `tests/test_pixel_retouch_core.py`.

## Tests

- `tests/test_pixel_art_core.py`: size validation, cell bounds, reduction majority/tie/transparency, palette limit, determinism.
- `tests/test_pixel_art_image_io.py`: Pillow round trip and file loading.
- `tests/test_pixel_retouch_core.py`: 1px edits, palette snap, isolated pixel detection, input immutability, determinism.

## Follow-up issues

- #372 Text to Pixel Art, #373 Image to Pixel Art, and #374 Pixel Retouch will share this pure core.
- Of the parent Issue #377 Required and Acceptance items, Application wiring, integration of the three entry points, nearest preview, and transparent PNG output remain open.
