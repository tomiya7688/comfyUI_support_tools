# Touka Capture Assistant Stage 1 (pure logic)

[日本語](../../capture_assistant/README.md)

## Summary

As stage 1 of the Touka Capture Assistant (Issue #345), this provides pure logic for checking capture conditions, scoring quality, and choosing a generator route. It does not depend on the camera, file I/O, or the GUI. Given a CaptureSet (frames with exposure, polarization, and provenance records), it checks frame count, blur, highlight/shadow coverage by exposure brackets, viewpoint spread, and polarization angles. It then routes to burst, polarization, or single-image input with fallback reasons. Real camera capture, RAW/DNG loading, the GUI, and connection to Touka itself are later stages.

## Scope

| Item | Stage 1 handling |
| --- | --- |
| CaptureSet schema (frames, exposure, polarization, timestamps, motion, quality) | Implemented (`shared/capture_assistant_core.py`) |
| Burst import (timestamp order, minimum frame count) | Implemented (`import_capture_set`) |
| Exposure metadata and highlight/shadow coverage | Implemented (`summarize_exposure`) |
| RAW/DNG optional path | Only the source kind (`source_kind`) and separate provenance. RAW loading is later |
| Quality scoring | Implemented (simple per-frame score and issue codes) |
| Polarization optional metadata/input | Angle recording, validation, and input assembly for the dedicated route. Polarization hardware control is later |
| Compatible generator routing | Implemented (`choose_generator_route`, with fallback reasons) |
| Single-image fallback | Implemented (`build_single_image_set`) |
| Privacy/local-only default | Implemented (default `local_only=True`, `ensure_remote_transfer_allowed`) |
| Real camera capture, GUI, connection to Touka | Out of scope (later). Not verified |

## CaptureSet

- `CaptureSet` is an immutable record of `capture_id`, `mode`, `frames` in timestamp order, and `local_only`.
- Modes are `single`, `burst`, `exposure_bracket`, `polarization`, and `lighting`. RAW is not a mode; it is a frame source kind (`rgb` or `raw`).
- Frames are `FrameObservation` values with no pixel data. Sharpness, clipping and dark ratios, motion, exposure, and polarization angle are values computed by an external preprocessing step.
- A set has 1 to 64 frames. A single-image set has exactly one frame.

## Assessment (`assess_capture`)

| Issue code | Meaning |
| --- | --- |
| `blur` | A frame has sharpness below 0.2 |
| `too_few_frames` | Fewer sharp frames than the mode minimum (burst 3, bracket 2, polarization 3 angles) |
| `exposure_clipping` | A clipped frame is not covered by a darker exposure |
| `dark_region` | A dark frame is not covered by a brighter exposure |
| `viewpoint_difference_insufficient` | Burst maximum pairwise motion is below 2.0 px |
| `missing_exposure_metadata` | A bracket frame lacks exposure metadata |
| `polarization_angles_insufficient` | Fewer than 3 distinct polarization angles |

- Clipping (ratio > 0.05) and darkness (ratio > 0.5) are covered only by frames at a different exposure. Same-exposure bursts do not cover them.
- The quality score is `sharpness × (1 − clipped) × (1 − 0.5 × dark)`, clamped to 0–1. It is a simple heuristic, not an absolute image-quality measure.

## Generator fallback

1. Use `polarization` when polarization input (3 or more angles) exists; otherwise fall back to `burst` (`polarization_unavailable`).
2. If there is no burst (3 or more frames), fall back to `single_image` (`burst_unavailable`).
3. If no RAW exists, fall back to RGB (`raw_unavailable`).

`build_generator_inputs` passes only frames of the chosen source kind. RGB and RAW are never mixed and are handled as separate inputs. The polarization route sorts by angle; other routes sort by timestamp. `single_image` uses only the first frame.

## Impact on existing features

- Only a new module is added. Existing Touka inputs, generator paths, and settings are untouched. Without the Capture Assistant, behavior is unchanged.

## Remote transfer

- A CaptureSet with the default `local_only=True` is refused with `PermissionError` when remote transfer is requested. Remote transfer is allowed only when `local_only=False` is set explicitly.

## Tests

- `tests/test_capture_assistant_core.py`: exposure value, frame and set validation, coverage judgement, issue codes, fallback order, per-source input separation, local_only refusal.

## Later stages

- Real camera and burst capture import, RAW/DNG loading adapter, polarization capture control, lighting-variation import.
- Connection to Touka generators and GUI capture guidance.
- Hardware and capture operation are not verified.
