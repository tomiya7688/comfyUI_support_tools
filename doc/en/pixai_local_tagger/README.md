# Local PixAI Tagger (built-in backend, Issue #230)

[日本語](../../pixai_local_tagger/README.md) | [English](#english)

## 日本語

The Japanese version is at [pixai_local_tagger/README.md](../../pixai_local_tagger/README.md).

## English

### Summary

This document describes the design of a built-in backend that runs PixAI Tagger inference inside the application (ONNX Runtime) without calling the external PixAI API. Results use the same `NormalizedTagResult` shape as the external API, and the GUI uses only the public functions. The model weights (`model.onnx`) are not included in the repository; the user places them in their own model directory. Placement is checked with `metadata.json` and SHA-256 verification. The GPU (CUDA) is preferred only when it is available, and the CPU always stays at the end of the provider order. Implementation: `src/comfyui_support_tools/shared/pixai_local_model.py` (placement, metadata, provider selection), `pixai_local_tagger.py` (preprocessing, inference, normalization), and `pixai_tag_selection.py` (threshold selection).

### Purpose

- Allow tagging when the external PixAI API is unavailable or when API communication should be avoided.
- Leave the external API path (the existing External Adapter) unchanged.
- Return the same result shape as the external API so callers (GUI, tag selection) need no extra branching.

### Path without an external API

1. `open_local_tagger(model_dir, prefer_gpu, thresholds)` checks the model placement.
2. Only when the state is `ready` does it create an ONNX session and return a `PixaiLocalTagger`.
3. `PixaiLocalTagger.interrogate(image_path)` preprocesses the image, runs inference, applies thresholds, and returns the result.
4. The result's `backend` is `pixai_local`, so it can be told apart from external API results.

The GUI never touches ONNX Runtime directly. The dependency is confined to `list_available_providers` and `create_onnx_session`. Tests replace `provider_lister` and `session_factory` so that they run without a real model.

### Model placement

| Item | Content |
| --- | --- |
| Weights | `model.onnx` (fixed name). Not included in the repository |
| Metadata | `metadata.json` in the same directory |
| Required metadata keys | `version`, `input_size`, `layout` (NHWC or NCHW), `mean`, `std`, `labels` |
| Labels | Each entry has `name` and `category` (one of `general`, `character`, `copyright`, `rating`) |
| SHA-256 | Optional. When given, the model file hash is checked against a 64-character lowercase hex value |
| Limits | At most 20000 labels; label names at most 256 characters |

The model hash is computed by reading the file in chunks, so large files do not exhaust memory. A model that fails verification is not used.

### States

`inspect_model_dir` returns one of the following states. No Tagger is created for any state other than `ready`.

| State | Meaning | User action |
| --- | --- | --- |
| `ready` | Placement, metadata, and verification are complete; inference is possible | Use as is |
| `missing_model` | `model.onnx` does not exist | Place the model |
| `missing_metadata` | `metadata.json` does not exist | Place the metadata |
| `invalid_metadata` | Metadata format, keys, or values are invalid | Recreate the metadata |
| `checksum_mismatch` | The model SHA-256 does not match the metadata | Place the model again |
| `read_error` | The model file cannot be read (permissions, disk failure, etc.) | Check the permissions and location (re-placing is not needed) |

Each state carries a Japanese explanation (`message`) for display.

### Execution providers (GPU and CPU)

- `select_providers(available, prefer_gpu)` decides the execution order.
- CUDA is placed first only when `prefer_gpu` is true and `CUDAExecutionProvider` is available.
- The CPU (`CPUExecutionProvider`) always remains at the end so that it can run alone.
- Where CUDA is unavailable, only the CPU is used (fallback).

### Thresholds and result shape

- Default thresholds per category: general 0.35, character 0.85, copyright 0.35, rating 0.0. Each threshold accepts only finite numbers from 0 to 1.
- `normalize_probabilities` matches the probability list against the label table and sorts all entries of each category in descending order (ties by name ascending).
- `content_tags`, `character_tags`, and `copyright_tags` keep entries at or above their thresholds. `rating` keeps the highest-scoring label among those at or above the rating threshold, and is empty when none qualify.
- `caption` is the adopted general tags joined with commas.
- Images are EXIF-orientation corrected before RGB conversion. Transparent images (alpha or palette transparency) are composited onto a white background before inference.
- If the number of probabilities does not match the number of labels, or a value is invalid, a `ValueError` is raised.

### Open items

Completion criteria that cannot be confirmed in this environment are tracked with the following tags. Unconfirmed items are not reported as confirmed.

| Tag | Content | Status |
| --- | --- | --- |
| `[blocked:REAL_ENV]` | Operation check in a real environment (ComfyUI, A1111, etc.) | Not done. The cloud environment cannot reach a real environment |
| `[blocked:GPU]` | Inference check on a real CUDA device, and recording of memory use with GPU | Not done. Cannot be confirmed without a real CUDA device |
| `[blocked:DECISION]` | Items the owner must decide (model distribution source, license, handling of fixed SHA-256 values, etc.) | Undecided. Waiting for the owner |

Unit tests (`tests/test_pixai_local_tagger.py` and `tests/test_pixai_tag_selection.py`) check placement decisions, GPU-first order, and result shape with fake providers and a fake session. Real-model inference accuracy is outside their scope.
