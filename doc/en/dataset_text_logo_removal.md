# Dataset text and logo removal

[日本語](../データセットのロゴ・文字除去.md) | [English](#english)

## 日本語

The Japanese version is at [データセットのロゴ・文字除去.md](../データセットのロゴ・文字除去.md).

---

## English

### Summary

This design adds a dataset cleanup function. It detects text (subtitles, titles, dates) and logos (site logos, watermarks, signatures) in dataset images, builds masks, and removes them. Original images are never overwritten; cleaned images are saved to a separate output folder. Every change is kept in a report of the regions, method, and confidence. Stage 1 uses user-drawn masks and classical inpainting. Stage 2 adds text detection, and Stage 3 adds logo detection and optional learned inpainting.

### Goals

- Reduce text and logos in training data so they do not appear in trained results.
- Produce a cleaned dataset while keeping the original data.
- Let the user see afterward which region of which image was removed.

### Non-goals

- Removing or replacing people or faces.
- Restoring photographs or inventing content for missing parts (changing what the image shows).
- Removing copyright notices or credits (see Rights check below).
- Automatically rewriting captions or training settings (caption updates are separate work).

### Rights check (decided first)

Logos and text may include copyright notices, author credits, or license notices. Removing them may violate the terms of use. So:

- Read `license_status` and `training_permission` recorded during character registry intake.
- An image whose `license_status` indicates that attribution is required is excluded from removal, or a warning is shown before removal.
- Removal runs only after the user confirms that the images are their own work or material they have permission to modify.
- The report records each removed region and its reason (text, logo, or watermark).

This rule narrows the feature's scope on purpose. If the user decides otherwise, treat that as a design change to review.

### Processing flow

```mermaid
flowchart TD
    A[Original images and rights information] --> B[Rights check]
    B --> C[Detect: text, logos, or user-drawn masks]
    C --> D[Shape masks: grow borders, clip to image]
    D --> E[Inpainting]
    E --> F[Re-detect to confirm removal]
    F --> G[Save cleaned images to a separate folder]
    G --> H[Report: regions, method, confidence, warnings]
```

1. Rights check: read the rights information and decide whether removal is allowed.
2. Detect: get text detections, logo detections, or user-drawn masks.
3. Shape masks: slightly grow each detected box and clip it to the image, so that edges are not left behind.
4. Inpaint: fill the masked area from its surroundings.
5. Re-detect: run the same detection after removal and check for leftovers. Remaining detections become warnings.
6. Save: leave the original untouched and save the cleaned image to the output folder.
7. Report: save regions, method, confidence, and warnings per image as JSON and Markdown.

### Detection and removal methods

| Stage | Detection | Removal |
| --- | --- | --- |
| Stage 1 | User-drawn masks | OpenCV inpainting (Telea and Navier-Stokes) |
| Stage 2 | Text detection (OCR-style detection model) | Same as stage 1 |
| Stage 3 | Logo detection model, plus text detection | Learned inpainting added as an optional backend |

- Text and logo detection each return a confidence. Regions below a threshold are not removed automatically. They are listed for review in the report.
- Learned inpainting is used only when the user enables it. The default is classical image processing.

### Dependencies and placement

- OCR and learned inpainting are heavy, so they run in a dedicated venv, following the same approach as Touka.
- The main app passes image paths and settings, and receives result files. It does not import across applications, following the repository's boundary rule.
- Check the license of each library before adopting it, and record the result in this design.

### Report format

```json
{
  "source": "images/001.png",
  "output": "cleaned/001.png",
  "rights_check": "allowed",
  "regions": [
    {"kind": "text", "bbox": [12, 540, 220, 28], "confidence": 0.91, "method": "ocr"}
  ],
  "warnings": ["Some text may remain after re-detection"]
}
```

- `kind` is one of `text`, `logo`, or `manual`.
- The report does not contain image content. It keeps only paths and region information.

### Quality and limits

- Text over complex textures is often missed by detection.
- Text or logos printed on clothing or a shirt can break the garment's shape when removed. Masks near regions important for training produce a warning.
- Inpainting traces can affect training. Images with visible traces are listed for review.
- A logo that appears across video frames or a sequence will flicker if each frame is cleaned separately. Video and sequences are out of scope for stage 1.

### Safety

- Original images are read-only, and are never overwritten.
- If the output folder is the same as the source folder, return an error.
- No images are sent to external services. OCR and inpainting run locally.

### Staged implementation

1. Stage 1: user-drawn masks and OpenCV inpainting, with the rights check, saving, and reporting.
2. Stage 2: add text detection. Low-confidence regions are listed for review.
3. Stage 3: add logo detection and optional learned inpainting.
4. Stage 4: a GUI with preview and per-region accept or reject.

### Test plan

- Rights check: an image whose `license_status` indicates attribution is required is not removed without a warning.
- No overwrite: an error is returned when the output folder is the same as the source folder.
- Mask shaping: detection boxes that extend outside the image are clipped.
- Inpainting: on a synthetic image with drawn text, the text inside the mask is gone after re-detection.
- Report: required fields (regions, method, confidence, warnings) are present.
- Originals: the hash of each original image is the same before and after processing.

### Completion criteria

- Images that fail the rights check are not removed.
- Originals are unchanged, and cleaned images are saved to a separate output folder.
- Each image has a report with removed regions, method, confidence, and warnings.
- On a synthetic test image, text inside the mask is confirmed removed by re-detection.

### Decisions and rationale

- The rights check comes before removal: removing attribution or credits may violate the terms of use.
- Originals are never overwritten: wrong removals can be undone.
- Stage 1 uses user masks and classical processing: it lets the save and report mechanism be verified before adding heavy dependencies.
- Learned inpainting is optional: heavy processing does not run by default.
- Regions on people's clothing are warned: removal can break garment shape and reduce training quality.
- Libraries are license-checked before adoption: so the result can be distributed without re-checking later.
