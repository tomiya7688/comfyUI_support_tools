# Style Prompt Design

[日本語](../../comfyui_support/style_prompts.md) | [Distribution presets](distribution_presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Ship the original `illust_styles_by_artist/` and the `illust_styles.txt` that bundles it almost as they are, while reducing bias and duplicates.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [Distribution presets](distribution_presets.md)
- Related: [Common rules for bias and duplicates](distribution_presets.md#common-rules-for-bias-and-duplicates)

## Background and scope

- User decision: `illust_styles_by_artist/` may stay almost as it is. Artist names may be used.
- In scope: `illust_styles_by_artist/` (15 files) and `illust_styles.txt` (the bundling file).
- Out of scope: `illust_styles_byLora/` (not distributed because it contains LoRA-calling syntax).

## State of the original (confirmed)

| Item | Content |
| --- | --- |
| Structure | Small per-artist files (1 to 14 lines), the large `illust_styles_many.txt` (508 lines), and `illust_styles_artist_random.txt` |
| Notation | Each artist is written three ways: `style of <name>`, `<name> style`, and `<name>` |
| LoRA references | Each line has a reference to a LoRA wildcard such as `__illust_styles_byLora/<name>__` |
| Duplicates | Of 583 lines in total, only 373 differ. In `illust_styles_many.txt`, only 308 of 508 lines differ, with up to 25 repeats |
| Weighting bias | `illust_styles.txt` references `illust_styles_many` three times (making it more likely to be picked by repeating the reference) |

## Changes for distribution

Artist names are kept. Only these four changes are made.

1. Remove LoRA references: remove references such as `__illust_styles_byLora/...__`. Keep the rest (such as `style of <name>`). LoRA syntax is left nowhere in the distribution.
2. Remove duplicates: following the [common rules](distribution_presets.md#common-rules-for-bias-and-duplicates), keep one copy of identical lines. The up-to-25 repeats in `illust_styles_many.txt` also become one.
3. No weighting by repetition: stop repeating references in `illust_styles.txt` and reference each file once. To make something more likely, state the weight in the weighted-line syntax (the default is uniform).
4. Uniform pick per artist: artist files differ in line count, so provide `by_artist.txt`, which picks an artist uniformly. One line represents one artist. The existing count-proportional form (including `illust_styles_many.txt`) is also kept.

## Output layout

```text
presets/wildcards/illust_styles/
  by_artist.txt                 # picks an artist uniformly (one line = one artist)
  many.txt                      # count-proportional pick (deduplicated whole)
  artists/<artist-id>.txt       # per-artist notations (style of / style / name only)
```

## Failure and operations

| Failure | Response |
| --- | --- |
| A line becomes empty after removing references | Do not output the line |
| The count after removing duplicates is extremely small | Show the count in the report and let the user check |
| A line contains emphasis syntax (`(tag:1.2)`) | Keep the syntax unchanged |

## Validation

- Normal cases: with a small test original, no LoRA reference is in the output, duplicates become one, and `by_artist.txt` has one line per artist.
- Error cases: empty files, reference-only lines, and encoding differences are handled safely.
- Done when: running on the real original and reviewing the diff report are done by the user. Until then, output made from the real original is unverified.

## Open questions

1. Whether to keep all three notations per artist or reduce them to one representative (currently kept).
2. Whether `illust_styles_many.txt` contains artist names (its content has not been read).
