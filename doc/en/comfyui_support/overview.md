# ComfyUI Support Layer Design

[日本語](../../comfyui_support/overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Build a shared support layer that reads ComfyUI workflows safely, checks them before execution, and runs them reproducibly, strengthening the ComfyUI-support side of this project.
- Status: Proposal (not approved). The parameter-definition foundation for #442 (ParameterSpec / Registry / Resolved Set / Run Manifest recording) is implemented; UI and preset binding, making seed and scheduler core parameters, and changing the `resolve()` output are not implemented
- Last reviewed: 2026-12-20
- Parent page: [Documentation index](../../README.md)
- Child documents: [Practical workflow presets](presets.md), [Automatic environment setup](environment_setup.md), [Distribution presets](distribution_presets.md)
- Related: [Model catalog](../../model_catalog.md), [Sequence CLI](../../sequence_cli.md), [UPD standard](../../architecture/upd_standard.md)
- Related issues: #267 (Workflow Preset Library), #21 (default flows and model families), #266 (Qwen-Image), #74 (real-environment validation), #435 (Run Manifest), #442 (Generation Parameter Resolver v2), #443 (Model Family Evidence Registry)

## Background and scope

### Problems found

The current ComfyUI integration is concentrated in `scripts/backend/comfy_ui_client.py`.

| Problem | Where | Impact |
| --- | --- | --- |
| Specific model names are rewritten by hard-coded code | `_expand_single_subgraph` (replaces `qwen_3_06b_base.safetensors`, etc.) | Every new model or workflow needs a code change |
| Model inputs are guessed by regex on input names (`ckpt_name`, `unet_name`, ...) | `model_inputs` | Inputs outside the regex, such as `LoraLoader`, or custom nodes are missed |
| No check for missing nodes or models before execution | `generate`-style methods | Missing custom nodes or models become hard-to-read runtime failures |
| No record linking generation conditions to outputs | Output PNG only | Runs cannot be reproduced (same issue as #435) |
| Only txt2img and img2img are supported | `ComfyUIClient` | Video, upscale, and post-processing workflows cannot be handled |

### In scope

- Parsing workflows (API-format and editor-format JSON) and declaratively exposing controllable inputs
- Preflight checks (Preflight Doctor)
- Execution (queueing, progress, cancel, output collection) and run records
- Shipping practical workflow presets (selection criteria in [Practical workflow presets](presets.md))
- Distributing wildcard presets and settings presets, made by copying only what may be published ([Distribution presets](distribution_presets.md))
- Automatic installation of missing custom nodes, models, and Python dependencies, with approval ([Automatic environment setup](environment_setup.md))
- Awareness of the ComfyUI environment (connection, custom nodes, model layout)

### Out of scope

- A node-graph editing screen (the role of ComfyUI itself)
- Installing external code without user approval (installation is automated with approval; nothing runs without it)
- Modifying or forking ComfyUI
- Managing ComfyUI in the cloud

## Requirements

- User goal: Drop in a preferred workflow, then safely swap prompts, models, size, and so on from the GUI and CLI and run it.
- Functional requirements:
  1. List the replaceable inputs (prompt, model, sampler, size, ...) per workflow.
  2. Before execution, detect missing nodes and models and show them with remedies.
  3. Show progress during execution and allow safe cancellation.
  4. Record the workflow, settings, seed, and outputs of each run.
- Quality and constraints:
  - Adding a model or workflow must not require changes to core code (same policy as #442 and #443).
  - By default, the ComfyUI target is limited to local (`127.0.0.1`).
  - Follow the [UPD standard](../../architecture/upd_standard.md): this is one Application and does not import another Application's internals.
- Preconditions: ComfyUI server endpoints that current code does not use (`/queue`, `/ws`) are treated as assumptions until real-environment validation (#74).

## Design

### Components and responsibilities

```mermaid
flowchart LR
    GUI["GUI / Sequence CLI<br/>(callers)"] --> API["comfyui_support.api<br/>(public entry)"]
    API --> DESC["Workflow Descriptor<br/>parse and expose inputs"]
    API --> DOC["Preflight Doctor<br/>pre-run checks"]
    API --> RUN["Run Manager<br/>run, progress, record"]
    API --> PRV["Environment Provisioner<br/>auto-install what is missing"]
    DESC --> LIB[("Workflow Library<br/>flows/ and sidecar")]
    DOC --> SRV["ComfyUI server<br/>object_info etc."]
    DOC --> PRV
    PRV --> ENV[("ComfyUI environment<br/>nodes, models, deps")]
    RUN --> SRV
    RUN --> MAN[("Run Manifest<br/>run record")]
```

Arrows mean "calls". The Workflow Library and Run Manifest are stored as files.

| Component | Responsibility |
| --- | --- |
| Workflow Descriptor | Parse a workflow and list replaceable inputs, required nodes, required models, and output nodes |
| Preflight Doctor | Compare the Descriptor with the ComfyUI server state and report what is missing |
| Run Manager | Queue, fetch progress, cancel, collect outputs, and save the run record |
| Environment Provisioner | Run the install plan made by the Doctor after user approval, then verify and keep a rollback record |
| Workflow Library | Store presets (workflow, sidecar, pinned requirements, acceptance tests) |

### Data formats and state

**Sidecar (mapping):** place `<workflow name>.bindings.json` next to the workflow and declare the exposed inputs. This moves node and input names out of the code.

```json
{
  "schema": 1,
  "title": "Qwen-Image txt2img",
  "family": "qwen-image",
  "bindings": [
    {"id": "prompt", "kind": "text", "node": "6", "input": "text"},
    {"id": "checkpoint", "kind": "model.unet", "node": "37", "input": "unet_name"},
    {"id": "seed", "kind": "int", "node": "3", "input": "seed"}
  ],
  "outputs": [{"node": "9", "kind": "image"}]
}
```

- For a workflow without a sidecar, the Descriptor infers inputs from node types (`class_type`). Inferred results are labeled as inferred, and the user can save them as a sidecar to confirm.
- `kind` is a fixed vocabulary: `text`, `int`, `float`, `enum`, `model.*` (checkpoint, unet, lora, vae, ...), `image`, `file`. Adding to the vocabulary is decided in an ADR.

**Run Manifest:** one JSON file per run.

- Hashes of the workflow and sidecar
- Values of the replaced inputs (including the seed)
- Target and server version (when available)
- Output paths and hashes, duration, and result (success, failure, cancelled)

### Inputs, outputs, errors

| Operation | Input | Output | Main errors |
| --- | --- | --- | --- |
| Parse | Workflow file path | Descriptor | Invalid JSON, unsupported editor format |
| Check | Descriptor, target | Check result (missing items and remedies) | Server unreachable |
| Run | Descriptor, input values | Outputs and Run Manifest | Check not passed, server error, cancelled |

### Permissions and security

- Workflow JSON is treated as data and never evaluated or executed. Custom nodes, however, run code on the server, so installation needs approval and verifies pinned commits and hashes (see [Automatic environment setup](environment_setup.md)).
- Values used for output locations (such as `filename_prefix`) reject `..` and absolute paths so output cannot be written outside the configured output folder.
- A non-local target is allowed only when the user sets it explicitly.

### Alternatives

| Option | Adopted | Reason |
| --- | --- | --- |
| Keep adding per-model branches to `ComfyUIClient` | No | Each addition needs a core change, against #442 and #443 |
| Convert every workflow to a custom high-level DSL | No | Keeping up with ComfyUI updates is too costly |
| Keep workflows as they are and declare only the input mapping in a sidecar | Yes | Additions need no code change and ComfyUI workflows are used as is |

### Parameter definitions (ParameterSpec / Registry / Resolved Set / recording in the Run Manifest)

Summary: Generation parameters are handled in this order: specification (ParameterSpec), registry (ParameterRegistry), binding to a backend (BackendBinding), resolved value set (ResolvedParameterSet), and recording in the Run Manifest. The implementation lives under `src/comfyui_support_tools/shared/` and does not depend on the GUI, ComfyUI, or A1111 backends.

#### ParameterSpec resolution strategies

| Strategy | Type | How configured values are handled | Default / failure |
| --- | --- | --- | --- |
| Fixed | `FixedSpec` | Ignores the configuration and always returns the fixed value | The fixed value itself |
| Numeric range | `NumericRangeSpec` | Adopts an int or float within the range | An invalid or out-of-range value falls back to the default (the default must be within the range) |
| Integer range | `IntegerRangeSpec` | Adopts only an integer within the range; rejects bool and float | Same as numeric range |
| Candidate | `CandidateSpec` | Adopts only a value that matches a candidate including its type | No default; a value outside the candidates or a missing value raises `ValueError` |
| Choice | `ChoiceSpec` | Adopts a string contained in the choices | An invalid or missing value falls back to the default (the default must be one of the choices) |

#### ParameterRegistry and BackendBinding

- `ParameterRegistry` is an immutable collection of `ParameterSpec` objects with unique names. `register` returns a new registry and leaves the original unchanged. `resolve_all` resolves every spec and builds a `ResolvedParameterSet`.
- The kind is determined by the spec type. An integer range gives `integer`, a numeric range gives `number`, a candidate or choice gives `choice`, and a fixed value gives `integer`, `number`, or `choice` depending on its value type.
- `BackendBinding` declares the parameter names a backend uses (`parameter_names`) and its capabilities (`capabilities`). `bind` builds a partial registry that contains only those names.
- **Namespace rule**: backend-specific parameter names start with `namespace + "."` (for example, `vendor.`). Shared names that need no namespace are declared in `core_names` and do not get this prefix. A name that is not registered, or a non-core name outside the namespace, raises `ValueError`.
- At present, the code does not fix a single list of core names shared by all backends. Each `BackendBinding` declares its own core names.

#### Schema-driven spec registration from data

- `parameter_schema.py` builds specs from data (mappings). `build_spec` converts one item, and `registry_from_data` converts a list into a `ParameterRegistry`.
- The kinds, their required fields, and their builders come from a `SpecKind` table (the default is `DEFAULT_SPEC_KINDS`: `fixed`, `number_range`, `integer_range`, `candidate`, `choice`). To add a kind, the caller passes a new table with one more entry. The core validation and conversion logic does not change.
- Validation: a spec item must be a mapping, `name` must be a non-empty string, `kind` must be a kind in the table, and missing or unknown fields are rejected. Candidates and choices accept only a list or tuple (this prevents a string from being split). Value consistency (ranges, defaults, duplicates) is left to each `ParameterSpec`. Every violation raises `ValueError`.
- Registration uses `ParameterRegistry.register`, so duplicate names are rejected. The output of the existing `resolve()` and the behavior of the existing spec classes are unchanged.

#### ResolvedParameterSet

- Each entry is a `ParameterValue` with `value`, `kind`, and `source`. `value` must be JSON-compatible, and tuples are converted to lists when saved.
- `source` is one of `default` (no configuration was given and the default was used), `configuration` (the configured value was used), or `migrated` (migrated from a legacy #8 setting).
- `to_dict` returns the form `{name: {"value", "kind", "source"}}`. `from_dict` accepts only that form and rejects extra keys.
- **Migration of legacy #8 settings** (`from_legacy_settings`): `cfg` (number), `steps` (integer), `resolution` (a `WxH` string or two integers, kind `resolution`), and `sampler` (choice) are migrated after their types are validated. Other keys are accepted only as strings, with kind `string`. All entries have `source` set to `migrated`.

#### Recording in the Run Manifest

- `to_manifest_settings(parameters)` returns a new dict that places the `to_dict` form, sorted by name, under `settings["resolved_parameters"]`. The input is not modified.
- `from_manifest_settings(settings)` validates that key and restores a `ResolvedParameterSet`. If the key is missing or its value is not a mapping, it raises `ValueError`.

#### Stage 3: resolution order and verification of resolved values (pure logic)

- The implementation is in `shared/parameter_verification.py`. It is not connected to the UI, presets, or the existing `resolve()`.
- `resolution_order` returns the order in which parameters are resolved, which is registration order. `resolve_all` also resolves in registration order, and its result is sorted by name. So the resolved set is the same even when the registration order changes.
- `verify_resolved_set` checks that a resolved set matches its registry. It rejects, each with a `ValueError`, missing or extra names, a kind mismatch (integer, number, or choice, as determined by `_kind_of`), an unsupported source (one of `default`, `configuration`, or `migrated`), and a value that the spec's `validate_value` rejects.
- `resolve_verified` runs `resolve_all` and then `verify_resolved_set`, and returns the verified result. Tuple candidates, which are stored as lists after normalization, pass verification as they are.
- Adding a new kind or spec does not change the body of this verification. The check depends only on each spec's `validate_value` and the kind mapping in `_kind_of`.

#### Not implemented yet

- Binding to the UI (the GUI settings contract) and to the preset schema (the `bindings` of a workflow sidecar) is not implemented.
- `seed` and `scheduler` are not yet registered as official core parameters. The data registration mechanism exists, but the standard registry has not been extended with them yet.
- The UI must build its input fields from the same spec data (not implemented).
- Migration of legacy #8 presets through the spec data path is not connected yet (legacy preset migration).
- Writing resolved values to the Run Manifest is limited to the existing `to_manifest_settings`. Wiring that writes resolved values from the generation flow is not implemented.
- The output of the existing `resolve()` is unchanged. Only the new `resolve_set()` was added, and the public output of existing code stays as before.

## Flow

```mermaid
sequenceDiagram
    participant U as User (GUI / CLI)
    participant A as comfyui_support.api
    participant S as ComfyUI server
    U->>A: workflow and input values
    A->>A: build Descriptor (read sidecar)
    A->>S: get state via object_info etc. (assumed)
    A-->>U: check result (abort with remedies if anything is missing)
    A->>S: queue the prompt
    S-->>A: progress (assumed: WebSocket)
    A-->>U: show progress (cancellable)
    A->>A: collect outputs and save Run Manifest
    A-->>U: outputs and run record
```

## Interfaces

- Callers: GUI tabs and the Sequence CLI (`comfyui_generate_command`).
- Callee: the ComfyUI server over HTTP / WebSocket. Current code already uses `/prompt`, `/history/{id}`, `/view`, `/interrupt`, and `/object_info/{node}` (`/object_info` is used only to fetch choices, not for pre-run checks). `/queue` (queue removal) and `/ws` (progress) are unused and assumed. Real-environment validation belongs to #74.
- The public entry will be `src/comfyui_support_tools/applications/comfyui_support/api.py` (planned). Other Applications use only this entry, not internals.
- Compatibility: move the existing `ComfyUIClient` and `ComfyUIImageGenerationBackend` onto the new entry in stages, without changing their public methods until then.

## Failure and operations

- If the server is unreachable, show the target and cause in the check result and do not run.
- Cancel with `/interrupt` (and queue removal, assumed); record partial outputs separately from successes.
- Logs avoid prompt text and file paths beyond what is needed (full detail only in the Run Manifest).
- Migration: existing workflows without a sidecar keep working (inputs are inferred). Rollback means pointing callers back at the original `ComfyUIClient`.

## Implementation stages

| Stage | Content | Done when |
| --- | --- | --- |
| 1 | Workflow Descriptor and sidecar; move hard-coded model-name rewrites into sidecars | The two current rewrites are reproduced by sidecars and existing tests pass |
| 2 | Preflight Doctor | Missing nodes and models are detected in a real environment (#74) |
| 3 | Run Manager and Run Manifest | Run, cancel, and record work (merged with #435) |
| 4 | Environment Provisioner (install plan, approval, install, rollback) | Install one preset's requirements into an empty environment and roll back |
| 5 | Ship practical presets one at a time (those meeting the [criteria](presets.md)) | Each preset passes the 7 criteria and its acceptance tests (#267, #21, #266) |
| 6 | Distribution presets (publishable copies of wildcards and settings presets, bundled in the distribution) | With a small test original, the copy follows the exclusion list and the original does not change |
| 7 | Environment awareness (custom nodes, model layout) | Integrated with the existing `sync_comfyui_model_links.py` |

Each stage is one Issue and one PR.

## Validation

- Normal cases: for representative workflows (txt2img, img2img, Qwen-Image family), Descriptor inputs match the sidecar. A run yields outputs and a Run Manifest.
- Error cases: broken JSON, missing nodes, missing models, unreachable server, cancellation during a run, and output names containing `..` are each safely rejected or stopped.
- Performance and security: parsing a large workflow (hundreds of nodes) finishes quickly. Output cannot be written outside the output folder.
- Done when: from stage 1 onward, matching tests and this document's update are in the same PR.
- Unverified: behavior of the assumed endpoints and differences between ComfyUI versions, until real-environment validation (#74).

## Open questions

1. Whether embedding the sidecar in the workflow `extra` area or using a separate file survives ComfyUI editor saves better (a separate file is tentatively adopted).
2. Whether to get progress by WebSocket or by polling `/history` (to be confirmed in a real environment).
3. The procedure for extending the `kind` vocabulary (to be recorded as an ADR).

## Related materials

- Current implementation: `scripts/backend/comfy_ui_client.py`, `scripts/backend/comfyui_backend_catalog.py`, `scripts/backend/comfyui_image_generation_backend.py`
- Settings location: `scripts/context.py` (`comfy_flows`)
- Tool: `tools/maintenance/sync_comfyui_model_links.py`
