# Many prompt Pack Design

[日本語](../../comfyui_support/many_prompt.md) | [Distribution presets](distribution_presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Turn the original `many_prompt_by_artist/` into a distributable `many_prompt` pack that carries no creator names and splits the prompts into parts that can be mixed.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [Distribution presets](distribution_presets.md)
- Related: [Character prompts](character_prompts.md)

## Background and scope

- State of the original (confirmed): `many_prompt_by_artist/` has 88 files and about 119,000 lines. Each line is one finished prompt, and file names are person names or poster IDs (for example `Curly_Brace-7084577.txt`). Lines contain references to other wildcards such as `__illust_styles__`.
- Problems: person names remain in file names, and prompts are fixed as finished lines that cannot be recombined.
- In scope: the `many_prompt` pack built from `many_prompt_by_artist/`.
- Out of scope: changing the original, and how `many_prompt_by_character/`, `many_prompt_by_manga/`, and `manyprompt_by_past/` are handled (see open questions).

## Policy

Following the user's instruction, three things are done.

1. Rename: the pack is named `many_prompt`. Creator names (file names) are not carried over.
2. Remove creator names: person names and IDs derived from file names are left nowhere in the distribution.
3. Split and mix: prompts are split into parts, and the parts from all files are gathered in one place so they can be mixed.

Pooling parts from all files and removing duplicates makes it harder to reconstruct a single original prompt or the original file ordering from the output.

## How it is made

```mermaid
flowchart LR
    SRC[("original<br/>many_prompt_by_artist/<br/>(read-only)")] --> F["1. exclusion for publication<br/>explicit lines, LoRA syntax"]
    F --> R["2. reference cleanup<br/>drop unpublished references"]
    R --> S["3. split into parts<br/>TagCategorySplitter"]
    S --> D["4. pool and deduplicate"]
    D --> M["5. build mixing lines"]
    M --> REPORT["6. diff report"]
    REPORT --> REVIEW{"7. user review"}
    REVIEW -->|approved| OUT[("presets/wildcards/many_prompt/")]
```

1. Exclusion for publication: following the rules in [Distribution presets](distribution_presets.md), remove explicit lines and LoRA syntax. This is done before splitting.
2. Reference cleanup: if a `__name__` in a line points to a wildcard that is not published, remove that reference.
3. Split into parts: use the existing `scripts/backend/tag_category_splitter.py` (`TagCategorySplitter`) to separate each line's tags.
4. Pool and deduplicate: combine the results of all files per part and keep one copy of identical lines.
5. Build mixing lines: create lines that combine parts into one prompt.
6. Diff report: show removed line counts, line counts per part after splitting, and duplicate counts.
7. User review: nothing is written until approved.

## Output layout

```text
presets/wildcards/many_prompt/
  character.txt                 # character tags
  clothes.txt                   # outfits
  pose.txt                      # poses
  expression.txt                # expressions
  background.txt                # backgrounds
  situation.txt                 # situations
  image_style.txt               # quality and art style
  pose_situation_expression.txt # pose, situation, and expression together
  mix.txt                       # combines the parts into one prompt
```

Example of `mix.txt` (syntax follows the original wildcards):

```text
__many_prompt/image_style__, __many_prompt/character__, __many_prompt/clothes__, __many_prompt/pose_situation_expression__, __many_prompt/background__
```

- Consistency: mixing independent parts can produce contradictory combinations (for example an outfit that does not fit the situation). Closely related parts are therefore offered together, such as `pose_situation_expression`.
- Personal-taste tags that the original hub hard-coded, such as `censored`, are not included in `mix.txt`.

## Failure and operations

| Failure | Response |
| --- | --- |
| Almost nothing remains after exclusion | Show the counts in the report and let the user decide whether to output the pack |
| Some tags fall into no part | Under the existing splitting rules they fall into "character"; the user checks this in the report |
| A person name or ID remains in line content | List it as a candidate in the report for the user to check |
| A reference does not resolve | Remove that reference |

## Validation

- Normal cases: with a small test original, output file names contain no person names or IDs, duplicates are removed, and no output line fully matches a single original prompt.
- Error cases: empty files, lines that are only references, lines with a single tag, and encoding differences are handled safely.
- Done when: running on the real original and reviewing the diff report are done by the user. Until then, output made from the real original is unverified.

## Open questions

1. The real original contains a lot of explicit material. How much remains after exclusion has not been measured yet (check it in the diff report).
2. Whether to apply the same procedure to `many_prompt_by_character/`, `many_prompt_by_manga/`, and `manyprompt_by_past/`.
3. Whether to include the existing `many_prompt/` folder of the original (`many_prompt_all.txt`, 81 lines) as input.
4. The existing splitter is keyword-based and limited in accuracy. Whether to replace it with more accurate classification (for example using a tag dictionary).
