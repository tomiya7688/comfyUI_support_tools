# Logo and text removal for images in a folder

[日本語](../データセットのロゴ・文字除去.md) | [English](#english)

## 日本語

The Japanese version is at [データセットのロゴ・文字除去.md](../データセットのロゴ・文字除去.md).

---

## English

### Summary

This design adds a function that removes logos, watermarks, and text (including speech-bubble dialogue) from images in a folder. The user decides what to remove. Original images are never overwritten; cleaned images go to a separate output folder. A report records which region was removed and by which method. Stage 1 uses user-drawn masks and classical inpainting. Stage 2 adds automatic text detection, including text inside speech bubbles. Stage 3 adds automatic logo detection and optional learned inpainting.

### Goals

- Remove text, speech bubbles, and logos from images so they are easier to use as training data.
- Build a cleaned folder while keeping the original images.
- Let the user review afterward what was removed.

### Non-goals

- Removing or replacing people or faces.
- Restoring photographs or inventing content for missing parts.
- Automatically rewriting captions or training settings.

### Processing flow

```mermaid
flowchart TD
    A[Images in the input folder] --> B[Detect: text, logos, or user-drawn masks]
    B --> C[Shape masks: grow borders, clip to image]
    C --> D[Inpainting]
    D --> E[Re-detect to check for leftovers]
    E --> F[Save cleaned images to the output folder]
    F --> G[Report: regions, method, confidence, warnings]
```

1. Detect: get user-drawn masks, or automatic text or logo detections.
2. Shape masks: slightly grow each detected box and clip it to the image, so that edges are not left behind.
3. Inpaint: fill the masked area from its surroundings.
4. Re-detect: run the same detection after removal, and turn leftovers into warnings.
5. Save: leave the original untouched and save the cleaned image to the output folder.
6. Report: save regions, method, confidence, and warnings per image as JSON and Markdown.

### Detection and removal methods

| Stage | Detection | Removal |
| --- | --- | --- |
| Stage 1 | User-drawn masks | OpenCV inpainting (Telea and Navier-Stokes) |
| Stage 2 | Text detection, including dialogue inside speech bubbles | Same as stage 1 |
| Stage 3 | Logo detection (including watermarks and signatures) | Learned inpainting added as an optional backend |

- Automatic detection returns a confidence. Regions below a threshold are not removed automatically; they are listed for review in the report.
- Learned inpainting is used only when the user enables it. The default is classical image processing.

### Dependencies and placement

- OCR and learned inpainting are heavy, so they run in a dedicated venv.
- The main app passes image paths and settings, and receives result files. It does not import across applications, following the repository's boundary rule.
- Check the license of each library before adopting it, and record the result in this design.

### Report format

```json
{
  "source": "images/001.png",
  "output": "cleaned/001.png",
  "regions": [
    {"kind": "text", "bbox": [12, 540, 220, 28], "confidence": 0.91, "method": "ocr"}
  ],
  "warnings": ["Some text may remain after re-detection"]
}
```

- `kind` is one of `text`, `logo`, or `manual`.
- The report keeps only paths and region information, not image content.

### Quality and limits

- Text over complex textures is often missed by detection.
- Text or logos printed on clothing can break the garment's shape when removed. Such regions produce a warning.
- Inpainting traces can affect training. Images with visible traces are listed for review.
- A logo that appears across consecutive images will flicker if each one is cleaned separately. Sequence-aware handling is out of scope for stage 1.

### Safety

- Original images are never overwritten. If the output folder is the same as the input folder, return an error.
- Images are not sent to external services. All processing runs locally.

### Staged implementation

1. Stage 1: user-drawn masks and OpenCV inpainting, with saving and reporting.
2. Stage 2: automatic text detection, including inside speech bubbles. Low-confidence regions are listed for review.
3. Stage 3: automatic logo detection, plus optional learned inpainting.
4. Stage 4: a GUI with preview and per-region accept or reject.

### Test plan

- No overwrite: an error is returned when the output folder is the same as the input folder.
- Mask shaping: detection boxes that extend outside the image are clipped.
- Inpainting: on a synthetic image with drawn text, the text inside the mask is gone after re-detection.
- Report: required fields (regions, method, confidence, warnings) are present.
- Originals: the hash of each original image is the same before and after processing.

### Completion criteria

- Originals are unchanged, and cleaned images are saved to the output folder.
- Each image has a report with removed regions, method, confidence, and warnings.
- On a synthetic test image, text inside the mask is confirmed removed by re-detection.

### Decisions and rationale

- Originals are never overwritten: wrong removals can be undone.
- Stage 1 uses user masks and classical processing: it verifies the save and report mechanism before adding heavy dependencies.
- Learned inpainting is optional: heavy processing does not run by default.
- No rights check in the feature: the user runs it on their own material and decides what to remove.
