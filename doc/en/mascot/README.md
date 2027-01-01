# Mascot Asset (data model and store)

[日本語](../../mascot/README.md)

## Summary

This is the foundation for defining non-human mascots such as ghosts, animals, and character goods by their shape, representative colors, material, expression, accessories, and variants. Each mascot is saved and reloaded under a stable ID that does not depend on its display name. Registration logic (create, update, rename, and reference image registration with palette extraction) is provided as pure functions (`shared/mascot_registration.py`). The registration UI (tkinter) is remaining work; this stage creates no widgets.

This is a separate registration unit from the person-oriented Character Registry ([#455](https://github.com/tomiya7688/comfyUI_support_tools/issues/455)). It holds no body, outfit, innerwear, or age fields, and the Character Registry is not changed.

## Scope

This covers stage 1 (data model and store), stage 2 (palette extraction, prompt builder, and the list of adopted items), and stage 4 (registration logic, without the UI) of Required in Issue #529.

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Data model (`MascotProfile` and related types) and JSON save/load | Done |
| 2 | Palette extraction (deterministic quantization), prompt builder, list of adopted items | Done |
| 3 | Settings dictionary recorded in the Run Manifest (not yet wired into the generation pipeline) | Done (dictionary only) |
| 4 | Registration logic (create, update, rename, reference image registration and palette extraction; pure functions) | This PR |
| 4 (rest) | Registration UI (tkinter; only calls the Store and the registration functions) | Not implemented (remaining work) |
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

## Stage 4: Registration logic (pure functions)

Registration is implemented in `shared/mascot_registration.py`. The caller saves the result with `MascotProfileStore`; these functions do no I/O of their own and take the time as an argument.

- `register_mascot_profile(existing, *, now, display_name, kind, form, material, expression, accessories, variants, negative_terms)`
  - If `existing` is `None`, this creates a new profile. It generates `mascot_id` once, sets the source to `manual`, and sets both creation and update times to `now`. The display name is required.
  - If `existing` is given, this updates it. `mascot_id`, the source, the creation time, and the palette are kept. Only the fields passed are replaced (omitted fields keep their existing values). The update time becomes `now`.
  - A rename is treated as a display name update. `mascot_id` does not change.
  - A `now` earlier than the creation time, or a naive (no timezone) time, raises `ValueError`.
  - There are no palette parameters and no person-oriented parameters. The palette is set only by reference image registration.
- `register_reference_image(profile, image_path, *, now, replace_palette, max_colors)`
  - It computes a reference image ID (`sha256-<64 hex digits>`, the same format as `CharacterReferenceImage`) from the SHA-256 of the image bytes, and adds it to `reference_image_ids`. The image is not copied.
  - The palette is set from `extract_palette_from_image` for this image only when no palette exists yet, or when `replace_palette=True`. For a second image, the existing palette is kept. (A rule for merging colors from several images is not defined at this stage.)
  - Registering the same image again returns the same content when `replace_palette=False`.
  - A missing path raises `FileNotFoundError`. Empty content, or content that cannot be read as an image, raises `ValueError`.
- `reference_image_id_for_bytes(data)`: a pure function that builds a reference image ID from bytes. Empty bytes raise `ValueError`.

Every function returns the same result for the same input and the same `now` (`register_reference_image` depends only on the image content).

### Remaining work (outside this stage)

- Registration UI (tkinter): a screen where kind, form, material, expression, and accessories are entered as choices and free text. It holds no logic and only calls `MascotProfileStore` and the functions above (EXT003 compliant). The screen has no manual color entry.
- The caller that combines registration and `MascotProfileStore.save`.
- An operation to re-extract the palette (calling `replace_palette=True` from the UI).

## Unverified items

- Real generation and display are not verified. Generation runs in a GPU environment, and it is not checked in the cloud.
- Palette extraction is checked for determinism and the top-N limit by tests. Whether the result looks right on real images is not verified (to be checked with generation in a GPU environment).
