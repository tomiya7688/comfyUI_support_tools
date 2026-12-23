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
| Text to Pixel Art stage-1 plan (size choice, strategy name, palette choice, applying reduction; `shared/pixel_art_plan.py`) | Implemented (#372 stage 1) |
| Generation model calls (#372 stage 2 onward) | Out of scope |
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

## Text to Pixel Art stage-1 plan (#372)

`shared/pixel_art_plan.py` decides the conversion plan as pure logic, without calling a generation model.

- `select_size_preset(size)`: checks that a side is one of `SIZE_PRESETS` (256 to 8). Values outside the presets are rejected.
- `strategy_for_size(size)`: returns the strategy name for each size band. 256/192/128 map to `illustration`, 96/64 to `character`, 32 to `rpg_sprite`, 16 to `tiny_icon`, and 8 to `symbol`. Generation and evaluation in stage 2 onward branch on this name.
- `resolve_palette_limit(palette)`: converts a palette choice to a color limit. Accepts `auto` (no limit), `32`, `16`, `8`, and `4`. `monochrome` and custom palettes are not supported.
- `build_plan(size, palette="auto")`: gathers the above into an immutable `PixelArtPlan` (width, height, strategy, palette, max_colors).
- `apply_plan(plan, grid)`: reduces to the target size with the existing `downsample_grid`, then limits colors with `limit_palette`. Size validation and quantization reuse the existing functions and are not reimplemented.

Transparent background, Best-of-N, evaluator, preview and export, and generation model calls are out of scope for stage 1.

## Determinism and side effects

- The same input always gives the same output. No randomness, time, or dict insertion order affects the result.
- The input `PixelGrid` is never modified (it is immutable).

## Tests

- `tests/test_pixel_art_core.py`: size validation, cell bounds, reduction majority/tie/transparency, palette limit, determinism.
- `tests/test_pixel_art_image_io.py`: Pillow round trip and file loading.
- `tests/test_pixel_art_plan.py`: accepting standard sizes, strategy per size band, palette choice conversion, applying a plan (reduction and color limit), determinism.

## Follow-up issues

- #372 Text to Pixel Art, #373 Image to Pixel Art, and #374 Pixel Retouch will share this pure core.
- Of the parent Issue #377 Required and Acceptance items, Application wiring, integration of the three entry points, nearest preview, and transparent PNG output remain open.
