# Joint series post-processing (pure logic)

[日本語](../../video_mmd_motion/joint_series.md)

## Summary

This is a pure logic that post-processes the per-frame observations (position and confidence) of one joint, in this order: confidence-based exclusion, linear interpolation of short gaps, and moving-average smoothing. It does not call a pose estimation model or load video, and the same input always gives the same result. The implementation is `shared/video_motion/joint_series.py`.

## Input: JointSeries and JointObservation

| Type | Field | Meaning |
| --- | --- | --- |
| `JointObservation` | `position` | Joint position `(x, y, z)` as three finite real numbers. `None` for frames where nothing was detected |
| `JointObservation` | `confidence` | Confidence from 0.0 to 1.0 inclusive |
| `JointSeries` | `name` | Joint name. An empty string is not allowed |
| `JointSeries` | `observations` | `JointObservation` values in frame order |

## Options: CleanOptions

| Field | Default | Range and meaning |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0.0 to 1.0 inclusive. Observations below this value become missing. Equal values are kept |
| `max_gap_frames` | 5 | 0 to 300 inclusive. A gap bounded by values on both sides is interpolated when its length is at most this value. 0 disables interpolation |
| `smoothing_radius` | 2 | 0 to 30 inclusive. One-sided window width of the moving average in frames. 0 disables smoothing |

Out-of-range values and wrong types (including bool) raise `ValueError`.

## Output: CleanedJointSeries

| Type | Field | Meaning |
| --- | --- | --- |
| `CleanedJointSeries` | `name` | Joint name |
| `CleanedJointSeries` | `frames` | `CleanedJointFrame` values as a tuple in frame order |
| `CleanedJointFrame` | `position` | Position after post-processing. `None` if still missing |
| `CleanedJointFrame` | `source` | Source: `observed`, `interpolated`, or `missing` |

`count_source(source)` returns the number of frames for each source.

## Calculation rules

1. Confidence exclusion: an observation with a position and confidence at or above `min_confidence` stays `observed`. Otherwise it becomes missing (`missing`).
2. Short-gap interpolation: among consecutive missing runs, only runs bounded by values on both sides and no longer than `max_gap_frames` are linearly interpolated, and their source becomes `interpolated`. Leading or trailing gaps and long gaps are not interpolated and stay `missing` (no extrapolation).
3. Smoothing: for each frame that has a value (observed or interpolated), take the mean of the frames within a window of `smoothing_radius` on each side that have values. The mean is computed per axis with `math.fsum`. Missing frames are not counted and stay missing.
4. The input `JointSeries` is not changed. The same input and options give the same result.

## Examples

- With `min_confidence=0.5`, an observation with confidence 0.4 becomes missing, and one with 0.5 is kept.
- With x values `0, missing, missing, missing, 4` and `max_gap_frames=3`, the three middle frames are interpolated to `1, 2, 3`.
- With x values `0, 0, 9, 0, 0` and `smoothing_radius=1`, the result after smoothing is `0, 3, 3, 3, 0`.

## Out of scope

- Pose estimation models, person tracking, and video loading.
- Separation of camera motion and floor reference, and root trajectory.
- Foot contact repair and motion cleanup (detecting impossible acceleration and joint-limit violations).
- Keyframe reduction, MMD retarget, and VMD export.
- Defining a coordinate system or unit (the same coordinate system as the input is used as is).

## Related

- Parent page: [Video to MMD Motion](README.md)
- Tests: `tests/test_video_motion_joint_series.py`
