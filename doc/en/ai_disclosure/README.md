# EU AI Act Transparency Assist: Disclosure Sidecar (Stage 1)

[日本語](../../ai_disclosure/README.md)

## Summary

As stage 1 of Issue #386, this provides a pure function and data types that deterministically build the content of a disclosure sidecar JSON from generation information (generator tool name, model name, generation time, opt-in state). When opt-in is disabled, no sidecar is created. C2PA signing, embedding into images, and writing files are handled in later stages. This feature does not guarantee compliance with EU law; it only helps create technical disclosure metadata.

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

- `tests/test_ai_disclosure_sidecar.py`: no output when opt-out (no validation either), each field when opt-in, JST to UTC conversion, omitted model name, rejection of wrong types, empty values, and naive datetimes, rejection of path-like values, no personal-data markers or extra keys, and the same input giving the same result.

## Later stages

- Creating and signing C2PA Content Credentials manifests, and embedding them into images.
- Writing sidecar files, and carrying over existing provenance from inputs.
- Vocabulary tracking law and standard updates is managed on the adapter side (not hard-coded in this stage).
