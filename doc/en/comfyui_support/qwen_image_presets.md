# Qwen-Image Family Workflow Preset Definitions (Stage 1)

[日本語](../../comfyui_support/qwen_image_presets.md) | [ComfyUI support layer design](overview.md) | [Practical workflow preset design](presets.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Provide the data definitions (schema, registry, validation) that let the Qwen-Image family (Qwen-Image, 2512, Edit, Edit-2509, 2.1) be handled as use-case Workflow Presets.
- Status: Stage 1 implemented. No model download, ComfyUI execution, GPU use, or network access. Real-device verification: not confirmed.
- Parent pages: [ComfyUI support layer design](overview.md), [Practical workflow preset design](presets.md)
- Related: Issue #266 (Qwen-Image family support), Issue #267 (Workflow Preset Library)

## Background and scope

- Problem: Users should choose Qwen-Image workflows without editing JSON. The per-family capabilities, licenses, required components, and exposed parameters must be declared as data independent of code.
- Stage 1 scope: Preset schema (`WorkflowPresetSpec`, `ModelFamilySpec`, `ExposedParameter`, `ModelComponent`), the registry (`WorkflowPresetRegistry`), validation rules, Qwen-Image family data, and a missing-component check against a set of available file names.
- Out of scope (later stages):
  - Bundling the official ComfyUI workflow JSON (`workflow_file` stays `None`).
  - Confirming the exact component file names (reported as "unverified" until confirmed).
  - Automatic model family detection (from file names or safetensors metadata).
  - Qwen prompt policy, Structure control presets (Canny / Depth / Inpaint / Union Control), and acceleration LoRA presets.
  - ComfyUI execution, Preflight Doctor integration, GUI exposure, and a direct backend.

## Design

### Components

| Component | File | Responsibility |
| --- | --- | --- |
| Schema | `shared/workflow_preset/schema.py` | Capability and parameter vocabularies, component roles, definition validation |
| Registry | `shared/workflow_preset/registry.py` | Family and preset registration (validated on registration), lookup, component check |
| Qwen-Image data | `shared/workflow_preset/qwen_image_catalog.py` | 5 families and 8 standard presets |

Generation code reads only the preset's capabilities and parameters, not Qwen-specific node details.

### Capabilities and families

| Capability | Meaning | Families |
| --- | --- | --- |
| `txt2img` | Text to image | qwen-image, qwen-image-2512, qwen-image-2.1 |
| `image_edit` | Edit one image | qwen-image-edit, qwen-image-edit-2509, qwen-image-2.1 |
| `multi_reference_edit` | Edit with multiple reference images | qwen-image-edit-2509, qwen-image-2.1 |
| `rgba_output` | Transparent (RGBA) output | qwen-image-2.1 |
| `inpaint` / `controlnet` | Mask edit / structural control (vocabulary only; families later) | none |

A preset's capabilities must be a subset of its family's capabilities, or registration fails.

### Exposed parameters

Parameter ids come from a fixed vocabulary, and each id has a fixed kind (for example, `prompt` is text and `reference_images` is an image list). For each capability, at least one of its required parameters must be exposed.

### Licenses (per family)

| Family | Terms | Commercial use | Weights bundled |
| --- | --- | --- | --- |
| qwen-image, qwen-image-2512, qwen-image-edit, qwen-image-edit-2509 | Apache-2.0 | Allowed | Not bundled (default) |
| qwen-image-2.1 | Qwen RESEARCH LICENSE AGREEMENT | Not allowed (non-commercial research and evaluation only) | Not bundled (required) |

- A definition that bundles weights for a non-commercial family is rejected at registration.
- License information is based on the Issue #266 text. Verification against the original license text: not confirmed.

### Validation rules

- Family and preset ids start with a lowercase letter or digit and may contain `-`, `_`, and `.` (for example, `qwen-image-2.1-txt2img`).
- Unknown families, capabilities, or parameter ids, kind mismatches, out-of-range defaults, and enums without choices are rejected.
- Duplicate preset ids and duplicate families are rejected.
- At least one diffusion model component is required.
- `workflow_file` must be a plain relative `.json` name; absolute paths and `..` are rejected.
- The component check returns components whose file name is unverified separately from required components missing from the available set.

## Alternatives and rationale

| Option | Adopted | Reason |
| --- | --- | --- |
| License per preset | No | Presets of the same family could disagree. Licenses are kept once per family (version) |
| Fix file names now | No | Unverified official names would be baked in. Mark them unverified and confirm later |
| Free-text capabilities | No | Cannot be checked against families. Use a known vocabulary |

## Verification

- Unit tests: `tests/test_workflow_preset_schema.py` and `tests/test_qwen_image_presets.py` (26 tests).
- Real-device checks (not confirmed): execution in ComfyUI, existence of model components, consistency with official workflows.

## Later stages

- Bundling the official ComfyUI workflows and confirming component file names (verify on a real device or from official sources).
- Model family detection (evidence strength aligned with the #443 framework).
- Structure control and acceleration LoRA presets, and the Qwen prompt policy.
