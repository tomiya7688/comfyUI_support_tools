# Shape Reconstruction Shared Core (pure logic)

[日本語](../../shape_reconstruction/README.md)

## Summary

This is the first stage of the Shape Reconstruction mode (Issue #269), which estimates hidden shapes from low-opacity or opaque images and applies pseudo-coloring. It provides only deterministic pure logic. The input is a region mask (a grid of booleans). Image reading and writing, inference, and GUI are out of scope. Hole detection, closed-outline checks, and candidate generation by hole filling are implemented as functions that always return the same result for the same input.

## Scope

| Item | Handling in this stage |
| --- | --- |
| `MaskGrid` (immutable boolean grid) | Implemented (`shared/shape_reconstruction_core.py`) |
| Hole detection (`find_holes`) | Implemented |
| Closed outer outline check (`is_closed_outline`) | Implemented |
| Hole filling (`fill_holes`) and candidate build (`build_reconstruction_candidate`) | Implemented |
| Image read/write and mask creation | Out of scope (later) |
| Inference (generative model call for hidden shapes) | Out of scope (later) |
| Pseudo-coloring, GUI, Application conversion | Out of scope (later) |

## Coordinates and connectivity

- Coordinates are `(x, y)`, where `x` is the column and `y` is the row. The row-major index is `y × width + x`.
- Foreground (`True`) is grouped with 8-connectivity and background (`False`) with 4-connectivity. This pairing defines hole boundaries uniquely.
- Cells in each component are sorted in scan order (row-major), and components are ordered by their first cell in scan order. This keeps results deterministic.

## Data types

| Type | Content |
| --- | --- |
| `MaskGrid` | Immutable data holding width, height, and a row-major boolean cell sequence. Dimensions, cell count, and types are validated on creation |
| `HoleRegion` | A sequence of `(x, y)` coordinates belonging to a hole |
| `ReconstructionCandidate` | The hole-filled mask (`mask`), the detected holes (`holes`), and whether the outer outline is closed (`closed_outline`) |

## Rules

- **Hole**: a 4-connected background component that does not touch the image border. An empty mask or a fully foreground image has no holes.
- **Closed outline**: true when the foreground is non-empty, forms exactly one 8-connected component, and does not touch the image border. A shape cut off at the edge is not considered closed.

## Verification

- `tests/test_shape_reconstruction_core.py` checks hole detection (ring, open C-shape, multiple holes, scan order), empty and full masks, closed-outline checks, non-mutation during filling, determinism for the same input, immutability, and input validation.

## Later work

- Mask creation from image opacity and connection of pseudo-coloring to the inputs are handled in later stages.
- Inference of hidden shapes with a generative model will be implemented in a separate stage that takes this core's candidates as input.
