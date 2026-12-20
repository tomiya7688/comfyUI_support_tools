# Mascot Asset (data model and store)

[日本語](../../mascot/README.md)

## Summary

This is the foundation for defining non-human mascots such as ghosts, animals, and character goods by their shape, representative colors, material, expression, accessories, and variants. Each mascot is saved and reloaded under a stable ID that does not depend on its display name. This stage provides only the data model (`shared/contracts`) and the JSON save/load store (`shared/mascot_profile_store.py`). Palette extraction, prompt expansion, generation wiring, and UI are handled in later stages.

This is a separate registration unit from the person-oriented Character Registry ([#455](https://github.com/tomiya7688/comfyUI_support_tools/issues/455)). It holds no body, outfit, innerwear, or age fields, and the Character Registry is not changed.

## Scope

This covers stage 1 (data model and store) and stage 2 (palette extraction, prompt builder, and the list of adopted items) of Required in Issue #529.

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Data model (`MascotProfile` and related types) and JSON save/load | Done |
| 2 | Palette extraction (deterministic quantization), prompt builder, list of adopted items | This PR |
| 3 | Connection to the generation pipeline (including recording in the Run Manifest) | Not implemented |
| 4 | Registration UI | Not implemented |
| 5 | Connection to training | Not implemented |

## Data model

`MascotProfile` is immutable (a frozen dataclass). Its primary key is `mascot_id`, generated once at creation with `create_mascot_id()`. Changing the display name does not change `mascot_id`.

| Field | Type | Content |
| --- | --- | --- |
| `mascot_id` | str | Stable ID. 1 to 64 characters of lowercase letters, digits, `-`, `_` |
| `display_name` | str | Display name. Must not be empty |
| `kind` | `MascotKind` | `ghost` / `animal` / `object` / `creature` / `other` (default `other`) |
| `form` | `MascotForm` | Outline and size impression (enumerated), limb count, presence of feet, free text |
| `palette` | tuple of `PaletteColor` | Representative colors. `#RRGGBB` (uppercase) and a ratio (greater than 0, up to 1). Up to 8 colors. Empty when unspecified |
| `material` | `MascotMaterial` | Finish (enumerated) and free text |
| `expression` | `MascotExpression` | Eye and mouth shape (enumerated) and free text |
| `accessories` | tuple of `MascotAccessory` | Accessories: name, position, and an optional reference image ID |
| `variants` | tuple of `MascotVariant` | Differences such as color, season, or pose variants: ID, name, and overridden fields |
| `reference_image_ids` | tuple of str | Reference image IDs (`sha256-<64 hex digits>`). Images are not copied |
| `negative_terms` | tuple of str | Elements to avoid |
| `provenance` | `MascotProvenance` | Source (`manual` / `imported`) and creation and update times (UTC with timezone) |

The allowed enumerated values are defined by the constants in code (for example `FORM_OUTLINE_VALUES`), which are the source of truth. An unspecified value is an empty string.

## Validation rules

The following inputs are rejected with `ValueError`:

- An empty or whitespace-only display name, or an invalid `mascot_id`
- A color code that is not `#RRGGBB`, a ratio that is 0 or less, greater than 1, or not finite, or more palette colors than the limit
- Duplicate `variant_id` values, or an invalid variant name or ID
- A malformed reference image ID or accessory reference ID, or an empty accessory name
- A timestamp without a timezone, an unknown source, or an enumerated value outside the allowed set

## Storage format

`MascotProfileStore` uses only the storage root that the caller passes in. It has no default storage location. A missing or empty `root` is rejected.

- The file name is `<mascot_id>.json`, and the content is JSON with `schema_version: 1`.
- Saving writes to a temporary file in the same directory, fsyncs it, and replaces the target with `os.replace`. If a failure happens midway, the existing file is kept and the temporary file is removed.
- On load, an unknown `schema_version`, broken JSON, or a mismatch between the file name and `mascot_id` raises an explicit error. Paths outside the root and symlinks are rejected.
- Missing fields are read with defaults (`palette` is empty, `kind` is `other`, `provenance.source` is `manual`, and other lists are empty). Creation and update times are not filled with defaults; a missing value is an error.

## Palette extraction (stage 2)

`extract_palette` (`shared/mascot_palette.py`) is a pure function that deterministically extracts representative colors from a sequence of pixels.

- Transparent pixels (alpha below `ignore_alpha_below`, default 128) are excluded.
- Each channel is quantized to `quantize_bits` (default 4 bits), and the center value of the bin is written as `#RRGGBB` (uppercase). The quantized value is the bin index (the high bits kept) times the bin width plus half the bin width (for 4 bits, bin index × 16 + 8).
- Frequency is expressed as the ratio of valid pixels. Sorting is by frequency descending, and ties are ordered by color code ascending. The result does not depend on input order.
- Only the top `max_colors` colors are returned. `max_colors` must be 1 or more and at most `MAX_PALETTE_COLORS` (8); any other value raises `ValueError`.
- If there are zero valid pixels (empty input or fully transparent), an empty tuple is returned.

`extract_palette_from_image` (`shared/mascot_palette_image.py`) is a thin adapter. It opens the image with Pillow, converts it to a sequence of RGBA pixels, and passes them to `extract_palette`. Pillow is imported inside the function. A missing path raises `FileNotFoundError`. The path is made absolute with `resolve()` before the check.

## Prompt expansion (stage 2)

`build_mascot_prompt(profile, variant_id=None, *, include_palette=True, max_palette_colors=3)` (`shared/mascot_prompt_builder.py`) is a pure function that returns a `MascotPromptResult` (`prompt`, `negative_prompt`, `adopted`). The processing order is fixed as follows.

1. `kind`
2. `form` (outline, size_impression, limb_count, has_feet, description in that order)
3. `palette` (frequency descending, ties by color code ascending; the top `max_palette_colors` colors, as `#RRGGBB`)
4. `material` (finish, then description)
5. `expression` (eyes, mouth, description in that order)
6. Accessories (registration order, not sorted by name)
7. Notes (the variant's season and pose)

- Enumerated values are converted to a fixed English vocabulary (for example, `cel_shaded` becomes `cel shading`). A value that is not in the table is used as free text as is.
- When `variant_id` is given, that variant's palette, material, and expression override the profile's values. The variant's season and pose are added to the notes. An unknown `variant_id` raises `ValueError`.
- Free text that contains person-oriented words (such as body, outfit, underwear, or age) is not adopted as a tag, and is not kept in the adopted list either.
- `negative_prompt` joins `negative_terms` in registration order with `, `. This field is not subject to the person-word exclusion.
- The same input always returns the same `prompt`, `negative_prompt`, and `adopted`.
- Generation parameters (size, steps, and so on) are not handled here. The Generation Parameter Resolver (#442) is responsible for them.

## Recording adopted items

`adopted` is the list of `AdoptedItem` values (`contracts/mascot_prompt.py`) that were used in the prompt, in adoption order.

| Field | Content |
| --- | --- |
| `field` | Item name (for example `kind`, `form.outline`, `palette`, `material`, `expression.eyes`, `accessory:<name>`) |
| `value` | The value placed into the prompt (after conversion; representative colors are `#RRGGBB`) |
| `source` | `profile` (the mascot itself) or `variant:<variant_id>` (override and notes from a variant) |

## Why there are no person-specific fields

Body, outfit, innerwear, and age have no meaning for a mascot, so the schema does not include them. The test `test_profile_has_no_person_specific_fields` checks that no field name contains these words.

## Stage 3: Run Manifest recording

`mascot_settings_for_manifest(mascot_id, variant_id, prompt_result)` (`shared/mascot_run_record.py`) is a pure function that returns the dictionary put into `RunManifest.settings` (`contracts/run_manifest.py`). It does not mutate its inputs.

| Key | Content |
| --- | --- |
| `mascot_id` | Mascot ID (an empty or whitespace-only value raises `ValueError`) |
| `variant_id` | Variant ID (when not given, it stays `None`) |
| `mascot_prompt` | The expanded prompt (`prompt`) |
| `mascot_negative_prompt` | The negative prompt (`negative_prompt`) |
| `mascot_expansion` | List of adopted items. Keeps adoption order and holds `field`, `text`, and `source` |

- The returned dictionary contains only JSON-serializable values. It has no person-oriented keys.
- Wiring into the generation pipeline (the call site that records this) is not done in this unit. It needs the Generation Parameter Resolver (#442).

## Unverified items

- Real generation and display are not verified. Generation runs in a GPU environment, and it is not checked in the cloud.
- Palette extraction is checked for determinism and the top-N limit by tests. Whether the result looks right on real images is not verified (to be checked with generation in a GPU environment).
