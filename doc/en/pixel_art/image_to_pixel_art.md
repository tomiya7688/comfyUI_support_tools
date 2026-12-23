# Image to Pixel Art Reduction (pure logic)

[日本語](../../pixel_art/image_to_pixel_art.md)

## Summary

As the first stage of Image to Pixel Art (Issue #373), this provides pure logic that deterministically reduces an input pixel grid to a target size (8 to 256). There are two methods: alpha-weighted block average (`average`) and the existing representative-color (majority) reduction (`majority`). Image loading, inference, and GUI are not included. It reuses the size validation and cell-bound assignment in `shared/pixel_art_core.py`. Existing files are not modified.

## Scope

| Item | Status in stage 1 |
| --- | --- |
| `ReductionSpec` (immutable target size and method) | Implemented (`shared/pixel_art_block_reduce.py`) |
| Size validation (integers 8 to 256) | Reuses the existing `validate_grid_size` |
| Block average (alpha-weighted) | Implemented |
| Representative-color majority reduction | Calls the existing `downsample_grid` |
| Image loading, inference, GUI, Application wiring | Out of scope (later) |
| Structure-preserving outline/edge evaluation | Out of scope (later) |

## Reduction methods

- Cell bounds follow the same rule as `compute_cell_bounds`. Cell `i` covers `[floor(i×source/target), floor((i+1)×source/target))`.
- `average`: pixels in each cell are averaged with alpha weights.
  - RGB is `Σ(c×α) / Σα`, computed with rounded integer division.
  - Alpha is `Σα / n`, rounded.
  - If the alpha sum is 0, the result is `(0,0,0,0)`. If the rounded average alpha is 0, the result is also transparent.
  - The RGB of transparent pixels does not contribute to the color.
- `majority`: returns the result of `downsample_grid` unchanged.

## Sizes

- Each side of the target is an integer from 8 to 256. `bool`, floats, and out-of-range values raise `ValueError`.
- The input grid has no size limit. A target larger than the input is enlarged in a nearest-neighbor manner.

## Determinism and side effects

- The same input and specification always produce the same result. Only integer arithmetic is used, with no dependence on random numbers or time.
- The input `PixelGrid` is not modified (immutable).

## Tests

- `tests/test_pixel_art_block_reduce.py`: specification validation, opaque block average, transparent-pixel handling, all-transparent blocks, cell-to-target correspondence, delegation for `majority`, determinism, and input immutability.

## Follow-up

- Structure-preserving evaluation (outline and edge retention) and the Pixel Art Creator UI, preview, and export are handled by later issues.
