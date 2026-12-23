# Model acquisition (cross-feature design)

[日本語](../モデル取得.md)

## Summary

This is the design of a shared foundation that lets each feature fetch its external models with one button. The registry records the source, the pinned revision, SHA-256, and the license. Files are downloaded to a temporary file, and only a file whose SHA-256 matches is placed. The current stage implements only the pure logic with no network access and no real download: registry validation, acquisition planning, install-state classification, and SHA-256 verification. The implementation lives in `src/comfyui_support_tools/shared/model_acquisition/`.

## Status

| Item | Status |
| --- | --- |
| Validation of one registry entry (URL, revision, file name, SHA-256, enums, auth env name) | Implemented (`registry.py`) |
| Acquisition plan (final path, temporary file, rejection of prohibited licenses) | Implemented (`plan.py`) |
| Install-state classification (not acquired, acquired, update available) | Implemented (`plan.py`) |
| SHA-256 computation and check (mismatch raises `DigestMismatchError`) | Implemented (`digest.py`) |
| Network fetch, writing the temporary file, placement | Not implemented (next stage) |
| Real registry data (SD 1.5, SDXL, Touka DINOv2 and SAM, etc.) | Not implemented (next stage) |
| CLI and GUI fetch buttons | Not implemented (next stage) |
| Generalizing the existing `model_hub.py` | Not implemented (next stage; target file not yet confirmed) |

## Registry entry fields

| Field | Content |
| --- | --- |
| `feature` | Feature identifier (for example `image_generation`) |
| `model_id` | Model identifier, unique within the feature |
| `source_url` | Source URL. `https` only, with no userinfo |
| `revision` | Pinned revision (commit or version). No whitespace, at most 64 characters |
| `file_name` | Saved file name. A single name without path separators or `..` |
| `sha256` | Expected SHA-256. 64 lowercase hexadecimal characters |
| `file_format` | One of `safetensors`, `onnx`, `pth`, `pt` |
| `slot` | Placement slot: `checkpoints`, `embeddings`, `vision`, `segmentation`, or `pose` |
| `license_name` | License name. Must not be empty |
| `license_usage` | `permitted` or `prohibited`. A `prohibited` entry gets no plan |
| `commercial_use` | `yes`, `no`, or `unknown`. Unverified status is recorded explicitly as `unknown` |
| `auth_env` | Environment variable name that holds the auth token (for example `HF_TOKEN`). Empty if not needed. The token value is never stored |

## Calculation rules

1. The final path is `models/<slot>/<file_name>`, relative to the working root.
2. The temporary file sits in the same place, with `.part` appended to the name.
3. An entry with `license_usage` set to `prohibited` raises `ValueError` after validation and produces no plan.
4. Install state: no installed file means "not acquired"; an installed SHA-256 equal to the registry value means "acquired"; a different value means "update available" (case is ignored).
5. A download whose SHA-256 does not match is discarded, not placed, and fails with `DigestMismatchError`.

## Next stages

- Fetching to a temporary file (network) and placing it after the SHA-256 matches.
- Real registry data (image generation SD 1.5 and SDXL; Touka DINOv2 and SAM) and filling in each field.
- CLI and per-feature GUI fetch buttons, including progress and cancel during fetch.
- Generalizing the existing `model_hub.py` into this foundation.
- Related: #233 (license and notice management) and #443 (Model Family Evidence Registry). Align the registry fields with both.

## Not confirmed

Real fetches, placing real models, and GUI behavior have not been verified. Tests for this stage cover pure logic only.
