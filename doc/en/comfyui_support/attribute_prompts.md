# Generic Attribute Wildcard Design

[日本語](../../comfyui_support/attribute_prompts.md) | [Distribution presets](distribution_presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Prepare generic wildcards such as outfits, expressions, hair, eyes, accessories, colors, backgrounds, and camera for distribution, with less bias and fewer duplicates.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [Distribution presets](distribution_presets.md)
- Related: [Common rules for bias and duplicates](distribution_presets.md#common-rules-for-bias-and-duplicates), [Character prompts](character_prompts.md)

## Background and scope

- In scope: generic files directly under the original (`clothes.txt`, `expression.txt`, `colors.txt`, and so on) and the `clothes/` and `expression/` folders.
- Out of scope: per-character material ([Character prompts](character_prompts.md)), art styles ([Style prompts](style_prompts.md)), and the `many_prompt` family ([Many prompt pack](many_prompt.md)).

## State of the original (confirmed)

Line counts exclude blank lines. "Distinct lines" counts identical lines once.

| File | Lines | Distinct lines | Maximum repeats | Note |
| --- | --- | --- | --- | --- |
| `clothes.txt` | 2005 | 1790 | 41 | Large outfit list |
| `expression.txt` | 369 | 200 | 34 | Expressions. Nearly half are duplicates |
| `colors.txt` | 315 | 282 | 7 | Colors |
| `backgrounds.txt` | 576 | 544 | 5 | Backgrounds |
| `girls_body.txt` | 20 | 10 | 11 | Body types. Weighted by repetition |
| `eyes_color.txt` | 219 | 194 | 2 | Eye colors |
| `girl_hairstyle.txt` | 121 | 119 | 2 | Hairstyles |
| `clothes/` (folder) | 1353 (69 files) | not measured | not measured | Per-part files (`belt.txt`, `boots.txt`, ...) |
| `expression/` (folder) | 253 (16 files) | not measured | not measured | Expression parts (mouth, eyes, eyebrows, ...) |

## Classification

| Class | Example files | Handling |
| --- | --- | --- |
| Included | Outfits, expressions, hairstyles, hair color, eye color, accessories, colors, backgrounds, places, camera, gaze, lighting | Distributed after applying the [common rules](distribution_presets.md#common-rules-for-bias-and-duplicates) |
| Included with conditions | Poses | Distributed after removing only explicit lines |
| Not included initially | Generic lists that specify body type or age (`girls_body.txt`, `girls_old.txt`, body-size lists) | Personal taste shows strongly. The original combines age specifications with adult-oriented content, so they are left out on the safe side. They are not distributed until the user reviews them |

## Changes for distribution

1. Remove duplicates: keep one copy of identical lines, for example `clothes.txt` from 2005 to 1790 lines and `expression.txt` from 369 to 200 lines.
2. No weighting by repetition: stop repeats of up to 41 or 34 times and use one line per item.
3. Normalize colors and spelling: tidy whitespace, trailing commas, and letter case.
4. Remove explicit lines: following the rules in [Distribution presets](distribution_presets.md), remove only the matching lines.
5. Keep the per-part structure: keep the per-part file layout of `clothes/` and `expression/`. Distribution names are ASCII English names (original file names include Japanese and Chinese).

## Output layout

```text
presets/wildcards/attributes/
  clothes/                      # outfits (per-part files + one overall list)
  expression/                   # expressions (per-part files + one overall list)
  hair.txt                      # hairstyles
  hair_color.txt                # hair colors
  eyes_color.txt                # eye colors
  accessories.txt               # accessories
  colors.txt                    # colors
  background.txt                # backgrounds
  place.txt                     # places
  camera.txt                    # camera angles
  gaze.txt                      # gaze
  lighting.txt                  # lighting
```

## Failure and operations

| Failure | Response |
| --- | --- |
| The count drops sharply after removing duplicates | Show the counts in the report and let the user check |
| A per-part file name cannot be converted to an English name | Do not output until the user decides the name (list it in the report) |
| An empty file (the original `hats.txt` has 0 lines) | Do not output; list it in the report |

## Validation

- Normal cases: with a small test original, duplicates become one, there is no weighting by repetition, and distribution names are ASCII.
- Error cases: empty files, reference-only lines, and encoding differences are handled safely.
- Done when: running on the real original and reviewing the diff report are done by the user. Until then, output made from the real original is unverified.

## Open questions

1. How to handle the lists marked "not included initially" after the user reviews them.
2. Measuring duplicates and bias in the per-part files of `clothes/` and `expression/` (not measured).
3. Whether the 1790 lines of `clothes.txt` overlap with the per-part `clothes/` content.
