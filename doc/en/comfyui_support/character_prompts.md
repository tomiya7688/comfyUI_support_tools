# Character Prompt Organization and Enhancement Design

[日本語](../../comfyui_support/character_prompts.md) | [Distribution presets](distribution_presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: For the distributed wildcards, organize character prompts by work (series), split them into without-outfit and with-outfit versions, and strengthen them based on research. LoRA specifications are not included.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [Distribution presets](distribution_presets.md)
- Related: [ComfyUI support layer design](overview.md), Character Registry [tag intake](../../character_registry/tag_intake.md)

## Background and scope

- Problem: The original character wildcards (`anime_character`, `anime_character_lora`, `character_with_lora`, and others) are not consistently classified by work, and contain duplicates and spelling variants. Whether outfits are included also differs from file to file.
- In scope: the output format of character prompts, organization by work, separation into without-outfit and with-outfit versions, the enhancement procedure, and excluding LoRA specifications.
- Out of scope: changing the originals (the originals are never touched), generating character images, and details of excluding explicit material (handled in [Distribution presets](distribution_presets.md)).

## Excluding LoRA specifications

- What is excluded: LoRA-calling syntax such as `<lora:...>` and `<lyco:...>`.
- Unit of exclusion: only the syntax is removed and the rest of the line is kept. If a line becomes empty as a result, it is not written.
- Reason: LoRA names exist only in the local environment and do not exist where the preset is distributed.
- Also excluded: the LoRA-call wildcards that Character Registry generates in the user's environment are not distributed.
- In settings presets, items that point to a LoRA are removed for the same reason (this judgment is a proposal of this document and awaits the user's confirmation).

## Organization by work

### Output layout

The set is built from four kinds of files.

| Kind | File | Content |
| --- | --- | --- |
| Name list | `names.txt` | One character name per line, with the work name where needed (for example `name \(work\)`) |
| Character prompt | `<character-id>.base.txt` | Without outfit (the character's own features only) |
| Prompt + outfit | `<character-id>.outfit.txt` | With outfit (one line = own features + one outfit) |
| Random pick | `random.txt` | Randomly picks between the without-outfit and with-outfit versions |

```text
presets/wildcards/characters/
  names.txt                     # names of all characters (with work names)
  random.txt                    # picks one character uniformly from all
  random_by_series.txt          # picks a work uniformly, then one character in it
  <series-id>/
    _series.json                # work name (Japanese and English), aliases, tag notation
    names.txt                   # character names in the work
    random.txt                  # picks one character uniformly within the work
    <character-id>.base.txt     # without outfit
    <character-id>.outfit.txt   # with outfit
    <character-id>.meta.json    # outfit list, sources, coverage status
```

In `random.txt`, one character is one line. Each line chooses between that character's without-outfit and with-outfit files with `{...|...}`.

```text
{__characters/<series-id>/<character-id>.base__|__characters/<series-id>/<character-id>.outfit__}
```

References between files (`__name__`, `__folder/name__`) and the `{a|b}` syntax follow what the original wildcards use. Whether this repository's resolver (`wildcard_prompt_resolution`) handles the same syntax is unverified.

## Mapping from the original and removing bias

The original is already close to this structure. The mapping found in the investigation is as follows.

| Original (confirmed) | Handling in the distribution |
| --- | --- |
| `anime_character/<work>/<character>.txt` (108 work folders) | Split into `<series-id>/<character-id>.base.txt` and `.outfit.txt` |
| `anime_character_name.txt` (3211 lines; leading spaces, trailing commas, duplicates) | Tidy spaces and commas, merge duplicates, and write `names.txt` |
| `anime_character_hub.txt`, `many_prompt_character_hub.txt` | Replaced by `random.txt` |
| `anime_character/artist/` (90 files; not characters) | Removed from the character output (handled separately as artist names) |
| Work folders with no files (5, including Genshin) | Not output; listed in the report |

For distribution, bias from the author's personal taste is corrected as follows.

| Kind of bias | What was found in the original | Correction for distribution |
| --- | --- | --- |
| Which characters get picked | `anime_character_hub.txt` weights by repeating lines (up to 12 repeats), and `favorite_character_tier0` to `tier3` (446 lines in total) are used as favorite tiers | One line per character, picked uniformly. The favorite tiers are not distributed |
| Characters per work | File counts per work differ widely (maximum 27, minimum 0) | Provide both `random.txt` (proportional to character count) and `random_by_series.txt` (uniform over works) |
| Body-shape specifications | Character files list height and weight sentences and chest and waist size tags that contradict each other | Keep only what official settings confirm and remove unconfirmed body-shape tags |
| Outfits | `anime_character_hub.txt` adds outfits from the author's `__clothes__` list | The distributed with-outfit files (`.outfit.txt`) are built from the character's outfits in the work. A generic outfit list is separated into its own wildcard |

The bias removal is reported in the diff report as counts per kind of change (weight equalization, body-shape tag removal, and so on).

### How works are classified

1. Detect the work: if a character tag has the form `name_(work)`, the text in parentheses is the work. Otherwise, infer it from the original folder and file names.
2. Unify work IDs: collect spelling variants of a work name (Japanese, English, abbreviations) as aliases in `_series.json`, and unify work IDs to lowercase letters and underscores.
3. Merge duplicates: if the same character appears in several files, merge them into one and list the merge in the report.
4. Undeterminable items: place them in `unsorted/`, isolate them, and do not publish them. List them in the report.

## Separating without-outfit and with-outfit

The existing `classify_caption_tag` (a public Character Registry API) divides tags into `identity`, `outfit`, `context`, and `unclassified`. That classification is used here.

| Output | Categories included | Use |
| --- | --- | --- |
| `.base.txt` (without outfit) | `identity` | When the outfit is specified by another wildcard |
| `.outfit.txt` (with outfit) | `identity` and `outfit` | When generating in the character's typical outfit |
| Not included | `context` (pose, background, composition, ...) | Scenes are specified by other wildcards |
| Ask the user | `unclassified` | Listed in the report, not included automatically |

## Outfit coverage

Every outfit that appears in the work is covered, as far as it can be confirmed.

- `.outfit.txt` has one outfit per line. Each line is the character's own features plus that one outfit. The standard outfit comes first.
- `.meta.json` records, per outfit, the name, where it appears (the source within the work), and its status: confirmed or unconfirmed.
- As the coverage status, record the number of confirmed outfits and the number of outfits found by research. A character whose coverage cannot be confirmed is marked "incomplete", and only the confirmed outfits are written.
- Research outfits from public official information and reference materials first. Adopt the tags of a found outfit only if they pass the verification in the [enhancement procedure](#enhancement-procedure).
- One outfit corresponds to a Character Registry `OutfitProfile`. The standard outfit corresponds to `default_outfit_id`.

## Enhancement procedure

"Enhancement" means filling gaps or fixing errors in the information that identifies a character, based on research.

```mermaid
flowchart LR
    SRC[("original characters<br/>(read-only)")] --> PARSE["1. classify and normalize"]
    PARSE --> GAP["2. detect gaps"]
    GAP --> RESEARCH["3. fill by research"]
    RESEARCH --> VERIFY["4. verify"]
    VERIFY --> REPORT["5. diff report"]
    REPORT --> REVIEW{"6. user review"}
    REVIEW -->|approved| OUT[("presets/wildcards/characters/")]
```

1. Classify and normalize: classify tags and tidy duplicates and spelling variants. Put the important features (hair color and style, eye color, distinctive traits) first.
2. Detect gaps: find characters that lack items needed for identification, such as hair color or eye color.
3. Fill by research: the following may be used as aids (permitted by the user).
   - Research of public information (official work information, public tag dictionaries)
   - The repository's tagging features (Folder Tagger, Character Registry intake processing)
   - Data collection features and prompt extraction features
4. Verify: adopt only what passes verification.
   - An added tag exists in the tag dictionary or in the vocabulary of the tagger output.
   - When reference images exist, it does not contradict the tagging result.
   - The source (where it was researched and the date) is recorded in the report.
5. Diff report: show additions, removals, and reordering per character.
6. User review: nothing is written until approved.

Automatic research and completion can be wrong. Completion without evidence is therefore not adopted, and the diff report review is never skipped.

## Failure and operations

| Failure | Response |
| --- | --- |
| Research finds no information | Do not fill; write the entry as is and mark it "not completed" in the report |
| A completion fails verification | Do not adopt it |
| The work cannot be determined | Isolate in `unsorted/` |
| LoRA syntax remains | Stop the output and report the line |

## Validation

- Normal cases: with a small test original, entries are placed per work, `.base.txt` has no outfit tags, `.outfit.txt` has outfit tags, and no LoRA syntax is in the output.
- Error cases: undeterminable work, `unclassified` tags, contradictory research results, and a changed original are each handled safely.
- Done when: enhancement on the real originals and the review of the diff report are done by the user. Until then, enhanced content is unverified.

## Open questions

1. The naming rule for work IDs and a mapping table to existing folder names.
2. An allowlist of research sources (the scope of public information).
3. How outfits are named and the rule for merging different spellings of the same outfit.
