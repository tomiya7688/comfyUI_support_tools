# Run Manifest (Reproducible Execution Record)

## Summary
For each execution of every Application, a shared format records inputs, resolved settings, seeds, backend/model versions, outputs, warnings, failures, decisions, and lineage. The contract lives in `shared/contracts/run_manifest.py`, and the privacy filter and JSON output in `shared/run_manifest_io.py`. The shared layer knows no Application-specific fields and lets the caller choose a privacy level for settings values.

## Contract
- `RunManifest`: run_id, application_id/version, schema_version, start and finish times, status, reproducibility, seeds, inputs, settings, backend_versions, environment, outputs, warnings, errors, decisions, selected_refs/rejected_refs, parent_run_id/child_run_ids, overrides.
- `Reproducibility`: `deterministic` (fully reproducible), `best_effort` (reproducible only under stated conditions), `non_deterministic` (no reproducibility guarantee). When GPU, backend, or model make results not bit-exact, use `best_effort`, so a full reproduction is never shown falsely.
- `PrivacyLevel`: `full`, `hash` (SHA-256), `summary` (prefix only), `none` (omitted). Applied to settings and overrides so that prompts and similar values are not stored unconditionally.
- `OutputRef.state` uses the `ArtifactState` values (planned/writing/complete/failed/quarantined/superseded).

## Storage
- `write_manifest` writes UTF-8, indented JSON through `atomic_write_bytes`. Conflicts follow the same `ConflictPolicy` as the artifact output policy, and an incomplete JSON file is never left under the final name.

## Out of scope (follow-up work)
- Calls from each Application (image generation, video, dataset, LoRA, and others).
- Computing input file hashes (the caller provides `InputRef.digest`).
- Recording requested and actual timestamps, PTS, and time_base for video.
- Cross-references to existing artifacts and logs, and read-side validation.

## Placement rationale
The contract holds Application-neutral value definitions, so it lives in `shared/contracts/`. JSON conversion and atomic writing do not depend on any Application, so they live in the shared utilities under `shared/`.
