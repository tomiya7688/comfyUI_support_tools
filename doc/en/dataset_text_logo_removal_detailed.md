# Image cleanup tool for a folder: detailed design

[日本語](../データセットのロゴ・文字除去_詳細設計.md) | [English](#english)

## 日本語

The Japanese version is at [データセットのロゴ・文字除去_詳細設計.md](../データセットのロゴ・文字除去_詳細設計.md).

---

## English

Parent page: [Logo and text removal for images in a folder](../dataset_text_logo_removal.md)

### Summary

This page breaks the parent design's policies (checkbox selection of kinds, no overwriting of originals, exclusion that moves rather than deletes) into a granularity that can be implemented. It defines the input and output layout, the settings and report formats, how kinds and detectors are registered, the processing order, each judgement's calculation and starting values, undo, re-run, error handling, and tests. The starting values are provisional; they are meant to be set from real data with `calibrate`.

### Scope

- In scope: images in a single folder (recursive). Extensions are `.png .jpg .jpeg .webp .bmp .tif .tiff`, the same as `IMAGE_SUFFIXES` in character registry intake.
- In scope: handling of same-name captions (`.txt`) and `manifest.json` (below).
- Out of scope: video, frame tracking across sequences, rewriting caption content, resizing, and color correction.

### Overall structure

```mermaid
flowchart LR
    subgraph Input
      IN[input_root read-only]
    end
    subgraph Processing
      SC[DatasetScanner] --> QJ[QualityJudge kind quality]
      QJ -->|excluded| EX[ExcludeMover]
      QJ -->|kept| RG[KindRegistry]
      RG --> DT[Detector per kind]
      DT --> MB[MaskBuilder]
      MB --> IP[Inpainter]
      IP --> RD[Re-detection Detector]
    end
    subgraph Output
      OUT[output_root]
      RP[ReportWriter]
      ML[MoveLog]
      ST[StateStore]
    end
    IN --> SC
    IP --> OUT
    RD --> RP
    EX --> OUT
    EX --> ML
    RP --> OUT
    ST --> OUT
```

- Only `CleanupRunner` calls the parts in order. `Detector`, `QualityJudge`, and `Inpainter` do not call each other, following AGENTS.md's rule against direct links between parts.
- Learned processing (OCR, AI judgement, learned inpainting) runs as a separate process in its own venv. The main app passes image paths and settings, and receives result JSON.

### Input and output layout

```
input_root/                         read-only; never modified
output_root/
  run-<run_id>/                     created per run (a run_id is never reused)
    cleaned/                        cleaned images, keeping relative paths from the input
      <relative path>.png
      <relative path>.txt          caption copied alongside the image
      manifest.json                 new manifest containing only the remaining assets (see below)
    excluded/                       exclusion candidates, keeping relative paths
      <relative path>.png
      <relative path>.txt
      manifest.json                 entries for excluded assets, with reasons
    reports/
      report.json                   machine-readable report
      report.md                     human-readable report
    moves.jsonl                     record of exclusion moves (used by undo)
    state.jsonl                     per-image processing state (used by re-run)
    settings.json                   exact copy of the settings used
```

- Original images are never rewritten. If the output root is the same as the input root, or is inside it, the run returns an error before starting.
- Unchanged images are also copied into `cleaned/`, so that `cleaned/` is a complete dataset that can be used directly for training.
- Excluded images do not appear in `cleaned/`. They appear only in `excluded/`.
- A caption is found by looking for a `.txt` with the same name as the image. Captions are copied together with their images. For exclusion, the caption is copied, not moved, so the original stays in place.

### manifest.json handling

The `manifest.json` created by character registry intake has an `assets` array whose entries hold fields such as `caption_file`. If images are removed and the manifest is left as is, its references break. So:

- `cleaned/manifest.json` is a new file containing entries only for remaining images. The original `manifest.json` is read and never changed.
- Entries for excluded images are written to `excluded/manifest.json`, with the reason added.
- If `manifest.json` does not exist, a warning is recorded in the report and no manifest is created.

### Settings format (settings.json)

```json
{
  "schema_version": 1,
  "input_root": "D:/dataset/raw",
  "output_root": "D:/dataset/out",
  "targets": {
    "manual": {"enabled": true, "masks": "masks/"},
    "text": {"enabled": false, "min_confidence": 0.6, "shape": {"grow_px": 2}},
    "logo": {"enabled": false, "min_confidence": 0.7},
    "quality": {
      "enabled": true,
      "action": "move",
      "metrics": {
        "blur_laplacian_var_min": 100.0,
        "exposure_black_ratio_max": 0.95,
        "exposure_white_ratio_max": 0.95,
        "min_side_px": 0,
        "single_color_std_max": 2.0,
        "duplicate_phash_hamming_max": 4
      },
      "ai": {"enabled": false, "model": "", "score_min": 0.0}
    }
  },
  "inpaint": {"method": "telea", "radius": 3, "backend": "opencv"},
  "workers": 1,
  "on_error": "record_and_continue"
}
```

- `schema_version` manages the format. If the version differs on load, return an error rather than guessing.
- A kind with `enabled: false` does not start its detector.
- The numbers are provisional. `calibrate` sets them from the real distribution, and the chosen values are written back into the settings.
- With `ai.model` empty, AI judgement does not run. Only model names the user has already prepared, such as in Ollama, are used. This follows the same idea as "model selection and download" in the parent design.

### Kind registry (KindRegistry)

Each kind is registered as the following set.

| Item | Content |
| --- | --- |
| `key` | Identifier used in settings and reports (`manual`, `text`, `logo`, `quality`) |
| `label` | Display name in the UI |
| `role` | `remove` (remove elements) or `exclude` (make images exclusion candidates) |
| `detector` | Detector (for `remove`) or judge (for `exclude`) |
| `stage` | Stage of introduction |

- A new kind is added by registering one more set. `CleanupRunner` does not change.
- Kinds with `role: exclude` run first (see processing order).

### Common shape of detectors and judges

Detector (for `remove` kinds):

- Input: the image as an RGB array, and the kind's settings.
- Output: a list of regions. A region has a kind, a rectangle (x, y, width, height), a confidence, and a method name.
- Regions with confidence below `min_confidence` are not put into the mask. They are recorded in the report `warnings` as "low confidence, not processed".

Judge (for `exclude` kinds):

- Input: the image and settings.
- Output: a judgement. It holds whether to exclude, a list of reasons (for example `blur`, `exposure_black`, `duplicate_of:<relative path>`), the judgement values (such as the blur value), and the thresholds used.

### Processing order (per image)

1. Read and check: confirm the image opens, and check its size and color format. If it cannot be opened, mark it `error`, and by default move it to `excluded/unreadable` (following `on_error`).
2. Exclusion judgement (`quality`): compute the metrics. If it is a candidate, stop here. Nothing is removed.
3. Element detection (`remove` kinds): run only the detectors of enabled kinds.
4. Mask creation: draw regions into a mask and shape it (below).
5. Inpainting: fill the masked area.
6. Re-detection: run the enabled kinds' detectors on the image after removal, and record leftovers as warnings.
7. Save and record: save to `cleaned/`, and write the report and state.

Why exclusion comes first: it avoids spending removal work on images that will be excluded. The downside is that an excluded image's report has no removal results. This is accepted, and the rule is that excluded images do not carry removal results in the report.

### Mask creation and shaping

- Manual masks (`manual`): read a black-and-white image the user drew (`masks/<relative path>.png`, white means remove). If no matching mask exists for an image, record a warning.
- Detected regions: fill each rectangle with white. Make a separate mask per kind, then take their union.
- Shaping:
  - Dilation: widen by `grow_px` using a 3×3 rectangular kernel (default 2 px).
  - Image bounds: clip to the image.
  - Joining: merge regions that are within 1 px of each other, so that inpainting boundaries do not remain as separate seams.
- If a region exceeds 30% of the image area, record a warning, since a large removal changes the content a lot.

### Inpainting

- Default: OpenCV `inpaint`. `method` is `telea` or `ns` (Navier-Stokes). The default radius is 3.
- When the mask area exceeds 5% of the image, record a warning that `ns` may be better. It is not switched automatically; the user decides.
- Learned inpainting is used only when `backend` is changed. The default is `opencv`.

### Metric calculation (quality)

An image is downscaled for calculation only when its long side exceeds 1024 px. This keeps computation bounded and stops thresholds from depending on image size.

| Metric | Calculation | Default threshold (provisional) | Judgement |
| --- | --- | --- | --- |
| Blur | Variance of the Laplacian of the grayscale image | 100 | Variance below the threshold gives `blur` |
| Nearly black | Fraction of pixels with luminance 0 to 15 | 0.95 | Fraction at or above the threshold gives `exposure_black` |
| Nearly white | Fraction of pixels with luminance 240 to 255 | 0.95 | Fraction at or above the threshold gives `exposure_white` |
| Resolution | Shorter side length | 0 (disabled) | If greater than 0 and shorter side is below the threshold, `low_resolution` |
| Single color | Standard deviation of the grayscale image | 2.0 | Standard deviation below the threshold gives `single_color` |
| Duplicate | Hamming distance of perceptual hashes (8×8 DCT) | 4 | Within a group whose distance is at or below the threshold, the later file (by filename order) becomes `duplicate_of` |
| AI judgement | Score from an optional quality model | 0.0 (not judged) | Score below the threshold gives `ai_low_score` |

- Duplicates are compared within the folder. The first image (by filename order) is kept, and the later ones become candidates.
- An image with at least one reason is a candidate. All reasons are kept in the report.
- Judgement values are rounded to three decimal places in the report.

### Choosing thresholds (calibrate)

`calibrate` randomly selects a set of images (default 500, with the random seed recorded), and reports the distribution of each metric (minimum, 10%, 50%, 90%, maximum).

- The user looks at the distribution and chooses the thresholds. `calibrate` never rewrites thresholds automatically.
- Outputs are `calibration.json` and `calibration.md`, including the list of sampled images.

### Undo

- `undo --run <run_id>` uses the records in `moves.jsonl` to return excluded images and their captions to their original locations.
- Before moving back, the hash of the file at the destination is checked against the record. If it does not match (for example, the user edited it), that file is not moved back, and a warning is recorded.
- The result is saved as `undo.json`.

### Re-run and resuming after interruption

- `state.jsonl` records, per image, `(input hash, settings hash)` and a state (`done`, `excluded`, or `error`).
- On resume, images with the same pair are skipped. If the settings change, all images are processed again.
- If a run is interrupted, partial files are not left in `cleaned/`. Output is written to a temporary file and renamed on completion.

### Error handling

| Event | Handling |
| --- | --- |
| Image cannot be opened | Follows `on_error`. By default, record it and move it to `excluded/unreadable` |
| Unsupported extension | Excluded from the run; only the count is reported. Files are not touched |
| Caption cannot be read | The image is processed; the caption is not copied, and a warning is recorded |
| Malformed manifest.json | Error before the run (not silently ignored) |
| Detector or judge fails | Only that image is marked `error`; other images continue |
| Output root same as, or inside, input root | Error before the run |
| Unknown `schema_version` | Error before the run |

### Safety

- Input and output paths containing `..` are rejected (same approach as `_safe_relative_path` in character registry).
- Symbolic links that point outside the input folder are not followed; a warning is recorded.
- No external communication. AI judgement and learned processing send data only to the local Ollama at `api_url`, and only when it is specified.
- Commands are started with argument arrays, never assembled as shell strings.

### Report format (report.json)

```json
{
  "schema_version": 1,
  "run_id": "20261204-120000",
  "tool_version": "0.1.0",
  "settings_hash": "sha256:...",
  "totals": {"scanned": 1200, "cleaned": 1040, "excluded": 150, "error": 10},
  "items": [
    {
      "source": "raw/0001.png",
      "status": "cleaned",
      "sha256_before": "sha256:...",
      "sha256_after": "sha256:...",
      "judgement": {"exclude": false, "reasons": [], "values": {"blur_var": 412.3}, "thresholds": {"blur_var_min": 100.0}},
      "regions": [{"kind": "text", "bbox": [12, 540, 220, 28], "confidence": 0.91, "method": "ocr"}],
      "warnings": ["Text may remain after re-detection"]
    },
    {
      "source": "raw/0002.png",
      "status": "excluded",
      "judgement": {"exclude": true, "reasons": ["blur"], "values": {"blur_var": 12.7}, "thresholds": {"blur_var_min": 100.0}},
      "destination": "excluded/raw/0002.png",
      "regions": [],
      "warnings": []
    }
  ]
}
```

- Excluded images have empty `regions`, since no removal is done on them.
- `status` is one of `cleaned`, `excluded`, `unchanged` (no removal was needed), `error`, or `skipped` (skipped on resume).
- `report.md` is generated from `report.json`. It does not include image content.

### Implementation parts (planned)

| Part | Responsibility | Dependencies |
| --- | --- | --- |
| `DatasetScanner` | Lists and checks images, captions, and manifest | Standard library |
| `SettingsLoader` | Reads settings.json and checks version and format | Standard library |
| `KindRegistry` | Registers kinds and returns the enabled ones | None |
| `QualityJudge` | Computes metrics and judges them (OpenCV, NumPy) | OpenCV, NumPy |
| `Detector` (per kind) | Detects regions (learned ones run in a separate process) | Depends on kind |
| `MaskBuilder` | Builds and shapes masks from regions | OpenCV, NumPy |
| `Inpainter` | Fills the masked area | OpenCV |
| `ExcludeMover` | Moves or copies exclusion candidates and writes the move record | Standard library |
| `ManifestRewriter` | Builds a manifest containing only remaining assets | Standard library |
| `ReportWriter` | Writes report.json and report.md | Standard library |
| `StateStore` | Reads and writes resume state | Standard library |
| `CleanupRunner` | Orchestrator that calls the parts above in order | All of the above |

- One class per file, one responsibility per class (following the coding standards).
- One function, one action.

### Commands (CLI)

```
python -m dataset_cleanup scan      --input <dir>
python -m dataset_cleanup calibrate --input <dir> --sample 500 --seed 1 --out <dir>
python -m dataset_cleanup run       --settings <settings.json>
python -m dataset_cleanup undo      --output <output_root> --run <run_id>
```

- `scan`: shows the number of images, counts per extension, and whether captions and a manifest exist. Writes nothing.
- `calibrate`: outputs the metric distributions. Removes and excludes nothing.
- `run`: processes according to the settings. With `--dry-run`, only the plan (counts and reasons) is shown, and nothing is written.
- `undo`: reverts exclusions.

### UI (GUI, stage 4)

- Left: checkboxes for kinds. Removal kinds and exclusion kinds are shown separately.
- Center: threshold inputs, with the `calibrate` distribution (histogram) next to them.
- Right: the candidate list (thumbnail, reasons, judgement values). The user can switch each image between "exclude" and "keep".
- Before running, show the same counts as `--dry-run` for confirmation.

### Test plan

Tests generate images synthetically; no binary fixtures are committed.

| Target | Method | Expected |
| --- | --- | --- |
| Input checks | Put an unsupported extension and a broken image in the folder | Reported as out of scope or error; files unchanged |
| Output collision | Set output root equal to input root | Error before the run |
| Blur | A smooth image and a fine-grid image | The smooth one gets `blur` |
| Nearly black, nearly white, single color | Images of a single luminance or single color | The matching reason is added |
| Resolution | An image with shorter side below the threshold | `low_resolution` is added; with threshold 0 it is not |
| Duplicates | Two identical images, and one with slightly changed brightness | The later file becomes `duplicate_of` |
| Mask shaping | A rectangle extending outside the image | Clipped to the image |
| Large region | A rectangle over 30% of the image | A warning is added |
| Inpainting | An image with drawn text (rendered with OpenCV), mask matched to the text | Text is gone after re-detection |
| Originals | Hashes before and after processing | Unchanged |
| Captions and manifest | Captions of excluded images; entries of remaining images | Excluded entries are not in `cleaned/manifest.json` |
| Undo | Exclude, then undo | Returned to the original location; hashes match |
| Undo tamper check | Modify the destination file, then undo | Not moved back; warning recorded |
| Resume | Stop partway, then re-run | Completed images are `skipped` |
| Settings change | Change a threshold and re-run | All images are processed again |
| Learned processing | Replace the external process with a fake | Result JSON format is checked; failure leads to `error` |

### Stages and completion criteria (detailed)

- Stage 1: `DatasetScanner`, `SettingsLoader`, `KindRegistry`, `MaskBuilder` (manual masks), `Inpainter` (OpenCV), `ReportWriter`, `StateStore`, `CleanupRunner`, and the CLI `scan` and `run` (`manual` only).
- Stage 2: `QualityJudge` (all metrics), `ExcludeMover`, `ManifestRewriter`, `calibrate`, `undo`, and the `text` detector.
- Stage 3: the `logo` detector, AI judgement, and learned inpainting.
- Stage 4: GUI.

Completion criteria for stage 1:
- From images with manual masks, cleaned images are saved to `cleaned/`, and the hashes of the originals do not change.
- `report.json` keeps the regions and warnings per image.
- All tests in the table that belong to this stage pass.

### Open items (to decide later)

- Library for learned detectors: to be chosen after checking its license (open).
- Whether duplicates are compared across the whole folder or per caption group (default: whole folder).
- Default action for exclusion: move or copy (default: move; captions are copied).
