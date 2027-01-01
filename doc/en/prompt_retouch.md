# Prompt-based retouch (generated images and illustrations)

[日本語](../プロンプト指定のレタッチ.md) | [English](#english)

## English

### Summary

This design adds a function that edits parts of generated images and illustrations from instructions such as "make taller", "make shoulders narrower", "make legs longer", or "redraw the hands". Instructions are assembled from structured fields (part, attribute, direction, amount). Edits are limited to the mask of the specified part, and a check confirms that areas outside the mask did not change. Original images are never overwritten. The report records the before and after images, the instruction, the model, and the seed. The app itself does not refuse outputs or operations. If refusal of body edits intended to sexualize the figure (chest, waist, hips, and similar) is needed, it is attached through a mod's exclusion check.

### Scope and refusal handling

- In scope: illustrations and AI-generated images.
- Refusal handling (the app does not refuse; items needing refusal are attached by a mod):
  - Body edits that sexualize the figure (for example, bigger chest or slimmer waist). The age of an illustrated character cannot be verified by the function, and sexualized body edits could lead to depicting minors, so the decision to stop them is placed in the mod.
  - Photographs of real people. Body edits on a photograph with a detected face are not stopped by the app. The decision to stop them is placed in the mod's face-detection check, because the function cannot confirm where the image came from.
- No restriction on parts beyond that. Non-sexual proportions (height, shoulder width, frame size, arms, hands, legs) and redrawing of hands are in scope.

### Edit types

| Part | Attribute | Direction and amount | Example |
| --- | --- | --- | --- |
| Whole body | Height (head count) | Taller or shorter (small, medium, large) | Make taller |
| Shoulders | Width | Wider or narrower | Narrower shoulders |
| Frame | Size | Larger or smaller | Larger frame |
| Arms | Length and thickness | Longer, shorter, thicker, thinner | Thinner arms |
| Legs | Length and thickness | Longer, shorter, thicker, thinner | Longer legs |
| Hands | Redraw | Specified in the instruction text | Redraw the hands |

- Free-text instructions are also accepted, but they pass the same mod check (the extension point described below) as structured fields.
- "Redraw the hands" edits only the hand region. An instruction that also touches clothing or the face is stopped by the outside-mask check.

### Instruction structure

```json
{
  "part": "leg",
  "attribute": "length",
  "direction": "increase",
  "amount": "small"
}
```

- The combination of fields determines the sentence passed to the edit model. The same fields always produce the same sentence.
- Amount is one of `small`, `medium`, or `large`, mapped to the strength of the sentence.
- Free text, after passing the mod's check, is used as is. A sentence that the mod's check excludes is not executed (the stop comes from the mod's check, not the app).

### Processing flow

1. Input check: confirm the image opens, and check its format and size.
2. Subject check: record the face-detection result. The app does not refuse body edits; a check that uses face detection can be attached by a mod. (The user's classification of the image as illustration or generated takes priority.)
3. Instruction check: pass both structured fields and free text to the mod check attached as an extension point. The app holds no list of excluded wording, and if no check is attached, the run continues. If the mod's check returns an exclusion, stop here.
4. Part mask: build a mask for the specified part (manually drawn, or from a part-segmentation model). If the mask is empty, do not run.
5. Edit: pass the image, mask, instruction sentence, and seed to a local edit model. Only the masked area is edited.
6. Outside-mask check: measure how much pixels outside the mask changed. If the change exceeds the threshold, report it as outside-mask change.
7. Save and report: save the edited image to a separate folder, along with a before-and-after comparison and the report.

### Outside-mask check

- Measure the mean difference of pixels outside the mask, and the fraction of pixels whose difference exceeds a threshold.
- The default thresholds are provisional, and are set with test images.
- If the outside-mask change exceeds the threshold, the image is saved but carries an `out_of_mask_change` warning. It is not adopted automatically.

### Reproducibility

- The report records the edit model name, seed, instruction sentence, mask method, and thresholds.
- The same input, settings, and seed aim to give the same result. Full guarantees depend on the model implementation, and the report notes this.

### Report format

```json
{
  "source": "illust/0001.png",
  "output": "retouched/0001.png",
  "instruction": {"part": "leg", "attribute": "length", "direction": "increase", "amount": "small"},
  "prompt": "make the legs slightly longer",
  "model": {"name": "...", "backend": "local"},
  "seed": 12345,
  "mask": {"method": "manual", "area_ratio": 0.08},
  "out_of_mask_change": {"mean_diff": 0.4, "changed_ratio": 0.001, "threshold": 0.01},
  "status": "saved",
  "warnings": []
}
```

- `status` is one of `saved`, `blocked` (not run because the mod's check returned an exclusion), `failed`, or `out_of_mask_change` (saved with a warning). The app never sets `blocked` by itself.
- The report does not contain image content.

### When a run is stopped

| Event | Handling |
| --- | --- |
| Instruction the mod's check excludes (including excluded wording) | Stopped per the mod's check. Recorded as `blocked` with the reason |
| Body edit on a photograph with a detected face that the mod's check stops | Stopped per the mod's check. Recorded as `blocked` with the reason |
| Mask is empty or covers the whole image | Not run |
| No edit model configured | Not run. Show setup guidance |
| Outside-mask change exceeds threshold | Saved with a warning |

### Exclusion check (mod extension point)

- The app holds no list of excluded wording and no judgment of sexual emphasis, and it implements no refusal.
- At the instruction-check step, the app calls a check attached from a mod. Input: structured fields and free text. Output: pass, or exclusion with a reason. With nothing attached, every instruction passes.
- The mod's check keeps a list of excluded wording in Japanese and in English (for example, body-part terms combined with direction terms that emphasize the figure sexually). Matching the wording list alone is not enough, so the check also runs on structured-field combinations (when the part is chest, waist, or hips, and the direction emphasizes the figure sexually).
- The mod's check is not complete. When a gap is found, the mod's list and check are updated. The app's extension point does not change.

### Staged implementation

1. Stage 1: edits of hands, arms, and legs with manual masks; outside-mask check; report.
2. Stage 2: automatic part masks; whole-body proportions (height, shoulder width, frame).
3. Stage 3: free-text instructions and an expanded exclusion check.
4. Stage 4: GUI (part selection, before and after comparison, accept or reject).

### Range and instruction pure logic (Issue #489, Stage 1)

- Scope: the range specification and instruction assembly for local body and hand edits of character images. Image processing and inference are not included.
- Range types (`shared/contracts/body_retouch_region.py`): edit mode (structured or free instruction), rectangle or polygon, target character ID, and the margin for the edit-allowed area.
- Range normalization (`shared/body_retouch_region_normalizer.py`): reverse rectangle coordinates are ordered and clipped to the image. Zero-area rectangles, polygons with fewer than 3 points, and collinear polygons are rejected. The selected range (target range) and the edit-allowed range (target plus margin) are returned separately. The margin ranges from 0 to 256 pixels. The edit-allowed range is the bounding box expanded by the margin, so the outline of a polygon is not represented exactly.
- Instruction text (`shared/body_retouch_instruction.py`): a structured intent becomes an English instruction, and a free instruction is assembled as given after whitespace normalization. Both add a preserve line (default: identity, face, hair, outfit, pose, background). A Japanese description is returned for confirmation display. The same input always produces the same string.
- Out of scope (later stages): automatic masks, image cropping, model calls, self-intersection checks for polygons, A1111/ComfyUI connection, and the GUI.

### Test plan

- Extension point: when a mod's exclusion check is attached, structured combinations and free-text excluded wording become `blocked`. With no check attached, the app stops nothing. Swapping the check does not change the app's calls (contract test).
- Face detection: when a mod's face-detection check is attached, body edits on a synthetic image with a face become `blocked`.
- Instruction determinism: the same fields produce the same sentence.
- Outside-mask check: a synthetic image whose outside area is repainted gets an `out_of_mask_change` warning; an image changed only inside the mask does not.
- Mask check: an empty mask and a whole-image mask are not run.
- Report: required fields (instruction, model, seed, mask, outside-mask check, status) are present.

### Completion criteria

- The app does not refuse out-of-scope instructions or photographs with faces. Only when a mod's check is attached are they `blocked` and not edited.
- Edits are limited to the specified mask, and changes outside it are checked.
- Originals are unchanged; edited images are saved to a separate folder.
- The report keeps the instruction, model, seed, and outside-mask check result.

### Decisions and rationale

- Sexualizing body edits are not refused by the app: the app does not implement refusal of outputs or operations, and a required refusal is attached through a mod. The function cannot verify age, and such edits could lead to depicting minors, so the stop decision is placed in the mod. The user's answer removed the part restriction; this boundary is kept.
- Body edits on photographs with faces are not refused by the app either, for the same reason. A check that prevents altering a real person's body without consent can be attached from a mod.
- Instructions are structured: the same fields always produce the same sentence, which makes checking clear.
- Changes outside the mask are checked: this catches edits that spill beyond the intended area.
- The edit model runs locally: images are not sent to external services.
