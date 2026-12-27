# Movie Frame Low-information Filter (Stage 1)

[日本語](../../movie_frames/README.md)

## Summary

This is a pure logic that judges frames extracted from a movie as low-information (fully dark, blown-out, or nearly single-colored) using only pixel statistics. Stage 1 places only the luma statistics calculation (`compute_frame_stats`) and the threshold judgement (`judge_low_info`) in `shared/low_info_frame_filter.py`. File reading, GUI, and model inference are not included. Frames that contain only text are hard to tell apart with luma statistics alone, so a judgement using edges and texture is handled in a later stage.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Luma mean, variance, histogram | Implemented (`compute_frame_stats`) |
| Dark frame (ratio of dark pixels) | Implemented (`REASON_DARK`) |
| Blown-out frame (ratio of bright pixels) | Implemented (`REASON_BLOWN_OUT`) |
| Nearly single-colored frame (small luma variance) | Implemented (`REASON_FLAT`) |
| Reading movie or image files, frame extraction | Out of scope |
| Edge and texture judgement such as "text only" | Out of scope (later stage) |
| GUI, saving exclusion results, model inference | Out of scope |

## Input and statistics

- The input is a row-major RGB pixel sequence (each channel an integer from 0 to 255). Alpha is not handled; the caller converts to RGB before passing the pixels.
- Luma uses the Rec.601 weights (R 0.299, G 0.587, B 0.114).
- Variance is the population variance (the spread over all pixels).
- A dark pixel has luma 16 or less, and a bright pixel has luma 240 or more (`DARK_LEVEL`, `BRIGHT_LEVEL`).
- The histogram is the pixel count in 8 equal bins over luma 0 to 255. It is not used for judgement and is kept for later stages.
- An empty input, a non-sequence input (such as a generator or a number), a channel value out of range, or a non-RGB shape raises `ValueError`.

## Judgement

The default values of `LowInfoThresholds` are as follows.

| Threshold | Default | Reason reported |
| --- | --- | --- |
| `dark_ratio_min` | 0.95 | `dark` |
| `bright_ratio_min` | 0.95 | `blown_out` |
| `luma_variance_min` | 16.0 (standard deviation under 4) | `flat` |

- Ratio thresholds must be between 0 and 1, and the variance threshold must be 0 or more; otherwise `ValueError` is raised.
- The matched reasons appear in `reasons` in judgement order (dark, blown-out, flat). If no reason matches, `is_low_info` is `False`.
- `LowInfoVerdict` keeps the `FrameStats` used for the judgement in `stats`.

## Determinism and side effects

- The same input and thresholds always give the same result. It does not depend on random numbers, time, or I/O.
- The input pixel sequence is not modified.

## Tests

- `tests/test_low_info_frame_filter.py`: statistics for all-black, all-white, single-color, and half-and-half frames; Rec.601 weights; histogram total; judgement boundaries; effect of thresholds; input validation.

## Later stages

- Judge frames that contain only text and similar content using edge and texture statistics.
- Frame extraction from movies and connection of verdicts to a list and exclusion (Application).
