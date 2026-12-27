# Pixel Sprite Animation / Sheet Creator Layout Plan (Stage 1)

[日本語](../../pixel_art/sprite_sheet.md)

## Summary

As stage 1 of Issue #382, this provides pure functions and data types that deterministically compute the cell coordinate list of a sprite sheet from direction count (4 or 8), action kind, frame count, and cell size. Image generation, loading, export, and GUI are out of scope. Validation reuses the existing `pixel_art_core.validate_grid_size`.

## Scope

| Item | Status in this stage |
| --- | --- |
| Direction count validation (4 or 8) | Implemented |
| Action kind validation (fixed set, no duplicates) | Implemented |
| Frame count validation (1 to 32) | Implemented |
| Cell size validation (8 to 256, reuses the existing function) | Implemented |
| Cell coordinate list and sheet size computation | Implemented |
| Image generation, frame drawing, sheet export | Out of scope (later) |
| GUI and Application wiring | Out of scope (later) |

## Data types and functions

The implementation is in `src/comfyui_support_tools/shared/sprite_sheet_layout.py`.

- `SpriteSheetSpec`: immutable spec holding direction count, action list, frame count, and cell width and height. Validated at construction.
- `SpriteSheetLayout`: immutable result holding the sheet width and height and a row-major list of `SpriteCell`.
- `SpriteCell`: immutable cell holding direction, action, frame index, top-left coordinates `(x, y)`, width, and height.
- `compute_sprite_sheet_layout(spec)`: deterministically computes the result from the spec.

## Directions and actions

- Directions are 4 or 8. The canonical order is:
  - 4 directions: `down`, `left`, `right`, `up`
  - 8 directions: `down`, `down_left`, `left`, `up_left`, `up`, `up_right`, `right`, `down_right`
- Action kinds come from the fixed set `idle`, `walk`, `run`, `attack`, `hurt`, `death`.
  - Choosing this set is a stage-1 decision. It may be extended later as needed.
  - The specified order sets the row order. Duplicate actions are rejected.

## Layout rules

- Rows are ordered by "action order × canonical direction order". Each row corresponds to one (action, direction) pair.
- Columns within a row follow the frame index.
- The top-left coordinate of the cell for (action a, direction d, frame f) is `x = f × cell_width` and `y = row index × cell_height`.
- The sheet width is `frame_count × cell_width` and the height is `row count × cell_height`, where the row count is action count × direction count.

## Determinism and side effects

- The same spec always returns the same result. The result does not depend on random numbers, time, or I/O.
- The input spec is not modified.

## Tests

- `tests/test_sprite_sheet_layout.py`: validation of direction count, action kind, frame count, and cell size; 4- and 8-direction layouts; cell non-overlap and full coverage; determinism; action order.

## Later work

- Frame image generation and placement, sheet image export, and GUI integration are handled in later Issues.
