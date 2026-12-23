# Anime / Illustration Txt2Img (family presets, prompt conversion, LoRA-compatible routing)

[日本語](../../anime_txt2img/README.md)

## Summary

Anime / Illustration generation is handled as an independent capability with model-family prompt policies and LoRA compatibility, not as a plain style preset on a general T2I model. Stage 1 implements only **pure logic and data** with no model loading. The targets are Animagine XL 4.0, Illustrious XL v2, and NoobAI XL, plus a generic natural-language family used for comparison. Per-family differences are kept as data in `family_presets.py`, not scattered in code. The implementation lives in `src/comfyui_support_tools/shared/anime_txt2img/` and corresponds to Issue #350.

> Values (CFG, steps, sampler), quality tags, rating tags, and license text are **initial values and unverified**. Checking them against each model card is part of stage 2 or later. The stage 1 completion report treats them as "not confirmed".

## Stage 1 scope

| Item | In stage 1 | Status |
| --- | --- | --- |
| Family preset data model (`AnimeFamilyPreset`) | Yes | Implemented |
| Family registry (`FAMILY_PRESETS`, ID list and lookup) | Yes | Implemented |
| Prompt conversion (tag normalization, quality-tag placement, rating and natural-language exclusion, negative merge) | Yes | Implemented |
| LoRA-compatible routing (explicit choice and required LoRA, no rerouting to an incompatible family) | Yes | Implemented |
| Unit tests | Yes | `tests/test_anime_txt2img_stage1.py` |

## Out of scope (later stages)

- Model loading, GPU inference, and real-image checks (not confirmed).
- Pony-compatible prompt policy (among the Issue candidates, not registered in stage 1).
- Routing priority using quality, benchmark, and speed (stage 1 routing uses only three rules: explicit choice, required LoRA, first candidate).
- Rules where Character and Background use cases get different recommendations (connection to Character Generator #84 and Landscape #56/#82).
- Benchmark (per-use-case set, comparison that accounts for family-specific prompt policy).
- Saving user overrides and wiring to UI. No UI hard-coding.
- Separate management of training / LoRA base.
- Changes to the existing Router (Issue #348 / PR #540) and presets (Issue #349). This stage does not touch them.

## Data model: AnimeFamilyPreset

| Field | Meaning |
| --- | --- |
| `family_id` | Stable ID (e.g. `animagine_xl_4`). Used for LoRA compatibility and explicit choice |
| `display_name` / `lineage` | Display name and lineage description |
| `native_resolution` | Native resolution (width, height) |
| `quality_tags` / `quality_position` | Quality tags and placement (`prefix` = first, `suffix` = last) |
| `negative_base_tags` | Family default negative tags |
| `rating_tags` | Usable rating tags. Empty means rating is unsupported |
| `natural_language_supported` | Whether natural-language prompts are accepted |
| `cfg_range` / `steps_range` | Recommended CFG and step count range (min, max) |
| `recommended_sampler` | Recommended sampler name |
| `license_text` | License text (to be checked against the model card) |
| `data_status` | Verification state of values and tags. Stage 1 uses `initial_unverified` |

An invalid quality-tag position, an inverted range, or an empty ID raises `ValueError`. Presets are `frozen` and cannot be changed after creation.

## Prompt conversion: build_anime_prompt

It converts a `PromptIntent` (tags, natural language, rating, whether to add quality tags, extra negatives) into a `PromptResult` (positive, negative, warnings) according to the family preset.

1. Tags are whitespace-normalized and lowercased, with empty and duplicate entries removed. The user's order is kept.
2. If the family does not support rating, it is dropped with a warning. A value not in the allowed list raises `ValueError`.
3. If the family does not support natural language, it is dropped with a warning.
4. Quality tags are placed first or last according to the preset's `quality_position`. Rating goes first.
5. Negative is the family default followed by the user's extra negatives, with duplicates removed.
6. If the same tag appears in both positive and negative, it is kept and a warning is emitted.

Because prompts are not reused across models, the same input yields a different string per family.

## LoRA-compatible routing: route_family

It takes a `RoutingRequest` (explicit family, required LoRAs, candidates) and returns a `RoutingDecision` (chosen family, reason, rejected families).

1. Candidates default to all families in registration order. Unregistered IDs raise `ValueError`.
2. If an explicit family is given and it is compatible with all required LoRAs, it is chosen.
3. If the explicit family is incompatible, it is not chosen and **no other family is substituted**; the reason is returned (Acceptance: "do not route to an incompatible family when a LoRA is specified").
4. Without an explicit family, the first candidate compatible with all required LoRAs is chosen.
5. If no candidate is compatible, nothing is chosen (`family_id` is None) and the reason is returned.

## Acceptance status (Issue #350)

| Item | Stage 1 |
| --- | --- |
| Prompt can be converted per family policy | Achieved for the tag-based and generic families (values unverified) |
| No silent routing to an incompatible family when a LoRA is specified | Achieved (checked by tests) |
| General and anime models can be compared per use case | Not yet (benchmark is later) |
| Recommendations can differ for Character and Background use cases | Not yet (use-case rules are later) |
| No UI hard-coding needed when a family is updated | Foundation achieved (families are added as data) |
| Benchmark accounts for family-specific prompt policy | Not yet (later) |

## Verification

- Unit tests in `tests/test_anime_txt2img_stage1.py` (data validation, prompt conversion, routing).
- No model or GPU was used, so real-image quality and tag effectiveness are **not confirmed**.
