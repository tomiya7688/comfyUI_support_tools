# Artifact Output Policy

## Summary

This page defines the shared policy for writing generated artifacts such as images, videos, and JSON. It centralises conflict handling (FAIL / SKIP / OVERWRITE / RENAME / VERSION), atomic commit through a validated temporary file, detection of stale temporary files, and safe file names in `shared/artifact_io.py` and `shared/contracts/artifact_contracts.py`. The scope is Issue #441.

## Policy

- The default conflict policy is FAIL. Overwriting happens only when OVERWRITE is chosen explicitly.
- Batch and CLI runs never depend on the GUI's "ask the user" option.
- Writes go to a temporary file in the same folder, followed by fsync, validation, and replacement with the final name. When validation fails, neither the final name nor the temporary file remains.
- Writing is refused when the input and output paths are the same.
- `find_stale_temp_files` detects leftover temporary files so that startup can report them. Deleting them is the caller's decision.
- Artifact states (planned, writing, complete, failed, quarantined, superseded) are defined as `ArtifactState`, matching the Run Manifest in #435.

## Out of scope for this change

- Replacing the existing writers in each Application (migrated step by step).
- Content validation of images and videos (these depend on PIL or ffprobe, so the Application passes them in as `validate`).
- Sidecar group management (only the `group_id` field is provided).

## Placement decision

`shared/` must not contain persistence logic (`upd_standard.md`). This module is a generic file operation with no Application-specific knowledge, so it is placed in `shared/`. Revisit this section if the decision needs to change.
