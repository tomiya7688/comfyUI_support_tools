# Prompt-based retouch (generated images and illustrations)

[日本語](../プロンプト指定のレタッチ.md) | [English](#english)

## English

### Summary

This design adds a function that edits parts of generated images and illustrations from instructions such as "make taller", "make shoulders narrower", "make legs longer", or "redraw the hands". Instructions are assembled from structured fields (part, attribute, direction, amount). Edits are limited to the mask of the specified part, and a check confirms that areas outside the mask did not change. Original images are never overwritten. The report records the before and after images, the instruction, the model, and the seed. Body edits intended to sexualize the figure (chest, waist, hips, and similar) are not offered by this function.

### Scope

- In scope: illustrations and AI-generated images.
- Out of scope (not offered by this function):
  - Body edits that sexualize the figure (for example, bigger chest or slimmer waist). The age of an illustrated character cannot be verified by the function, and sexualized body edits could lead to depicting minors. If such wording appears in an instruction, the run is not executed.
  - Photographs of real people. If a face is detected in a photograph, body edits are not executed, because the function cannot confirm where the image came from.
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

- Free-text instructions are also accepted, but they pass the same exclusion check as structured fields.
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
- Free text, after passing the exclusion check, is used as is. A sentence that fails the check is not executed.

### Processing flow

1. Input check: confirm the image opens, and check its format and size.
2. Subject check: if a face is detected, body edits are refused. (The user's classification of the image as illustration or generated takes priority.)
3. Instruction check: run the exclusion check on both structured fields and free text. If excluded, stop here.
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

- `status` is one of `saved`, `blocked` (not run because of excluded wording or a detected face), `failed`, or `out_of_mask_change` (saved with a warning).
- The report does not contain image content.

### When a run is stopped

| Event | Handling |
| --- | --- |
| Instruction with excluded wording | Not run. Recorded as `blocked` with the reason |
| Body edit on a photograph with a detected face | Not run. Recorded as `blocked` with the reason |
| Mask is empty or covers the whole image | Not run |
| No edit model configured | Not run. Show setup guidance |
| Outside-mask change exceeds threshold | Saved with a warning |

### Exclusion check

- Keep a list of excluded wording in Japanese and in English (for example, body-part terms combined with direction terms that emphasize the figure sexually).
- Matching the wording list alone is not enough, so the check also runs on structured fields. When the part is chest, waist, or hips, and the direction emphasizes the figure sexually, the instruction is refused.
- This check is not complete. When a gap is found, the list and the check are updated.

### Staged implementation

1. Stage 1: edits of hands, arms, and legs with manual masks; outside-mask check; report.
2. Stage 2: automatic part masks; whole-body proportions (height, shoulder width, frame).
3. Stage 3: free-text instructions and an expanded exclusion check.
4. Stage 4: GUI (part selection, before and after comparison, accept or reject).

### Range and instruction pure logic (Issue #489, Stage 1)

- Scope: the range specification and instruction assembly for local body and hand edits of character images. Image processing and inference are not included.
- Range types (`shared/contracts/body_retouch_region.py`): edit mode (structured or free instruction), rectangle or polygon, target character ID, and the margin for the edit-allowed area.
- Range normalization (`shared/body_retouch_region_normalizer.py`): reverse rectangle coordinates are ordered and clipped to the image. Zero-area rectangles, polygons with fewer than 3 points, collinear polygons, and polygons with no overlap with the image are rejected. A polygon that only partly overlaps the image has its vertices clipped into the image. The selected range (target range) and the edit-allowed range (target plus margin) are returned separately. The margin ranges from 0 to 256 pixels. The edit-allowed range is the bounding box expanded by the margin, so the outline of a polygon is not represented exactly.
- Instruction text (`shared/body_retouch_instruction.py`): a structured intent becomes an English instruction, and a free instruction is assembled as given after whitespace normalization. Both add a preserve line (default: identity, face, hair, outfit, pose, background). A Japanese description is returned for confirmation display. The same input always produces the same string.
- Out of scope (later stages): automatic masks, image cropping, model calls, self-intersection checks for polygons, A1111/ComfyUI connection, and the GUI.

### Range overlap and instruction conflict pure logic (Issue #489, Stage 2)

- Scope: judging whether several edit ranges interfere, detecting opposing instructions on the same part, and planning which ranges can run together. Image processing and inference are not included.
- Overlap (`shared/body_retouch_conflict.py`): overlap is judged on the edit-allowed range. Rectangles that only touch at an edge do not overlap. The character ID is ignored and only overlap on the image is judged (the safe side).
- Run plan (`plan_region_batches`): ranges that interfere are grouped together. Groups are independent of each other and can run in one batch. A group with two or more ranges needs confirmation of the order of operations. The result is ordered deterministically by ascending index.
- Instruction conflict (`find_opposing_intent_pairs`): detects the same part given opposite instructions at once, such as "increase" with "decrease", or "lengthen" with "shorten". The result is not decided automatically; it is passed to the user for confirmation. Repair is not included.
- Out of scope (later stages): cutting out the actual ranges and generating masks, model calls, and confirmation display in the GUI.

### Test plan

- Exclusion: structured combinations and free-text excluded wording become `blocked`.
- Face detection: a synthetic image with a face is refused for body edits.
- Instruction determinism: the same fields produce the same sentence.
- Outside-mask check: a synthetic image whose outside area is repainted gets an `out_of_mask_change` warning; an image changed only inside the mask does not.
- Mask check: an empty mask and a whole-image mask are not run.
- Report: required fields (instruction, model, seed, mask, outside-mask check, status) are present.

### Completion criteria

- Out-of-scope instructions and photographs with faces are `blocked` and not edited.
- Edits are limited to the specified mask, and changes outside it are checked.
- Originals are unchanged; edited images are saved to a separate folder.
- The report keeps the instruction, model, seed, and outside-mask check result.

### Decisions and rationale

- Sexualizing body edits are not offered: the function cannot verify age, and such edits could lead to depicting minors. The user's answer removed the part restriction; this boundary is kept.
- No body edits on photographs with faces: this prevents altering a real person's body without consent.
- Instructions are structured: the same fields always produce the same sentence, which makes checking clear.
- Changes outside the mask are checked: this catches edits that spill beyond the intended area.
- The edit model runs locally: images are not sent to external services.
