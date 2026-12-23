# Touka Interactive Guidance Hints (Stage 1: pure logic)

[日本語](../../touka/guidance_hints.md)

## Summary

This is the first stage of the Touka Interactive Guidance (Issue #344). It validates point, line, and category hints, keeps them as immutable data, and provides a pure function that builds a per-pixel weighted guide array from them. It contains no GUI, no image reading or writing, and no model inference. Hints are not hard truth; they are weighted priors for later stages.

## Scope

| Item | Treatment in this stage |
| --- | --- |
| Point hints (surface, hidden object, background, edge) | Implemented (`PointHint`) |
| Line hints (surface, hidden region, exclude, contour; rasterized with Bresenham) | Implemented (`LineHint`) |
| Category hint (provisional allowed names) | Implemented (`CategoryHint`; passed through to the guide as a name only) |
| Per-pixel guide array from hints | Implemented (`build_guidance_map`, `GuidanceMap`) |
| Color sample points, Semantic hints (known material, color range, symmetry, etc.) | Out of scope (later) |
| Integration into Observation Analyzer, candidate generation, and candidate scoring | Out of scope (later) |
| Contradiction detection (warning when hints and observations disagree) | Out of scope (later) |
| GUI (point and scribble input, Undo, category selection, low-confidence suggestion) | Out of scope (later) |
| Hint history and benchmark comparison | Out of scope (later) |

Implementation: `src/comfyui_support_tools/shared/touka_guidance_hints.py`. Tests: `tests/test_touka_guidance_hints.py`.

## Data contract

- `PointHint(x, y, kind, weight=1.0)`: coordinates of one pixel. `kind` is one of `surface` / `hidden` / `background` / `edge`.
- `LineHint(points, kind, weight=1.0)`: a list of `(x, y)` points (at least one). Adjacent points are joined by an integer line. `kind` is one of `surface` / `hidden` / `exclude` / `contour`.
- `CategoryHint(name)`: one of `clothing` / `hair` / `face` / `body` / `accessory` / `object` / `other` (provisional).
- `GuidanceHints(points, lines, category)`: an immutable bundle of the above.
- `weight` is a number greater than 0 and at most 1. NaN, infinity, and bool are rejected.
- All fields are frozen after construction.

## Guide array

`build_guidance_map(width, height, hints)` returns a `GuidanceMap`. Each channel is a row-major `tuple[float, ...]` (length width × height) with values from 0 to 1.

| Kind | Output channel |
| --- | --- |
| Point: surface / hidden | object |
| Point: background | background |
| Point: edge | contour |
| Line: surface / hidden | object |
| Line: exclude | background |
| Line: contour | contour |

- When several hints touch the same pixel, each channel keeps the maximum weight. Because the combination is a maximum, the order of hints does not change the result.
- Pixels not touched by any hint are 0. If all hints are empty, every pixel is 0, which matches the fully automatic input condition.
- Contradictions such as object and background on the same pixel are not detected in this stage; both values are kept. Contradiction detection is handled later.

## Validation

- Coordinates outside `0 <= x < width` and `0 <= y < height` are rejected with `ValueError`. All hint coordinates are checked before drawing, so a partially drawn result is never returned.
- Kind, category name, weight, and coordinate types are validated at construction (`__post_init__`).

## Determinism and side effects

- The same image size and the same hints always produce the same `GuidanceMap`. The result does not depend on random numbers, time, or external state.
- Input hints are not modified. Images, files, and models are not touched.

## Tests

`tests/test_touka_guidance_hints.py` checks that:

- Out-of-range point and line points are rejected.
- The same input gives the same result.
- Changing the order of hints does not change the result.
- Empty hints give an all-zero guide.
- Each kind is drawn on the correct channel.
- A line connects pixels between adjacent points.
- Invalid kinds, weights (including NaN), empty lines, bool coordinates, and unknown categories are rejected.
- Hints and guides cannot be changed after construction.

## Follow-up

- Integration into Observation Analyzer and candidate generation, and evaluation of how candidate ranking and shape change (Issue #344 Acceptance).
- Contradiction detection, low-confidence hint suggestion, and GUI input.
- Related: #14 Touka basic inference, #65 Shape/Appearance refinement, #81 Multi-Method Ensemble, #16 Auto compute / confidence.
