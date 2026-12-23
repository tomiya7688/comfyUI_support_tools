# Built-in Tagger Service (Stage 1: contracts and validation)

[日本語](../../tagger/README.md)

## Summary

As stage 1 of the Built-in Tagger Service (Issue #229), this adds only the shared backend contracts (immutable data types), a backend registry, validation of requests and raw responses, and normalization of tag results. It does not run inference, load models, select CPU/GPU devices, or use the network. Confirmation with real models is not confirmed yet. Inference and individual backends are added in later stages.

## Scope

| Item | Stage 1 | Later |
| --- | --- | --- |
| Immutable data types (thresholds, backend spec, request, result) | Implemented (`shared/contracts/built_in_tagger.py`) | - |
| `TaggerBackend` interface (Protocol) | Definition only (`shared/built_in_tagger_service.py`) | Implementing `infer` (inference) |
| Backend registry (rejects duplicates and unknown IDs) | Implemented | - |
| Request validation and resolution (`BuiltInTaggerService.resolve`) | Implemented | - |
| Raw response normalization (`BuiltInTaggerService.normalize`) | Implemented (reuses the existing `tag_result_normalizer`) | - |
| Per-backend thresholds | Type and range validation only | Default values per backend |
| Inference, model loading, model discovery/download | Out of scope | Later (child Issues #230–#232) |
| Device selection (CPU/GPU/ONNX Runtime, etc.) | Out of scope | Later |
| Fast/Balanced/Quality/Ensemble modes | Out of scope | Later |
| Existing `tagger_backend.py` (External Adapter) | Unchanged | Integration to be decided later |

## Main types

- `TaggerThresholds`: general and character thresholds (0 to 1, finite numbers only). Defaults are 0.35 / 0.85.
- `TaggerBackendSpec`: backend_id, label, model_id, version. Empty strings are rejected.
- `TaggerRequest`: image reference, backend_id, thresholds. The image is not loaded.
- `BuiltInTagResult`: the normalized `NormalizedTagResult` plus backend_id, model_id, and backend_version.

## Normalization

Backend-specific raw responses are converted by the existing `parse_tag_result` into `NormalizedTagResult` (general/character/copyright/rating, scores, backend, model). Folder Tagger and Media Inspector can therefore use the existing result type as is.

## Verification

- Unit tests: `tests/test_built_in_tagger_contracts.py` (uses a fake backend that does no inference to check registration, swapping, and normalization).
- The existing external Tagger paths (such as PixAI HTTP) are not affected.
