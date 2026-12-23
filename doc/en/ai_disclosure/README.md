# EU AI Act Transparency Assist: Disclosure Sidecar (Stage 1)

[日本語](../../ai_disclosure/README.md)

## Summary

As stage 1 of Issue #386, this provides a pure function and data types that deterministically build the content of a disclosure sidecar JSON from generation information (generator tool name, model name, generation time, opt-in state). When opt-in is disabled, no sidecar is created. C2PA signing, embedding into images, and writing files are handled in later stages. This feature does not guarantee compliance with EU law; it only helps create technical disclosure metadata.

Stage 2 adds a pure function that checks whether an existing sidecar is consistent with the generation information (see "Stage 2" below).

## Scope

| Item | Handling in this stage |
| --- | --- |
| Generation input type (`AiGenerationInfo`) | Implemented (`shared/ai_disclosure_sidecar.py`) |
| Sidecar content decision (`build_disclosure_sidecar`) | Implemented |
| JSON string serialization (`serialize_disclosure_sidecar`) | Implemented (does not write files) |
| No sidecar when opt-out | Implemented (returns `None`) |
| C2PA signing and manifest embedding | Out of scope (later stage) |
| Metadata embedding into images/video (XMP/EXIF, etc.) | Out of scope (later stage) |
| Writing sidecar files, carrying over existing provenance | Out of scope (later stage) |
| UI, default changes, changes to existing generation/export flow | Out of scope (normal use is unchanged) |

## Input and output

- Input `AiGenerationInfo` (immutable):
  - `tool_name`: generator tool name (must not be empty, at most 128 characters).
  - `model_name`: model name (optional; `None` means not specified). Must not be empty, at most 128 characters.
  - `generated_at`: timezone-aware `datetime`.
  - `opt_in`: opt-in state for disclosure assistance (boolean).
- Output `DisclosureSidecar` (immutable):
  - `schema` is `comfyui-support-tools.ai-disclosure-sidecar`, `schema_version` is `1`.
  - `ai_generated` is always `true`.
  - `generator_tool`, `model_name`, `generated_at_utc` (UTC, whole seconds, e.g. `2026-01-02T03:04:05Z`).

## Rules

- **Opt-out**: if `opt_in` is `False`, returns `None` and does not validate the other inputs. Normal generation and export are unchanged.
- **Personal information**: output fields are fixed to the list above and there are no free-form fields. `tool_name` and `model_name` reject values containing `\`, `/`, `:`, or `~` (values that look like paths, drive letters, or home markers). Callers pass names only.
- **Determinism**: the same input always gives the same result. Time, environment variables, and the file system are not read. The JSON has fixed key order and a trailing newline.
- **No side effects**: no processing at import time and no file I/O.

## Tests

- `tests/test_ai_disclosure_check.py` (stage 2): opt-out/opt-in checks, JSON shape issues, field set and value mismatches including type, fixed report order, the same input giving the same result, and rejection of invalid generation information.
- `tests/test_ai_disclosure_sidecar.py`: no output when opt-out (no validation either), each field when opt-in, JST to UTC conversion, omitted model name, rejection of wrong types, empty values, and naive datetimes, rejection of path-like values, no personal-data markers or extra keys, and the same input giving the same result.

## Stage 2: Sidecar consistency verification (pure function)

Stage 2 adds the pure function `verify_disclosure_sidecar` (`shared/ai_disclosure_check.py`). It judges whether an already-created sidecar JSON string is consistent with the expected content derived from generation information. It does not handle files, networks, or signatures, and the same input always gives the same result. The result reflects technical consistency only and does not mean compliance with any law.

| Item | Handling in this stage |
| --- | --- |
| Check when opt-out | Implemented. No sidecar is the correct state; a sidecar is inconsistent |
| Check when opt-in | Implemented. A missing sidecar is inconsistent |
| JSON shape check | Implemented. JSON parse failure, non-object, and duplicate keys are inconsistent |
| Field set and value match | Implemented. Missing/extra keys and value mismatches (including type) are reported |
| Signature/manifest verification, file reading | Out of scope (later stage) |

- Input: `AiGenerationInfo` and the sidecar JSON string to verify (`None` if absent).
- Output `SidecarCheckResult` (immutable): `ok` (no inconsistency found) and `issues` (a sequence of `SidecarCheckIssue`, fixed in check order).
- `SidecarCheckIssue` holds only `code` (fixed code) and `field` (field name; empty string when there is no target field). Expected or actual values are not reported, so no personal data or long values are output.
- Types: JSON `true` and integer `1` are treated as different (types are compared strictly, e.g. `schema_version`).
- If the generation information violates the rules of `build_disclosure_sidecar`, a `ValueError` is raised before verification.

| Issue code | Meaning |
| --- | --- |
| `unexpected_sidecar` | Opt-out, but a sidecar exists |
| `missing_sidecar` | Opt-in, but no sidecar exists |
| `invalid_json` | Not readable as JSON |
| `duplicate_key` | The same key appears more than once |
| `not_object` | The JSON is not an object |
| `missing_field` | A required field is missing |
| `extra_field` | An unexpected field exists |
| `mismatch` | A field value (including type) does not match the generation information |

## Later stages

- Creating and signing C2PA Content Credentials manifests, embedding them into images, and verifying manifests.
- Writing sidecar files, and carrying over existing provenance from inputs.
- Vocabulary tracking law and standard updates is managed on the adapter side (not hard-coded in this stage).
- Consistency checks against existing provenance used as input.
