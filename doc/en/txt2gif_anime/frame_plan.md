# Frame plan (pure logic)

[日本語](../../txt2gif_anime/frame_plan.md)

## Summary

This is pure logic that decides, from a target loop length, fps, and loop mode, the number of still frames to generate, the playback order, and each frame's delay (an integer in units of 1/100 second). It calls no generation model and writes no GIF, and the same input always returns the same plan. The implementation is `shared/gif_anime/frame_plan.py`.

## Input: GifPlanRequest

| Field | Type | Default | Range and meaning |
| --- | --- | --- | --- |
| `duration_seconds` | float | none | 0.5 to 10.0 inclusive. Target loop length in seconds |
| `fps` | int | none | 1 to 25 inclusive. Displayed frames per second |
| `loop_mode` | str | `true_cycle` | `true_cycle` or `ping_pong` |
| `gif_loop_count` | int | 0 | 0 to 65535 inclusive. 0 means endless loop |

Wrong types, out-of-range values, and unknown loop modes raise `ValueError`.

## Output: GifFramePlan

| Field | Meaning |
| --- | --- |
| `fps` | Target frame rate |
| `loop_mode` | Loop mode |
| `base_frame_count` | Number of still frames that must be generated |
| `frame_indices` | Generated frame numbers in playback order |
| `frame_delays_cs` | Delay of each frame in playback order (integer, 1/100 second) |
| `gif_loop_count` | GIF loop count |

Properties: `display_frame_count` (displayed frames) and `loop_length_cs` (loop length in 1/100 second).

## Calculation rules

1. The displayed frame count `L` is `target length × fps` rounded half up. `L` must be between 2 and 96 inclusive.
2. `true_cycle` generates `L` frames and plays `0 .. L-1`.
3. `ping_pong` is a back-and-forth that shares its end frames. It generates `k = round(L / 2) + 1` frames and plays `0 .. k-1` followed by `k-2 .. 1`. The displayed count is `2k - 2`, which is always even, so the loop length can differ from the target by about one frame.
4. Delays: `total = round(T × 100 / fps)` centiseconds, where `T` is the displayed count. Each frame's delay is the difference of boundaries `floor(i × total / T + 0.5)`. The delays always sum to `total`, so no error accumulates.
5. The fps upper bound of 25 keeps each delay at 4 centiseconds or more, avoiding values that browsers treat as a minimum delay.

## Examples

- 1.0 s at 12 fps, `true_cycle`: 12 frames, every delay 8 or 9 centiseconds, total 100.
- 0.5 s at 7 fps, `true_cycle`: 4 frames, delays `(14, 15, 14, 14)`, total 57.
- 1.0 s at 8 fps, `ping_pong`: 5 generated frames, playback `0,1,2,3,4,3,2,1`.

## Out of scope

- Generation model calls, canonical still, motion planning, backend selection.
- GIF palette, dither, and writing; preview; candidate evaluation.
- Keyframe cycle and crossfade loop construction (they need backends and evaluators, so they come later).
- UI, Job Queue, and Workflow Preset integration.

## Related

- Parent page: [Txt2GIF Anime](README.md)
- Tests: `tests/test_gif_anime_frame_plan.py`
