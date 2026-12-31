# Movie Frame Low-information Filter (Stages 1 and 2)

[日本語](../../movie_frames/README.md)

## Summary

This is a pure logic that judges frames extracted from a movie as low-information (fully dark, blown-out, or nearly single-colored) using only pixel statistics. Stage 1 places only the luma statistics calculation (`compute_frame_stats`) and the threshold judgement (`judge_low_info`) in `shared/low_info_frame_filter.py`. File reading, GUI, and model inference are not included. Frames that contain only text are hard to tell apart with luma statistics alone, so a judgement using edges and texture is handled in a later stage.

Stage 2 adds `summarize_verdicts`, which counts judgement results, and `sweep_thresholds`, which compares counts for each threshold candidate, in `shared/low_info_frame_summary.py`. Both are pure functions that take only pixel sequences or statistics as input; movie reading is not included.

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

## Summarizing and threshold sweep (Stage 2)

- `summarize_verdicts` collects a list of verdicts into a `LowInfoSummary`: the frame count, the low-information count, the keep count, the low-information ratio (0 to 1), and the per-reason counts. Per-reason counts follow `REASON_ORDER` (dark, blown-out, flat). A frame that matches several reasons is counted once in the frame totals.
- An empty verdict list, or a verdict whose `is_low_info` and `reasons` disagree, raises `ValueError`.
- `sweep_thresholds` applies a list of threshold candidates in turn to the same list of statistics and returns one `LowInfoSummary` per candidate, in candidate order. It is used to compare how many frames each threshold would exclude without reading the images again.
- An empty candidate list or an empty statistics list raises `ValueError`.

## Determinism and side effects

- The same input and thresholds always give the same result. It does not depend on random numbers, time, or I/O.
- The input pixel sequences, statistics, and verdict lists are not modified.

## Tests

- `tests/test_low_info_frame_filter.py` (Stage 1): statistics for all-black, all-white, single-color, and half-and-half frames; Rec.601 weights; histogram total; judgement boundaries; effect of thresholds; input validation.
- `tests/test_low_info_frame_summary.py` (Stage 2): counts, ratios, and per-reason counts; counting of multiple reasons; input validation; order and counts of the threshold sweep; determinism.

## Later stages

- Judge frames that contain only text and similar content using edge and texture statistics.
- Frame extraction from movies and connection of verdicts to a list and exclusion (Application).
