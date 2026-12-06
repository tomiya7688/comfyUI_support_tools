# Training data tag selection

[日本語](../学習データのタグ選別.md) | [English](#english)

## 日本語

The Japanese version is at [学習データのタグ選別.md](../学習データのタグ選別.md).

---

## English

### Summary

This design adds a way to train only on dataset images that have specified tags. Three training paths are in scope: Touka's Fashionpedia segmentation training, the character registry's tagged dataset (caption tags), and future training: LoRA, nuno SDXL training, or fine-tuning. All three use one matching rule, and the matching count is shown before training starts. If no image matches, training does not start and an error is returned.

### Goals

- Reproduce "train only on images with this tag" through the CLI and settings, without the GUI.
- Let the user check the matching count before training, so a wrong condition does not run a long training.
- Save the condition as processing settings so the same selection can be reproduced.

### Non-goals

- Automatic tag assignment (the existing WD tagger's responsibility).
- Merging different spellings that share a meaning.
- Changing how trained models are evaluated.

### Where tags come from

The source of tags depends on the training path.

| Training | Tag source | Current state |
| --- | --- | --- |
| Touka Fashionpedia segmentation | Category names of COCO-style annotations (for example `shirt`) | Annotation categories are used for training, but there is no per-image filter (only `--max-samples`) |
| Character registry tagged dataset | Sidecar captions (comma-separated), read by `read_tagged_dataset` | Can be read, but there is no selection when exporting for training |
| LoRA training; nuno SDXL training or fine-tuning | Either of the above; captions (comma-separated) | Not implemented (no training code yet; LoRA is roadmap priority -3) |

For Touka training, caption tags are not used. Category names are treated as per-image tags.

### Matching rule

All three paths use the same rule.

- Normalization: strip surrounding whitespace and ignore case. `_` and a space are treated as the same (`long_hair` and `long hair` match).
- Conditions:
  - `require`: an image is included only if it has **all** listed tags (default).
  - `any`: an image is included if it has **at least one** of the listed tags.
  - `exclude`: an image is removed if it has **any** of the listed tags.
- An empty condition includes every image, which keeps the current behavior.
- If a specified tag does not exist anywhere in the dataset, return an error. Silently ignoring a typo would produce a training run with zero images. The error lists the existing tags as candidates.

### Processing order

```mermaid
flowchart TD
    A[Dataset images and their tags] --> B[Normalize tags]
    B --> C[Match require / any / exclude]
    C --> D{Zero matches?}
    D -- yes --> E[Error: stop and show candidate tags]
    D -- no --> F[Show counts: total, matched, excluded]
    F --> G[Apply max-samples limit]
    G --> H[Split into training and validation]
```

- Selection happens **before** the `max-samples` limit and the training/validation split. The limit counts from the start of the matched set.
- Validation data is also drawn from the matched set, so the validation split never contains images outside the condition.
- Counts are written to the log before training starts.

### Application to Touka Fashionpedia training

- Add `--require-category`, `--any-category`, and `--exclude-category` to the CLI. Each can be given multiple times.
- Category names come from the `name` field in the annotation file's `categories`. Users specify names, not `category_id` numbers.
- Matching is done when the per-image sample list is built in `FashionpediaTrainingDataset`. It does not change mask drawing (`_mask`).
- The existing `--max-samples` applies to the matched set.

Touka is a separate application running in its own venv, so it does not import the character registry code. Touka keeps its own copy of the same matching rule, and tests keep the two in agreement.

### Application to the character registry's tagged dataset

- Use each asset's `tags` from `read_tagged_dataset`. These tags are already split and normalized from the caption.
- The selection result is a list written for training input (pairs of image path and caption path).
- The consumer of that list is decided in the LoRA and SDXL stage. Until then, the scope ends at saving the selection list.

### Application to LoRA, SDXL training, and fine-tuning (later)

- LoRA, nuno SDXL training, and fine-tuning receive the same format as the selection list above as input.
- Each trainer reads captions only for the images in the list. Images outside the condition are never read.
- When they are implemented, they accept this list as input. This design fixes only the list format.

### Saving settings

- The condition (`require`, `any`, `exclude`, and the tags) is saved as processing settings, separate from GUI state (see [Processing Settings Contract](../settings_contract.md)).
- A saved condition can be loaded to reproduce the same selection.

### Staged implementation

1. Stage 1: implement the matching rule on the Touka side and add the CLI options for Fashionpedia training. Fix the rule with tests.
2. Stage 2: add saving of the selection list for the character registry's tagged dataset.
3. Stage 3: when LoRA training, nuno SDXL training, or fine-tuning is implemented, accept the selection list as input.
4. Stage 4: allow the condition to be set from the GUI.

### Test plan

- Matching: unit tests for `require`, `any`, `exclude`, an empty condition, and spelling variants (case, `_` vs space).
- Unknown tags: an error is returned, and it includes the candidate list.
- Zero matches: an error is returned and training does not start.
- Order: the limit and the split happen after selection, and validation data comes from the matched set.
- Touka rule: with shared test data, the Touka implementation and the character-registry implementation produce the same result.

### Completion criteria

- For stage 1 (Touka Fashionpedia training), `require`, `any`, and `exclude` work from the CLI.
- The matching count is shown before training, and training does not start when the count is zero.
- Specifying an unknown tag produces an error with a candidate list.
- The condition can be saved as processing settings, and reloading it produces the same selection.
- The tests above pass.

### Decisions and rationale

- One matching rule for all three paths: if the meaning of a condition differed per training, users could not predict the result.
- Unknown tags are an error: this prevents a typo from running a zero-image training.
- Selection runs before the limit and the split: this keeps both the limit and validation free of images outside the condition.
- Touka keeps its own matching code: it runs as a separate application in a different venv, and the repository's boundary rules forbid importing across applications.
- Touka training does not use caption tags: its training already selects by annotations, and some images have no caption.
- Stage 1 is limited to Touka: it is the only training path that already has a working trainer, which keeps verification scope small.
