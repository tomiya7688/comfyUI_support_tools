# Logo and text removal for images in a folder

[日本語](../データセットのロゴ・文字除去.md) | [English](#english)

Detailed design: [dataset_text_logo_removal_detailed.md](dataset_text_logo_removal_detailed.md)

## 日本語

The Japanese version is at [データセットのロゴ・文字除去.md](../データセットのロゴ・文字除去.md).

---

## English

### Summary

This design adds a function that removes the kinds of elements the user selects with checkboxes from images in a folder. The kinds are registered in a list, such as "logo" and "text (including speech-bubble dialogue)", so new kinds can be added later. Each selected kind has its own detection method. Original images are never overwritten; cleaned images go to a separate output folder. A report records which region was removed, under which kind, and by which method. The same tool can also move low-quality images to a candidate folder for exclusion. Exclusion never deletes images, and the report records judgement values and thresholds without claiming that an image is truly low quality.

### Goals

- Remove logos, text, and speech bubbles by selecting them with checkboxes.
- Build a cleaned folder while keeping the original images.
- Let the user review afterward what was removed.

### Non-goals

- Removing or replacing people or faces.
- Restoring photographs or inventing content for missing parts.
- Automatically rewriting captions or training settings.

### Choosing what to remove

In the GUI, targets are chosen with checkboxes. On the CLI, they are chosen by kind keys. Several can be selected. If none is selected, the run does not start.

| Key | Label | Detection method | Stage |
| --- | --- | --- | --- |
| `manual` | Manually selected area | User-drawn mask | Stage 1 |
| `text` | Text (including speech-bubble dialogue) | Text detection | Stage 2 |
| `logo` | Logo | Logo detection (whether watermarks and signatures are included depends on the detector's training scope) | Stage 3 |
| `quality` | Low-quality image (exclude) | Metrics (blur, exposure, resolution, and so on), plus optional AI judgement | Stage 2 (metrics), Stage 3 (AI judgement) |

- Kinds are a registered list of detector and label pairs. A new kind is added by registering one more pair, without changing the main processing.
- `quality` does not remove elements. It moves whole images to a candidate folder.
- Future candidates (dates, specific signatures, and so on) are listed only as candidates. They are registered when each detector is ready, and are not implemented in this design.
- "Manually selected area" is a common kind for removing regions that fit none of the other kinds.

### Exclusion of low-quality images

- Purpose: reduce the effort of a person reviewing every image when removing low-quality images from a dataset. This is not proof of low quality; it is an aid that proposes candidates for exclusion.
- Action: images are not deleted. They are moved (or copied, if chosen) to a candidate folder. The moved list is kept, so every move can be reverted.
- Methods:
  - Metrics (stage 2, classical image processing): blur (variance of the Laplacian), exposure (nearly black or white), resolution (shorter side below a threshold), nearly single-colored images, and identical or near-identical images (perceptual hash).
  - AI judgement (stage 3, optional): a score from a learned quality model. Used only when the user enables it.
- Thresholds: defaults are in settings, and the user can change them. They are not fixed, because suitable values differ by dataset.
- Report: for each candidate, record the method used, the judgement values (blur value, score, and so on), the threshold, and the reason.
- Limits: deliberately blurred styles and dark compositions can also become candidates. The workflow assumes errors, so a person reviews the candidate list.
- Reproducibility: the report records the method, thresholds, and model name, so the same run can be repeated under the same conditions.

### Processing flow

```mermaid
flowchart TD
    A[Images in the input folder] --> B[Detect per selected kind]
    B --> C[Merge masks]
    C --> D[Shape masks: grow borders, clip to image]
    D --> E[Inpainting]
    E --> F[Re-detect selected kinds to check for leftovers]
    F --> G[Save cleaned images to the output folder]
    G --> H[Report: kind, regions, method, confidence, warnings]
```

1. Detect per kind: run only the detectors of the selected kinds. Unselected kinds are not detected.
2. Merge masks: combine each kind's regions into one mask while keeping which region belongs to which kind.
3. Shape masks: slightly grow each box and clip it to the image, so that edges are not left behind.
4. Inpaint: fill the masked area from its surroundings.
5. Re-detect: run the selected kinds' detection after removal, and turn leftovers into warnings.
6. Save: leave the original untouched and save the cleaned image to the output folder.
7. Report: save kind, regions, method, confidence, and warnings per image as JSON and Markdown.

### Detection and removal methods

- Automatic detection returns a confidence. Regions below a threshold are not removed automatically; they are listed for review in the report.
- Removal uses the same inpainting for every kind. Stage 1 uses OpenCV inpainting (Telea and Navier-Stokes).
- Learned inpainting is an optional backend, used only when the user enables it. The default is classical image processing.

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

- `kind` holds the key of the selected kind (`manual`, `text`, `logo`, and so on).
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

1. Stage 1: the kind registry, the `manual` kind, inpainting, saving, and reporting.
2. Stage 2: register the `text` kind, including dialogue inside speech bubbles, and metrics-based `quality` exclusion.
3. Stage 3: register the `logo` kind, AI judgement for `quality`, and optional learned inpainting.
4. Stage 4: a GUI with checkbox selection, and per-region accept or reject.

### Test plan

- Selection: nothing selected means the run does not start. Detectors of unselected kinds do not run.
- No overwrite: an error is returned when the output folder is the same as the input folder.
- Mask shaping: boxes that extend outside the image are clipped.
- Inpainting: on a synthetic image with drawn text, the text inside the mask is gone after re-detection.
- Report: kind, regions, method, confidence, and warnings are present.
- Originals: the hash of each original image is the same before and after processing.
- Exclusion: low-quality images are not deleted, they move to the candidate folder, and the move list is kept.
- Metrics: on synthetic black, single-colored, and blurred images, the corresponding metric exceeds its threshold.
- Judgement values: the report keeps judgement values, thresholds, and reasons.

### Completion criteria

- Only the selected kinds are detected and removed, and each report entry's `kind` holds the kind key.
- Originals are unchanged, and cleaned images are saved to the output folder.
- On a synthetic test image, text inside the mask is confirmed removed by re-detection.
- Low-quality images are moved to the candidate folder, not deleted, and the report keeps judgement values and thresholds.

### Decisions and rationale

- Targets are chosen with checkboxes: the user removes only the kinds they intend, so other elements are not removed by mistake.
- Kinds are registered in a list: a new kind can be added without changing the main processing.
- Originals are never overwritten: wrong removals can be undone.
- Stage 1 uses user-drawn areas and classical processing: it verifies the save and report mechanism before adding heavy dependencies.
- Quality judgement proposes candidates rather than proving quality: both metrics and AI can misjudge, so a person reviews the list.
- Exclusion moves rather than deletes: wrong exclusions can be reverted.
