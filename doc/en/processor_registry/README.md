# Processor Registry (Post Process) Design

[日本語](../../processor_registry/README.md)

## Summary

This document describes the design of the Registry that registers Post Process processors (Processors) by name, and the pure logic that runs step sequences on top of it. Verdict processors (judge: return pass/fail and do not change the payload) and transform processors (transform: return a new payload) share the same `Processor` type and the same `run_pipeline`. Standard and user-defined Processors are registered and fetched through the same entry point, and Core does not refer to any specific standard Processor directly. An unregistered processor name is not replaced with a standard one; it is an error.

Implementation targets:

- `src/comfyui_support_tools/shared/postprocess_processor_registry.py` (Registry, Processor, step execution)
- `src/comfyui_support_tools/shared/postprocess_standard_processors.py` (declarations of standard Processors)
- `tests/test_postprocess_processor_registry.py` (tests that check the contracts above)

This layer does not read or write image pixels, perform file I/O, or call external libraries.

## Goals

- Let judge and transform steps be arranged freely in one step sequence, without separate mechanisms.
- Keep Core and user-defined Processors working for step execution even after standard Processors are removed.
- Report whether external dependencies (detection models, image processing libraries) are available through a health check (`health_check`) in the Registry.

## Structure

| Element | Role |
| --- | --- |
| `ProcessPayload` | Immutable value passed between steps. Holds the size (`Size`), tags, upstream features (`features`), and metadata. It holds no pixels. |
| `Processor` | Processor declaration. Holds the name, kind (`judge` / `transform`), settings schema, `apply`, capabilities, and `health_check`. Standard and user-defined Processors use the same type. |
| `ProcessorRegistry` | Registers, fetches, and removes by name. Returns the list (`names`) and health (`statuses`). |
| `StepSpec` | One step of a sequence (processor name, settings, `stop_on_fail`). It does not hold the implementation; it is resolved by name. |
| `run_pipeline` | Runs a step sequence in order through the Registry. |

## One API for judge and transform

Judge and transform processors use the same `Processor` type and the same `apply` shape (`(payload, validated settings) -> StepOutcome`). `run_pipeline` checks the contract for each kind.

| Kind | Returns | Contract |
| --- | --- | --- |
| Judge (`judge`) | `verdict` (bool) and detail | Must not change the payload. If it does, `ProcessorError`. |
| Transform (`transform`) | New payload and detail | Must not return a `verdict` (it is `None`). If it does, `ProcessorError`. |

When a judge returns `False` and that step has `stop_on_fail` set, the step sequence stops at that step and records the processor name in `stopped_at`.

## Core still works after removing standard Processors

- Core (`postprocess_processor_registry.py`) does not import the standard Processor module. A test checks that this import is absent.
- Standard Processors are ordinary Processors registered with `register_standard_processors`. Removing them from the Registry with `unregister` does not change Core behavior.
- Specifying a removed name raises `UnknownProcessorError`. It is not substituted by a standard Processor of the same name.
- The tests also confirm that a step sequence made only of user-defined Processors runs after all standard Processors are removed.

## Mixing with user-defined Processors

User-defined Processors are registered with `register` using the same `Processor` type as standard ones. One step sequence can mix standard and user-defined Processors.

- A duplicate name cannot be registered (`ProcessorError`). There is no exception path for overriding a standard name.
- Settings are checked against the type names in `settings_schema` (`int` / `float` / `str` / `str_list`). Unknown, missing, or wrongly typed settings raise `ProcessorError`.

## Handling of unregistered or unavailable Processors

| Situation | Handling | Exception |
| --- | --- | --- |
| An unregistered processor name is specified | No fallback to a standard Processor; an error is raised | `UnknownProcessorError` |
| Registered, but `health_check` returns a reason | Execution is refused with the reason. `statuses` reports `healthy=False` and the reason. | `UnavailableProcessorError` |
| Settings do not meet the contract | Rejected before execution | `ProcessorError` |
| Kind and result do not match | Execution is refused | `ProcessorError` |

## Standard Processors (implemented)

| Name | Kind | Settings | Content |
| --- | --- | --- | --- |
| `tag_condition` | judge | `required_tags` (str_list) | Whether all required tags are present |
| `face_count` | judge | `min_count`, `max_count` (int) | Whether the upstream `face_count` is in range |
| `quality` | judge | `min_score` (float) | Whether the upstream `quality_score` is at or above the lower bound (threshold check for failure detection) |
| `similarity` | judge | `min_similarity` (float) | Whether the upstream `similarity` is at or above the lower bound |
| `resize_fit` | transform | `box_width`, `box_height` (int) | Resize to a size that fits the box while keeping the aspect ratio |
| `crop_cover` | transform | `width`, `height` (int) | Crop so that the target size is covered |
| `letterbox` | transform | `canvas_width`, `canvas_height` (int) | Size after adding padding so it fits the canvas |
| `metadata_inject` | transform | `key`, `value` (str) | Add a key and value to the metadata |

The judges `quality` and `similarity` only read numbers that upstream put in `features`. They do not compute scores.

## Not yet implemented (tagged list)

The following features are not implemented as standard Processors. Their implementation is waiting on decisions, so they are not registered in the Registry.

| Feature | Tag | Reason not implemented |
| --- | --- | --- |
| Color correction | `pending: library-decision` | The image processing library has not been chosen. |
| Blur | `pending: library-decision` | The image processing library has not been chosen. |
| Background alpha (background removal) | `pending: library-decision` | The image processing library has not been chosen. |
| Detectors (face count, failure detection, similarity computation) | `pending: detection-model` | The detection model has not been chosen. Judges currently read only upstream features. |

After these are decided, they will be added to `register_standard_processors` as the same `Processor` type. No change to Core is needed.

## Verification

- `tests/test_postprocess_processor_registry.py` checks that judge and transform steps run through the same `run_pipeline`, that Core works after standard Processors are removed, mixing with user-defined Processors, `stop_on_fail`, settings validation, rejection of kind violations, reporting of unavailable Processors, rejection of duplicate or invalid declarations, and that Core does not import the standard Processors.
