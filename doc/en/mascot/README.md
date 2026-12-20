# Mascot Asset (data model and store)

[日本語](../../mascot/README.md)

## Summary

This is the foundation for defining non-human mascots such as ghosts, animals, and character goods by their shape, representative colors, material, expression, accessories, and variants. Each mascot is saved and reloaded under a stable ID that does not depend on its display name. This stage provides only the data model (`shared/contracts`) and the JSON save/load store (`shared/mascot_profile_store.py`). Palette extraction, prompt expansion, generation wiring, and UI are handled in later stages.

This is a separate registration unit from the person-oriented Character Registry ([#455](https://github.com/tomiya7688/comfyUI_support_tools/issues/455)). It holds no body, outfit, innerwear, or age fields, and the Character Registry is not changed.

## Scope

This covers stage 1 of Required in Issue #529: the data model and store.

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Data model (`MascotProfile` and related types) and JSON save/load | This PR |
| 2 | Palette extraction (deterministic quantization), prompt builder, list of adopted items | Not implemented |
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

## Why there are no person-specific fields

Body, outfit, innerwear, and age have no meaning for a mascot, so the schema does not include them. The test `test_profile_has_no_person_specific_fields` checks that no field name contains these words.

## Unverified items

- Real generation and display are not verified. Generation runs in a GPU environment, and it is not checked in the cloud.
- The reproducibility of palette extraction will be checked in stage 2.
