# Pipeline plan (pure logic)

[日本語](../../post_processing/pipeline_plan.md)

## Summary

A pure logic module that takes a list of processor definitions, builds an execution plan that orders the enabled processors by stage (definition order within a stage), and validates dependencies and name uniqueness. It does not depend on image processing, model calls, UI, or existing post-processing calls. The implementation is in `shared/post_processing/`: `processor_types.py` (types) and `pipeline_plan.py` (plan).

## Processing stages

Processors run in `STAGE_ORDER`.

| Value | Meaning |
| --- | --- |
| `inspection` | Inspection and isolation of failed images |
| `detection` | Region detection such as NSFW |
| `transform` | Transforms such as mosaic |
| `output` | Format conversion and saving |

## Types

| Type | Role | Main validation |
| --- | --- | --- |
| `ProcessorSpec` | Processor definition (name, stage, enabled, requires) | name is an identifier starting with a lowercase letter; stage is a known stage; requires has no self reference or duplicates |
| `DetectedRegion` | Detected region (x, y, width, height, label, score) | coordinates are integers ≥ 0; sizes are integers ≥ 1; score is 0 to 1 (optional) |
| `ProcessorResult` | One processor's result (processor_name, status, reason, regions) | status is applied / skipped / rejected / failed; rejected and failed require a reason; skipped cannot have regions |

Invalid values raise `ValueError`. `to_metadata()` returns a dictionary that can be serialized to JSON, which is the common format for logs and metadata.

## Plan: build_plan

1. Reject duplicate processor names.
2. Keep only enabled processors and order them by stage (definition order is kept within a stage).
3. Record disabled processor names in `disabled`.
4. For each enabled processor's `requires`, check that the dependency is registered, enabled, and runs earlier. Violations raise `ValueError`.

Default processors are created by `build_default_specs()`. The arguments `inspection_enabled`, `nsfw_detection_enabled`, `mosaic_enabled`, and `format_save_enabled` toggle each processor. `mosaic` depends on `nsfw_detector`.

| Processor name | Stage | Requires |
| --- | --- | --- |
| `failure_inspector` | inspection | none |
| `nsfw_detector` | detection | none |
| `mosaic` | transform | `nsfw_detector` |
| `format_save` | output | none |

## Out of scope (later stages)

- Running processors on actual images, collecting results, and applying mosaic to detected regions.
- Replacing existing post-processing calls such as `scripts/backend/image_failure_inspector.py` and `scripts/backend/embedded_random_image.py`.
- UI for on/off settings and saving those settings.
- The image acquisition part for A1111 / ComfyUI and applying the pipeline to existing images in a folder.
- Implementing new processors such as quality evaluation or retouching. Only the definition mechanism that places them into stages is provided here.

## Tests

`tests/test_post_processing_pipeline_plan.py` (unittest) checks type validation, stage order of the default plan, independent on/off of failure isolation and mosaic, rejection of dependency violations, placement of new processors by stage, and JSON serialization of metadata.
