# Outfit wildcard extraction

This page describes the design of a process that takes only the outfit tags from tagging results and builds an outfit wildcard for image generation.

## Summary

- The input is a text file with one image per line and comma-separated tags.
- Only tags classified as `outfit` by the existing `classify_character_tag` are kept.
- Duplicates within a line are removed, and the same outfit combination (including reordered ones) is kept once.
- The output is one outfit per line. Identity and context tags are not included.
- Stage 1 covers existing tagging results only. Frame extraction from videos is stage 2 (Issue #474).

## Implementation

- `scripts/backend/outfit_wildcard.py`: `parse_tag_line`, `extract_outfit_tags`, `build_outfit_wildcard`. Does not depend on Tkinter.
- Classification uses the Character Registry public API `classify_caption_tag` (`applications/character_registry/api.py`). It does not import the internal processing module. Adding outfit terms to the taxonomy changes the extraction result.

## Not yet implemented

- Frame extraction from videos and tagging (stage 2).
- Running from the GUI.

## Expressiveness (color, pattern, material)

- Colors, patterns, and materials that appear in the same line as a garment are kept. Example: `white`, `denim`, `skirt`.
- A color in a line with no garment is dropped, because it cannot be tied to a garment.
- Words used for person traits, such as eye color (`blue eyes`), are not kept as outfit.
- Order is color → pattern → material → garment. Example: "white denim skirt".
- Sources (survey): [Prompt2Fashion](https://arxiv.org/abs/2409.06442) (generating sentences from attributes) and [DeepFashion-MultiModal attribute grouping](https://arxiv.org/pdf/1807.11674) (shape and fabric attributes).
- Modifiers are kept only on an exact match with the vocabulary (`white background` and `red lips` are not kept). Underscores and hyphens are treated as spaces (`polka_dot` is kept as a pattern).
- Limitation: when one line has several garments, the color is not tied to a specific garment.

## Stage 2: frame extraction from video

- `scripts/backend/outfit_video_frames.py` holds the pure parts for taking outfits from a video.
  - `sample_frame_times`: picks evenly spaced extraction times from the video length (centers of equal intervals). It uses no randomness.
  - `frame_extract_command`: returns the ffmpeg arguments that write one frame as PNG. It does not run ffmpeg.
  - `collect_outfit_wildcard`: merges per-frame tagging results into an outfit wildcard.
- The caller runs tagging and passes the results to `collect_outfit_wildcard`.
- Not implemented: running ffmpeg, calling a tagging model, and running from the GUI.

## Stage 2 flow (running and tagging together)

- `scripts/backend/outfit_video_pipeline.py` runs: video length (ffprobe) → extraction times → frame extraction (ffmpeg) → tagging → outfit wildcard.
- Command execution (`run`) and tagging (`tag_image`) are passed in as arguments. Tests can use fakes, so the flow runs without real ffmpeg or a tagging model.
- Not yet implemented: a concrete `run` (a subprocess-based function), calling a real tagging model, and running from the GUI.
