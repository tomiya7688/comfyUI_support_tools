# Practical Workflow Preset Design

[日本語](../../comfyui_support/presets.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Define the criteria and first candidates for shipping only presets tied to this project's real production work, not workflows that merely run for fun.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [ComfyUI support layer design](overview.md)
- Related: [Automatic environment setup](environment_setup.md), issues #267, #21, #266

## Background and scope

- Problem: Lining up demo-only workflows does not help production and only adds maintenance cost.
- In scope: selection criteria for bundled presets, the package layout, and the first catalog.
- Out of scope: detailed design of each workflow (decided in each preset's Issue) and quality assurance for workflows users write themselves.

## Criteria for "practical"

A preset ships only if it meets all seven criteria below. If any is missing, it goes to the experimental area instead.

| No. | Criterion | How it is checked |
| --- | --- | --- |
| 1 | Directly tied to real work in this project (character creation, dataset building, evaluation, ...) | It references a related Issue or feature |
| 2 | Reproducible (seed, node versions, and model versions are pinned) | `requirements.lock.json` and the Run Manifest |
| 3 | Defined failure behavior (missing nodes, out of memory, empty output) | Preflight Doctor and output-check tests |
| 4 | Has an acceptance test with representative inputs | Run the preset's `tests/` on a real environment |
| 5 | Dependencies are recorded (the source and license label of each custom node and model) | `requirements.lock.json`, checked in review |
| 6 | Required VRAM and disk space stated | Written in `requirements.lock.json` |
| 7 | Has pass/fail quality criteria | Defined under "Acceptance tests" below |

## License policy

A workflow JSON itself usually carries no license. Publicly available workflows are extremely numerous, so overlap between similar ones is unavoidable. Publicly available workflows may therefore be used as they are or used as a reference.

- Workflows and sidecars: use public ones, or write new ones using them as a reference. Stating the source is not required.
- Dependency licenses: for custom nodes and models, record the license name and URL shown by the source in `requirements.lock.json` and show them in the install plan. They are displayed only; this project does not judge them.
- Checking terms such as commercial use: the user's responsibility. This project neither verifies nor guarantees them.

This section is a design policy, not legal advice. The license of the project itself is handled in Issue #252.

## Package layout

Each preset is one folder.

```text
presets/workflows/<preset-id>/
  workflow.json            # API-format workflow
  workflow.bindings.json   # input mapping (sidecar)
  requirements.lock.json   # required nodes, models, Python deps (pinned)
  README.md                # purpose, usage, license, VRAM
  tests/                   # representative inputs and pass/fail criteria
```

## Acceptance tests

GPU computation is not fully deterministic, so pixel-exact matches are not required. Structural checks are used instead.

- Outputs are produced with the expected count and size.
- Outputs pass the existing `ImageFailureInspector` (detects all-black or flat images).
- Changing a replaceable input changes the Run Manifest record.
- Each preset has at least one preset-specific check (for outfit swapping: pixels outside the mask do not change).

## First catalog (candidates)

These are candidates. Adoption is decided in each Issue once the criteria are met. Custom node names are candidates only; their versions, licenses, and behavior are unverified.

| Use | Content | Related feature or Issue | Custom nodes (candidates, unverified) |
| --- | --- | --- | --- |
| Consistent character generation | Draw the same character using the Character Registry LoRA calls and reference images | Character Registry, #455 | IPAdapter family |
| Outfit swapping | Redraw only the masked area and keep the rest | Outfit wildcard | Inpaint and segmentation families |
| Finishing (quality) | Fix faces and hands after generation and upscale with tiling | #442 | Detailer and upscale families |
| LoRA dataset building | Crop, resize, process backgrounds, tag, and deduplicate in one pass | #275, #356 | Tagger family |
| Pose and composition control | Fix composition with pose or depth input | #348 | ControlNet family |
| Video processing | Extract frames, process, and reassemble | #439 | Video I/O family |
| Model and LoRA comparison | Compare several models or LoRAs under the same conditions | #282, #357 | Comparison display family |

## Bundled and experimental

- Bundled: meets all seven criteria and lives under `presets/` in the repository.
- Experimental: workflows that do not meet the criteria are placed by the user under `flows/`. The support layer parses and runs them but does not guarantee quality.

## Validation

- When adding a preset, include the seven-item criteria checklist in the PR.
- Acceptance tests run on a real ComfyUI environment (#74). If they cannot run, record them as unverified.

## Open questions

1. Whether presets that use heavy models are enabled by default or opt-in.
