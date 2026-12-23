# Shared Post Processor Pipeline for Generated Output

[日本語](../../post_processing/README.md)

## Summary

This is the parent page for splitting post-processing of generated output (failure-image inspection and isolation, NSFW region detection, mosaic application, format conversion and saving) into a shared pipeline that is not fixed to any single feature. Each processor can be switched on or off, and processing results, detected regions, and failure reasons are recorded as common metadata. Stage 1 implements only pure logic with no external dependencies: processor definitions, the region and result types, and creation and validation of the execution plan.

- Related Issue: [#7](https://github.com/tomiya7688/comfyUI_support_tools/issues/7) (parent Issue: #1)
- Details of the plan and types: [Pipeline plan (pure logic)](pipeline_plan.md)

## Goal and proposed design

```text
Generate/Input
  ↓
FailureInspector (inspection)
  ↓
NSFWDetector (detection)
  ↓
MosaicProcessor (transform)
  ↓
Format/Save (output)
```

- Each processor belongs to a stage (inspection → detection → transform → output) and runs in stage order.
- Each processor can be switched on or off. Failure isolation and mosaic can be toggled independently.
- Mosaic depends on detection results, so the plan is rejected when NSFW detection is off (dependency validation).
- Processors are defined independently of the backend. Differences between A1111 and ComfyUI are absorbed in image acquisition.
- A new processor (for example, future quality evaluation or retouching) can be added by adding one definition, and it is placed in stage order without changing the generation core.

## Stages and scope

| Stage | Content | Stage 1 |
| --- | --- | --- |
| Types and plan | ProcessorSpec, DetectedRegion, ProcessorResult, build_plan | Implemented (`shared/post_processing/`) |
| Image processing | Running failure inspection, NSFW detection, and mosaic | Out of scope (later stage) |
| Call replacement | Replacing existing post-processing such as `scripts/backend/image_failure_inspector.py` and `scripts/backend/embedded_random_image.py` | Out of scope (later stage) |
| UI | Screen for processor on/off settings | Out of scope (later stage) |
| Existing images | Applying the same pipeline to images in a folder | Out of scope (later stage) |

## Completion status of Issue #7

- Mosaic is not fixed to the Random Image internals: in stage 1 the processors are defined with shared names (`nsfw_detector`, `mosaic`). Replacing the existing implementation is later work.
- The same post-processing applies to A1111 and ComfyUI output: later work (requires execution and call replacement).
- The same processors apply to existing images in a folder: later work.
- Failure isolation and mosaic can be toggled independently: confirmed at the plan stage (covered by tests).
- Adding a processor requires no change to the generation core: confirmed on the plan side. The generation-core side is later work.

As noted above, the completion criteria of Issue #7 are not yet all met. This PR is limited to the stage-1 pure logic.
