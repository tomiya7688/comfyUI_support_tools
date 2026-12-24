# #442 Generation Parameter Resolver: UI and preset wiring design

[日本語](../../comfyui_support/generation_parameter_wiring.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

## Summary

- Purpose: Define the design for the remaining part of #442, which connects the UI (Random Image tab) and presets (sidecar `bindings`) to the parameter Resolver. This document covers design only; implementation is out of scope.
- Conclusion: There are four connection points. A converts GUI input into a pure configuration. B maps preset bindings to ParameterSpec names. C uses `resolve_set` at the Resolver entry and passes the backend. D records the resolved values in the Run Manifest under `resolved_parameters`.
- No existing code is changed.
- Status: proposal (not approved). This document does not close #442.
- Parent page: [ComfyUI support layer design](overview.md)

## Background: current wiring (facts confirmed in code)

| Location | Current state | Issue |
| --- | --- | --- |
| GUI input | `_generation_parameter_config` in `scripts/tabs/random_image.py` reads Tk variables (such as `var_cfg_spec`) and builds a mode-based dict | Range and candidate string parsing lives inside the GUI class, so it cannot be tested without starting the GUI |
| Runtime resolution | `_resolve_generation_parameters` in `scripts/backend/embedded_random_image.py` calls `GenerationParameterResolver().resolve()` | The default `cfg: 7.0` for a missing setting is hard-coded in the caller |
| Resolver output | `resolve()` returns only the four items cfg / steps / resolution / sampler as typed values. `resolve_set()` returns a set with kind and source, but no production code calls it; only tests do | The registry-based entry is not connected to production |
| Backend selection | `resolve_parameters(configuration, backend)` accepts a backend, but `resolve` and `resolve_set` do not pass it | Backend-specific parameters cannot be handled in production |
| Recording | The generation writes `parameters.to_dict()` to `<image>.generation.json`. `to_manifest_settings` (`src/comfyui_support_tools/shared/resolved_parameter_manifest.py`) is not called from production | The resolved values are not kept in the Run Manifest |
| Source judgment | `resolve_set` decides by whether the configured value is not None. `ParameterRegistry.resolve_all` decides by `spec.accepts()` | Two rules coexist, and they differ for None and invalid values |
| Kind names | Three vocabularies exist: ParameterSpec `value_type` (number / integer / text / resolution), the result of `_kind_of` (integer / number / choice), and sidecar kind (text / int / model.unet / image) | The vocabularies are not aligned, and the place where they are converted is not decided |

## Design of the connection points

### A. From GUI input to configuration (UI layer)

- Responsibility: Convert the Tk variable strings into a mode-based configuration with a pure function that does not depend on the GUI.
- Shape: The tab reads the Tk variables and creates a value object that holds only strings (tentatively `GenerationParameterForm`, a frozen dataclass). The conversion function takes it and returns a dict of the same shape as today (keys `cfg` / `steps` / `resolution` / `sampler`).
- On failure: Input in an invalid form raises `ValueError` and keeps the current messages. The UI shows the message and does not start generation.
- Verification: Unit tests cover every mode combination and invalid input without starting the GUI.

### B. From preset bindings to ParameterSpec (preset layer)

- Target: Among the sidecar `bindings`, an entry whose `id` matches a registry name (`cfg` / `steps` / `resolution` / `sampler`, and later `seed` / `scheduler`) is treated as a parameter binding.
- Mapping: The `id` of a parameter binding is mapped to `BackendBinding.parameter_names`. `node` and `input` are write targets in the ComfyUI workflow, and the Resolver does not use them.
- Kind conversion: The sidecar `kind` is a workflow input type and uses a different vocabulary from ParameterSpec `value_type`. The conversion table lives in one place, where bindings are read (`int` → `integer`, `float` → `number`, `text` → `text`). `resolution` does not correspond to a single input, so when width and height sit on separate nodes it is a composite binding; decide it from a real workflow (together with #74).
- Unknown `id`: `BackendBinding.bind` returns `ValueError`, so the Descriptor shows the preset as "unsupported parameter" in Preflight. It does not silently ignore the entry or run with a default.
- Preset defaults: A preset may have a `generation_parameters` block. Its content uses the same mode-based schema as the GUI. No separate preset schema is created, and validation goes through the same `validate_options` path as the GUI.

### C. Resolver entry (process layer)

- Entry: Use the existing `GenerationParameterResolver.resolve_set`. No new entry is created.
- Addition: Add `backend` as a keyword-only argument. Its default is `None`, so existing calls do not change.
- Output: The output of `resolve()` does not change (the existing policy in the [overview](overview.md)). Embedded execution moves to `resolve_set` step by step, and the four-item result is built from the values of `resolve_set`. The `to_dict` storage format is kept.
- Source judgment: The new entry adopts the `spec.accepts()` rule. The reason is that the judgment stays closed per spec, so an extension needs only one change. The difference in handling None and invalid values is fixed by tests during implementation.
- Source of defaults: One option is to move the `7.0` for `cfg` out of the caller and into the registry default. The current `default_parameter_registry` has no default for cfg, so this change alters behavior when cfg is not specified. The implementation Issue decides it together with existing tests (open).

### D. Recording resolved values (Run Manifest)

- Recording: Add the result of `to_manifest_settings` as `settings["resolved_parameters"]` in the Run Manifest. Existing keys do not change.
- Image side: `<image>.generation.json` keeps its format so that existing readers are not broken. Recording in the Manifest is an addition.
- Restoration: `from_manifest_settings` returns `ValueError` when `resolved_parameters` is missing. The caller therefore checks whether the key exists first, and when it is missing treats the record as an unrecorded legacy Manifest. It does not raise an error.

## Overall flow

```mermaid
flowchart LR
    F["GUI input (strings)"] --> A["A: pure conversion (UI layer)"]
    P["Preset sidecar<br/>bindings and generation_parameters"] --> B["B: mapping and validation (preset layer)"]
    A --> C["C: resolve_set(configuration, backend)"]
    B --> C
    C --> G["Generation (pass resolved values to ComfyUI)"]
    C --> D["D: to_manifest_settings → Run Manifest"]
```

## Behavior on failure

- Invalid form or value of a setting: `ValueError`. The UI shows it and does not generate. A preset shows "unsupported" in Preflight.
- Resolved value is not JSON-compatible: `ParameterValue` returns `ValueError`, and processing stops before generation.
- Old Manifest without `resolved_parameters`: treated as unrecorded; no error.
- All resolved values are built before anything is sent to ComfyUI, so a state where only part of them is sent does not occur.

## Compatibility

- Existing public methods (`resolve`, `resolve_parameters`, and the migration of legacy #8 settings) do not change.
- The format of `.generation.json` does not change.
- A workflow without a sidecar works as before. No binding mapping is performed.

## Test policy (at implementation)

- A: Verify every mode and invalid input with the pure conversion function, without starting the GUI.
- B: Verify the mapping from binding `id` to ParameterSpec, the failure for unknown `id`, and the kind conversion table.
- C: Verify backend selection in `resolve_set`, the source rule, and that the output of `resolve` does not change.
- D: Verify the round trip from `to_manifest_settings` to `from_manifest_settings`, and the handling of old Manifests.
- Swap: Verify with a different binding implementation or a fake that the UI and embedded execution work without changing their callers (contract test).
- Real ComfyUI verification is within #74. Items not verified are recorded as not verified.

## Decisions (reversible choices and reasons)

1. The input for UI conversion is a dataclass that holds only strings. Reason: it removes the dependency on Tk and allows tests without the GUI.
2. The source rule of the new entry is unified to `accepts()`. Reason: it keeps the rule closed per spec, so an extension changes only one place.
3. The sidecar kind is treated separately as a ComfyUI input type and converted to `value_type` in one place. Reason: mixing two vocabularies breaks kind comparisons.
4. The output of `resolve()` does not change. Reason: it protects existing users and follows the existing policy in the overview.
5. Recording in the Run Manifest is addition only. Reason: it keeps compatibility with existing Manifest readers.

## Open items and out of scope

- Core registration of seed and scheduler (a separate item of #442, not implemented).
- Sidecar representation of resolution when width and height sit on separate nodes. Decide from a real workflow.
- Moving the default for cfg into the registry. It changes behavior, so the implementation Issue decides it.
- This design does not close #442. After implementation, check the completion criteria of the Issue one by one.
