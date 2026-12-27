# Pixel Retouch Pure Logic (1px edits, palette reduction)

[日本語](../../pixel_art/pixel_retouch.md)

## Summary

As the first stage of Issue #374 ("Retouch existing pixel art by palette, outline, and 1px units"), this provides pure functions and immutable data types for an existing pixel-art grid. The scope is 1px replacement (`PixelEdit` and `apply_pixel_edits`), the list of opaque colors (`list_palette`), palette reduction (`reduce_palette`), and mapping to a given palette (`apply_palette`). Image read/write, GUI, and model inference are not included. The foundation is `shared/pixel_art_core.py` (`PixelGrid`, the color-limit `limit_palette`, and size validation), which this module reuses. Existing files are not changed.

## Scope

| Item | Status in this stage |
| --- | --- |
| `PixelEdit` (single-pixel replacement instruction, immutable) | Implemented (`shared/pixel_retouch_core.py`) |
| 1px replacement (apply several coordinates at once) | Implemented |
| List of opaque colors (ordered by count) | Implemented |
| Palette reduction (color limit, reusing `limit_palette`) | Implemented |
| Mapping to a given palette (nearest color, alpha kept) | Implemented |
| Outline correction | Out of scope (later stage) |
| Image read/write, GUI, model inference | Out of scope |

## PixelEdit

- `x` and `y` are integers of 0 or more (bool is rejected).
- `color` is RGBA with four channels, each 0–255. A list is normalized to a tuple.
- It cannot be changed after creation. Whether it fits inside the grid is checked by `apply_pixel_edits`.

## 1px replacement (apply_pixel_edits)

- Replaces only the specified pixels and returns a new `PixelGrid`. The input is not changed.
- An empty edit list returns a grid with the same content.
- Rejected cases:
  - Coordinates outside the grid.
  - Duplicate coordinates (which edit should win would be ambiguous).
  - Elements that are not `PixelEdit` (`TypeError`).

## List of opaque colors (list_palette)

- Counts the RGB of pixels whose alpha is not 0.
- Sorts by count in descending order; ties are sorted by RGB in ascending order, so the result depends only on the input.
- Returns an empty tuple when there are no opaque pixels. Same RGB with different alpha is counted as one color.

## Palette reduction (reduce_palette / apply_palette)

- `reduce_palette(grid, max_colors)` delegates directly to `pixel_art_core.limit_palette`. `None` means no limit; otherwise an integer from 1 to 256.
- `apply_palette(grid, palette)` maps opaque pixels to the given RGB colors.
  - Each pixel is replaced with the nearest palette color by squared RGB distance. On a tie, the earlier color in the given order is chosen.
  - Alpha is kept. Transparent pixels (alpha 0) are left as they are.
  - An empty palette, or a color that is not three channels of 0–255, raises `ValueError`.

## Determinism and side effects

- The same input always gives the same output. No random numbers or time are used.
- All functions leave the input `PixelGrid` unchanged (immutable).

## Tests

- `tests/test_pixel_retouch_core.py`: replacement correctness with no side effects; rejection of out-of-range coordinates, duplicates, and wrong types; list order and transparency handling; reduction limit and alpha preservation; nearest-color mapping, tie-breaking, and rejection of an empty palette.

## Later

- Outline correction and the Pixel Retouch entry point (GUI and Application wiring) are handled in later stages.
- For the parent shared core, see [Pixel Art Creator Shared Core](README.md).
