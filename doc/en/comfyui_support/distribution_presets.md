# Distribution Preset Design (Workflows, Wildcards, Settings)

[日本語](../../comfyui_support/distribution_presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Ship workflow presets, wildcard presets, and settings presets as part of the repository and the distribution. Wildcard presets are made by copying only the parts that may be published from the originals.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [ComfyUI support layer design](overview.md)
- Child documents: [Character prompt organization and enhancement](character_prompts.md), [Many prompt pack](many_prompt.md), [Style prompts](style_prompts.md), [Generic attribute wildcards](attribute_prompts.md)
- Related: [Practical workflow presets](presets.md), [Automatic environment setup](environment_setup.md), [Weighted wildcard lines](../wildcard-weighted-lines.md)

## Background and scope

- Problem: Wildcards and settings exist only on the user's machine and are not in the distribution. There is also no safe procedure to extract what may be published.
- In scope: the layout of the three preset kinds, how wildcards are prepared for publication, how settings presets are made, and bundling into the distribution.
- Out of scope: changing the original wildcards or original settings, deciding whether something may be published (the user decides), and designing the content of individual wildcards.

## The three preset kinds

| Kind | Original location (local, outside Git) | Distribution location |
| --- | --- | --- |
| Workflow presets | The user's `flows/` | `presets/workflows/<id>/` ([details](presets.md)) |
| Wildcard presets | `wildcards/` | `presets/wildcards/<pack-id>/` |
| Settings presets | `user_data/input/preset/` | `presets/settings/<id>.json` |

`presets/manifest.json` records the list of all presets, versions, and SHA256 values. The distribution files (PyInstaller onedir) also include `presets/`.

## Wildcard presets

### Basic policy

- The original `wildcards/` is used read-only: never changed, deleted, or moved.
- The publishable version is made by copying selected content from the original into a separate place (`presets/wildcards/`).
- Most of the original is the user's own, so by default the whole original is in scope and anything on the exclusion list is removed.
- The initial content of the exclusion list is given in [Initial exclusion list](#initial-exclusion-list).

### What may be published

Examples of kinds the user has specified as publishable:

- Character prompts and random-character-creator material
- Character settings, outfits, expressions, and similar content

Character prompts are organized by work, split into without-outfit and with-outfit versions, and strengthened by research ([Character prompts](character_prompts.md)). LoRA specifications are removed from everything that is published.

Within adult-oriented content, explicit material is excluded from publication. Only the matching lines are removed, not the whole file. The remaining lines of the same file are published.

Lists of artist names are included in what may be published.

Collections originally distributed by third parties are excluded from publication. Clear cases go on the exclusion list, and items of unknown origin go on a review list. For review-list items, the user decides in the diff report.

### How it is made (Wildcard Publisher)

```mermaid
flowchart LR
    SRC[("original<br/>wildcards/ (read-only)")] --> LIST["1. build candidate list"]
    LIST --> ALLOW["2. apply exclusion and review lists<br/>edited by the user"]
    ALLOW --> FILTER["3. exclude per line"]
    FILTER --> REPORT["4. diff report"]
    REPORT --> REVIEW{"5. user review"}
    REVIEW -->|approved| OUT[("presets/wildcards/<br/>copy is written")]
    REVIEW -->|fix| ALLOW
```

1. Candidate list: scan the original folders and files. Always exclude `.venv` and other runtime folders (their presence inside the original was confirmed).
2. Exclusion and review lists: a settings file the user edits to name folders and files to exclude (exclusion list) and items whose origin needs checking (review list). Exclusion-list items are not included. Review-list items are not included until the user decides in the diff report.
3. Per-line exclusion: remove lines matching a vocabulary list the user manages. LoRA-calling syntax is also removed at this step (only the syntax is removed). The list is a settings file; this document does not write the words.
4. Diff report: for each file, show the kept and removed lines by count and content.
5. User review: nothing is written to `presets/` until the user approves.

Automatic exclusion is not perfect. The review of the diff report by the user is therefore never skipped.

### Reference consistency

A wildcard may refer to another wildcard. After lines are removed, check the following.

- References resolve inside the published set.
- If the referenced file is not published, list the lines containing that reference in the report as exclusion candidates.

The plan is to use the existing `scripts/backend/wildcard_reference_index.py`, but whether it fits this use is unverified.

### Confirming the original did not change

Compare the originals' file hashes before and after a run. If they differ, discard the result and stop. Output is deterministic: the same input and settings give the same output. Character encoding and line endings are kept as in the original.

## Common rules for bias and duplicates

These rules apply to every wildcard preset.

| Rule | Content |
| --- | --- |
| No weighting by repetition | Selection likelihood is not expressed by repeating the same line. By default one item is one line, picked uniformly. When weights are needed, state them in the existing weighted-line syntax |
| No personal tiers | Classifications that express personal taste, such as favorite tiers, are not distributed |
| Remove exact duplicates | Keep one copy of identical lines within and across files |
| Normalize spelling variants | Tidy differences in whitespace, trailing commas, and letter case |
| Handling count differences | For groups whose sizes differ widely, provide both a version that picks items uniformly and a version that picks in proportion to count |
| Record the changes | Put the number of changes per rule in the diff report |

Prompt emphasis syntax (such as `(tag:1.2)`) is part of the prompt, not a selection weight. It is not changed.

## Initial exclusion list

The initial exclusion list is `presets/wildcards/publisher_exclude.json`. It is based on names, README statements, and the naming style of distribution sites; the content was not read. Only items with clear evidence are excluded, and weaker cases go on the review list.

| Group | Items | Evidence |
| --- | --- | --- |
| Exclude | `artists/` | Its README says it was part of another collection |
| Exclude | `BD/` | A folder name credits an author for reposted content |
| Exclude | `femalePosesWildcard400_v10/`, `ponyCharacters_v10/`, `danboorutagsRollForSDXL_dtr2024/`, `IllustriousGenshinGirls_ghenshinchara/` | Distribution-site naming style (version or year suffix) |
| Exclude | `waifugen15_*.txt`, `NAIwildcards_*.txt` | Names of distributed collections |
| Exclude | Chinese-named files (`人物-*.txt`, `构图-*.txt`, and so on) | Naming that is not the user's |
| Exclude | `.venv/`, `put wildcards here`, `shim` | Not wildcards |
| Exclude | `DanbooruTAG/`, `NAIV3/`, `AnimagineXLV3/`, `SDXL/`, `danbooru*.txt`, `novelai_*artist.txt`, `noobXL_characterfull.txt` | Model-name or service-name series that the user confirmed are not theirs |

Applied to the original as of 2026-12-01 (1960 files, not counting `.venv`), the exclusion list covers about 47% (914 files) and the remaining 53% (1046 files) is in scope. The review list is currently empty. Most of the exclusion is `DanbooruTAG/` (483 files) and `artists/` (322 files).

## Settings presets

- Original: the per-tab settings files (JSON) in `user_data/input/preset/`.
- Selected files are copied to `presets/settings/` for distribution. The original is not changed.
- Must not be included: local absolute paths, user names, URL credentials, tokens, and paths of personal images or inputs. They are detected at copy time, and the affected items are removed or reported to the user.
- Applying: distributed settings presets are shown as read-only "standard" entries. They are separate from the user's own presets and never overwrite them.

## Bundling into the distribution

- Include the repository's `presets/` in the PyInstaller onedir output (extend `tools/build/build_one_dir.py`).
- Verify with the SHA256 values in `presets/manifest.json` that the distribution matches the list.
- The user's local `wildcards/` and `user_data/` are not included in the distribution.

## Failure and operations

| Failure | Response |
| --- | --- |
| The original's hash changed between before and after a run | Discard the output, stop, and report the changed file |
| Listed in the exclusion or review list but missing in the original | Warn and do not continue (the user fixes the list) |
| A path or secret-looking value remains in a setting | Stop the copy and report the item |
| A reference does not resolve | List the line as an exclusion candidate in the report |

## Validation

- Normal cases: with a small test original, the copy follows the exclusion list and only the excluded lines are missing. The original's hash does not change.
- Error cases: original changes, secret-looking values, unresolved references, and encoding differences are each detected.
- Distribution: the distribution's `presets/` matches `manifest.json`.
- Done when: running on the real originals and reviewing the diff report are done by the user. Until then, output made from the real originals is recorded as unverified.

## Open questions

1. The user's decision on whether each review-list item is third-party.
2. The initial content of the vocabulary list and how it is updated (not written in this document).
3. The size limit of the distribution and whether wildcards are split into separate packs.
