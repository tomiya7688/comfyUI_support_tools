# MMD Camera Director Pure Logic (Stage 1)

[日本語](../../camera_director/README.md)

## Summary

As Stage 1 of MMD Camera Director (Issue #380), this provides pure logic that takes only numeric data as input. It covers splitting per-frame motion strength into sections, and deciding one framing for a section from its strength, subject count, key flag, and a camera style. VMD export, music analysis, real model rendering and verification, and the DanceStyleCam adapter belong to later stages. They are not confirmed in this stage.

Stage 2 adds pure calculations for camera distance, frame-fit checks, and time allocation in seconds, using only numbers (see below).

## Scope

| Item | Status in this stage |
| --- | --- |
| Section split (`split_sections`) | Implemented (`shared/camera_director_core.py`) |
| Framing decision (`decide_framing`) | Implemented (same module) |
| Camera style names and base framing mapping | Implemented (9 styles) |
| VMD export | Out of scope (later stage) |
| Music analysis and beat detection | Out of scope (later stage; the caller passes the key flag as a number) |
| Rendering and preview on a real model | Out of scope (later stage; not confirmed) |
| DanceStyleCam adapter, visibility/clipping check, section reroll | Out of scope (later stages) |

## Section split

- Inputs are a non-negative numeric sequence per frame (for example, motion strength), a minimum length, a maximum length, and a change threshold.
- A boundary candidate at position `i` is scored by the absolute difference of the means of the left and right windows, each of the minimum length.
- Only candidates at or above the threshold that are the maximum within ±minimum length are kept (ties go to the earlier position). Candidates with no change are never kept.
- In descending order of change, a candidate is accepted only if its distance to the neighboring boundaries is at least the minimum length.
- A section longer than the maximum is split evenly into the required number of pieces. The maximum must be at least twice the minimum so that every section satisfies the minimum.
- If the whole input is shorter than the minimum, it becomes one section. The same input always gives the same result.

## Framing decision

- Inputs are a camera style name, section strength (0 to 1), subject count (1 or more), and a key-section flag.
- Rules are applied in this order:
  1. `stage-fixed` is always `wide_stage`.
  2. Three or more subjects give `group`.
  3. Key sections move closer. Wide styles give `full_body`; two or more subjects give `medium`; a single subject at strength 0.8 or more gives `face`; otherwise `close_up`.
  4. For a non-key section whose base is `close_up`, use `medium` when there are two or more subjects or the strength is below 0.3.
  5. Otherwise return the base framing.
- Framing kinds are `full_body`, `medium`, `close_up`, `face`, `group`, and `wide_stage`.

## Stage 2: Camera Distance, Frame Fit, and Time Allocation (Pure Calculation)

- The scope is only the deterministic calculations in `shared/camera_director_geometry.py`. VMD export, music analysis, and checks on a real model are not included.
- The visible height (`visible_height`) is `2 × distance × tan(vertical FOV in degrees / 2)`.
- The per-framing coefficients (`FRAMING_COVERAGE`) are the ratio of visible height to subject height, and are design values (full_body 1.2, medium 0.7, close_up 0.4, face 0.2, group 1.5, wide_stage 2.5). Their validity on real models is not confirmed.
- `camera_distance_for_framing` inverts the coefficient to get the distance that gives the framing's visible height. `plan_section_distances` applies it per section, matching the framing list.
- `framing_fits` checks whether the visible height at a given distance is at least the required height. It detects a camera that is too close and pushes the subject out of frame. A camera that is too far is not rejected, so the framing size is not verified.
- `allocate_section_timing` converts frame-based sections to seconds using fps and attaches each section's length. It requires sections to cover 0 to the total length without gaps or overlaps, and raises `ValueError` otherwise.

## Tests

- `tests/test_camera_director_core.py`: section coverage, minimum and maximum length, step detection, determinism, empty input, invalid arguments, and framing rules for each style.
- `tests/test_camera_director_geometry.py`: visible height, per-framing camera distance, frame fit, time allocation in seconds, per-section distances, and invalid arguments.

## Later stages

- Stage 3: VMD export and connection of music analysis inputs.
- Stage 4: checks of frame retention and clipping on a real model, section reroll, and preview.
- None of these is confirmed in this stage.
