# License and Notice Management for Bundled Items (Phase 1)

[日本語](../../bundled_license/README.md)

## Summary

This is the pure logic for the license information of built-in AI models and third-party binaries (Issue #233). It expresses that information with a shared data type, validates the inventory, and deterministically generates the notice text. Phase 1 does not handle automatic file acquisition or distribution. No existing file is changed.

## Scope

| Item | Handling in this phase |
| --- | --- |
| License information for one bundled item (`BundledLicenseEntry`) | Implemented (`shared/bundled_license.py`) |
| Creating from a mapping and detecting missing required fields | Implemented (`from_mapping`) |
| Inventory validation (missing, invalid values, duplicate names) | Implemented (`validate_bundled_license_inventory`) |
| Deterministic generation of the notice text | Implemented (`build_notice_text`) |
| Fetching, distributing, or bundling model/binary files | Out of scope (later phase) |
| Connection to existing bundling processes or config files | Out of scope (existing files are not changed) |

## Data type

`BundledLicenseEntry` (immutable) has the following fields.

| Field | Type | Condition |
| --- | --- | --- |
| `name` | string | Not empty (judged after ignoring leading and trailing spaces) |
| `version` | string | Not empty |
| `license_name` | string | Not empty |
| `redistributable` | bool | Distribution permission. `True` means redistributable |
| `notice_text` | string | Not empty. Multiple lines allowed |

Non-bool values are rejected for `redistributable`, so that a string such as `"false"` is never mistaken for permission to distribute.

## Inventory validation

- `validate_bundled_license_inventory` takes a sequence of mappings.
- It reports, per item, missing required fields (`name`, `version`, `license_name`, `redistributable`, `notice_text`) and invalid values.
- Among valid items, it reports duplicates whose normalized name key matches (leading and trailing spaces removed, case-insensitive).
- It does not stop at the first problem. It collects all problems and raises `ValueError`. If there are no problems, it returns the entries in input order.

## Notice text generation

- `build_notice_text` builds a Markdown notice text from a sequence of bundled items.
- It sorts by the normalized name key, so the input order does not matter. The same set of items always yields the same string.
- For each item it outputs a heading (name and version), the license name, distribution (allowed / not allowed), and the notice (all lines, indented).
- When there are no items, it returns a fixed message.
- Duplicate names are rejected, because the notice-to-item correspondence would not be unique.

## Determinism and side effects

- Does not depend on random numbers, time, or external state.
- Input bundled-item information is immutable and is not modified.
- Performs no file reads or writes and no network access.

## Tests

- `tests/test_bundled_license.py`: detection of missing required fields, detection of duplicate names (ignoring case and spaces), reporting of all problems together, the same notice for the same input, and independence from input order.

## Later phases

- Fetching the actual bundled files, distributing them, and bundling notice files are handled in a later phase.
