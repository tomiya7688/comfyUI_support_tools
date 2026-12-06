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
- Implemented: the concrete `run` (`run_command` in `scripts/backend/outfit_video_runner.py`; failures raise `CommandError`). Tagging can use the part-based classification (`outfit_part_regions`) and the photo classifier (`fashionclip_scorer`).
- Implemented: running from the GUI (the "Outfit wildcard" tab in the main GUI). Only `scripts/tabs/outfit_wildcard.py` uses Tk; the processing lives in `scripts/backend/outfit_video_job.py`, which does not depend on Tk.

## Stage 3: full outfit per person (implemented, pure logic)

- `scripts/backend/outfit_composition.py` gathers the frames of the same person and combines the stable garments per body part into one full-outfit line.
- Person grouping: frames whose identity tags (hair color, eye color, and so on) match are treated as the same person. Matching by face or appearance embeddings can be plugged in later.
- Parts: garment types are split into top, bottom, outer, footwear, and other (garments not in the vocabulary).
- Stability: only garments and modifiers that appear in at least 2 frames and at least 25% of the person's frames are used. A garment seen in only one frame is dropped as tagging noise.
- Composition: for each part, the most frequent garment is chosen, and the stable color, pattern, and material seen in the same frames are added. Order is color, pattern, material, then garment type.
- Known limitations:
  - If the outfit changes within a person's frames, the changes are not split; the most frequent combination is used (splitting by change is not implemented).
  - Garments such as `sneakers` or `cardigan` are not recognized, because the taxonomy does not classify them as outfits (extending the taxonomy is separate work).
  - Person grouping depends only on identity tags, so different people with the same hair and eye colors are treated as one person.
- Not yet implemented: outfit classification for real photos (human parsing and a garment classifier), dense frame extraction as the default, and running from the GUI.

## Stage 3 addendum: photo garment classification (FashionCLIP)

- `scripts/backend/outfit_photo_classifier.py` turns per-label probabilities (garments and colors) into a tag line. It keeps labels at or above a threshold (default 0.3). Garment labels are mapped to garment words that the taxonomy classifies as outfit (for example sneakers → shoes, jeans → pants).
- `scripts/backend/fashionclip_scorer.py` runs zero-shot classification with FashionCLIP (`patrickjohncyh/fashion-clip`). torch and transformers are loaded only when used. On CPU it takes about 0.2 seconds per image (measured on a sample photo).
- The classifier is passed in as a function, so tests use fake probabilities.
- Identity tags (such as hair color) are not part of the classifier output, so this must be combined with another tagger (such as WD) that provides them.
- Known limitations:
  - Garments and colors are classified on the whole image. Per-part crops from human parsing are not implemented, so garments can be confused.
  - Garments outside the taxonomy (cardigan, blazer, sneakers, and so on) are mapped to the nearest garment word, so fine differences are lost.
  - Accuracy has not been evaluated. Use real labeled data (REQ-001) to choose the threshold.

## Stage 3 addendum: per-part photo classification (human parsing)

- `scripts/backend/outfit_part_regions.py` groups human-parsing parts (upper clothes, dress, pants, skirt, shoes) into garment regions (upper, lower, shoes), classifies each region, and joins the results into one line. Non-garment parts such as background and face are not classified.
- `scripts/backend/segformer_parsing.py` gets per-part boxes with SegFormer human parsing. The model is read from a local folder that the user specifies.
- License note: the default candidate `mattmdjaga/segformer_b2_clothes` is licensed `other` (it follows the NVIDIA SegFormer license and the ATR dataset), which may include non-commercial terms. Weights are not included in the repository, and whether they may be used needs confirmation.
- Sample-photo check: upper and pants regions were found. However, the pants region was classified as `coat`, so per-region accuracy must be measured with labeled data.

## Stage 2 update: default frame count and full-outfit composition

- `run_outfit_video_pipeline` accepts an omitted frame count. When omitted, the count comes from the duration and frames per second (default 1), capped at a maximum (default 60) by `dense_frame_count`.
- The output is a per-person full outfit built by `build_composed_wildcard`. Tag lines must include identity tags (such as hair color).
- Sample video (5 seconds): ffmpeg, ffprobe, SegFormer, and FashionCLIP were run for real. It took 9.2 seconds and produced `orange, jacket`. The identity tag was a fixed stand-in for verification; accuracy has not been evaluated.

## Stage 2 update: identity tags (WD) on the default route

- `scripts/backend/outfit_frame_tags.py` keeps only identity tags (hair color, eye color, and so on) from WD's output and puts them before the outfit tag line in one line.
- `scripts/backend/wd_tagger.py` runs the WD tagger with ONNX Runtime. The model and vocabulary are read from a local folder that the user specifies; weights are not included in the repository.
- Sample video check (5 seconds): WD (identity tags `brown_hair` and `brown_eyes`), SegFormer, FashionCLIP, and ffmpeg were run for real. It took 40 seconds and produced `orange, jacket`. Accuracy has not been evaluated.

## Stage 2 update: running from the GUI

- In the "Outfit wildcard" tab of the main GUI, specify videos (one per line), the output file, the work folder, the WD and SegFormer folders, FashionCLIP, and frames per second, the maximum count, and the threshold, then run.
- Processing is in `scripts/backend/outfit_video_job.py`, which does not depend on Tk. Results from several videos are merged without duplicates, ignoring order, into one output file.
- Check (sample video, tab run on Xvfb): with the real models, `orange, jacket` was written to the output file (108 seconds including model loading).

## Accuracy measure: agreement between two classifiers (implemented; awaiting evaluation data)

- A false garment is the most harmful error in photo classification (FashionCLIP and region classification). So a garment from region classification is kept only when the WD full-frame tags also show the same garment in that frame (`scripts/backend/outfit_agreement.py`).
- Garment words are normalized with the taxonomy mapping (for example, WD's `jeans` matches the classifier's `pants`).
- Modifiers such as color are kept only in a line where a matching garment survives. A line with no matching garment is dropped, even if it has a color.
- Missed garments increase, but the per-person minimum counts (`min_count` and `min_share` in `compose_person_outfit`) compensate. Thresholds and the strength of agreement are not tuned until evaluation data (REQ-001) is available.
- Unit tests cover removal of garments WD does not see, synonym matching, dropping color-only lines, and application to frame tagging. Accuracy on real photos has not been evaluated.
