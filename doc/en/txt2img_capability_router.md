# Txt2Img Capability Router Design

[日本語](../txt2img_capability_router.md) | [Documentation index](../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

The Txt2Img Capability Router is a pure logic component that deterministically selects a generation method from a capability table (a list of method declarations), based on use case, available VRAM, license requirements, and LoRA family.
At this stage (Issue #348), it does not load models or call generation. It defines only inputs and outputs, and the same input always yields the same result.

- Implementation: `src/comfyui_support_tools/shared/txt2img_capability_router.py`
- Tests: `tests/test_txt2img_capability_router.py`

## Background and scope

Txt2Img used to only send a prompt to the selected checkpoint. Because the best model family differs by use case, no single default model is forced on every use case.
First, the conditions under which a method becomes a candidate are fixed as pure logic. Connection to real models is left for later.

### In scope

- Capability declaration (`GenerationCapability`): per-method use cases, required VRAM, commercial-use permission, supported LoRA families, lifecycle, priority, and license name
- Generation request (`GenerationIntent`): use case, available VRAM, commercial requirement, required LoRA family, and manual method selection
- Selection function `route_txt2img`: condition checks, candidate order, fallback candidates, and rejection reasons
- Manual override, and a reasoned "no candidate" result

### Out of scope (later)

- Loading real models, calling ComfyUI workflows, and running generation
- Production data for the capability table (measured VRAM and confirmed licenses). The tests in this design use fixtures only
- Prompt policy switching, cross-family Best-of-N, use-case evaluators, and automatic updates of `recommended` from benchmark results
- Treating one method as the default for all use cases (out of scope)

## Requirements

- The same prompt yields different candidates when the use case changes.
- A method whose required VRAM exceeds the available VRAM is never auto-selected.
- Methods that support the use case can be prioritized by lifecycle and priority.
- A method that does not support a required LoRA family is never auto-selected.
- When a commercial use is required, a method that does not permit commercial use is never auto-selected.
- The user can select a method manually, and the manual result takes precedence over the automatic result.
- When no candidate satisfies the conditions, the router returns a result with rejection reasons instead of raising an exception.

## Design

### Data model

| Type | Role | Main fields |
| --- | --- | --- |
| `GenerationCapability` | Method capability declaration (immutable) | `method_id`, `family`, `use_cases`, `min_vram_gb`, `commercial_use_allowed`, `lora_families`, `lifecycle`, `priority`, `license_name` |
| `GenerationIntent` | Generation request (immutable) | `use_case`, `available_vram_gb`, `commercial_required`, `required_lora_family`, `manual_method_id` |
| `RouteResult` | Selection result (immutable) | `selected_method_id`, `source`, `fallback_method_ids`, `rejected`, `reason` |

- `lifecycle` is one of `recommended` / `supported` / `experimental` / `legacy` / `discovered` / `unavailable`.
- `discovered` (not yet verified) and `unavailable` are excluded from automatic selection. They can still be chosen manually, and any unmet conditions are kept in the reason.
- Invalid capability declarations (empty identifier, empty use cases, negative required VRAM, unknown lifecycle) and invalid requests (empty use case, negative available VRAM) raise `ValueError`.

### Selection rules

1. Index the capability table by identifier. Two or more entries with the same identifier raise `ValueError`.
2. If a manual method (`manual_method_id`) is given:
   - If it exists in the table, that method is adopted (`source = manual`). It has no fallback candidates.
   - If any condition (use case, VRAM, commercial, LoRA, lifecycle) is unmet, the reason lists the unmet conditions.
   - If it does not exist in the table, return `source = none` with a reason.
3. Without a manual method, each method is checked against these conditions.
   - Lifecycle is not `discovered` or `unavailable`.
   - `use_case` is included in `use_cases`.
   - `min_vram_gb <= available_vram_gb`.
   - When `commercial_required` is set, `commercial_use_allowed` is true.
   - When `required_lora_family` is given, it is included in `lora_families`.
4. Methods that satisfy all conditions are candidates, sorted by the following key.
   - Lifecycle rank: `recommended` → `supported` → `experimental` → `legacy`
   - `priority` ascending (smaller is earlier)
   - `method_id` ascending (final tie-break)
5. The first candidate is selected (`source = auto`). The rest become `fallback_method_ids` in order.
6. When there is no candidate, return `source = none`, `selected_method_id = None`, the rejection reasons per method (`rejected`, sorted by identifier), and a description. An empty table also returns a reason.

Reordering the capability table does not change the result (checked by a test).

### Reading the result

- `source`: `auto` (selected automatically), `manual` (user-specified), or `none` (could not select)
- `rejected`: excluded methods with unmet conditions joined by `; `
- `reason`: a description to show to the user

## Verification

- Unit tests in `tests/test_txt2img_capability_router.py` check the following.
  - The candidate changes with the use case under the same resource conditions.
  - Large methods are not selected under low VRAM.
  - Typography, anime, and LoRA family requests prioritize or restrict the matching methods.
  - Commercial requirements exclude non-commercial methods.
  - Tie-break order, fallback order, and lifecycle precedence.
  - No candidate, empty table, and an unknown manual method return reasoned results rather than exceptions.
  - Duplicate or invalid declarations raise `ValueError`.
- Real-model generation quality and measured VRAM are not verified at this stage. Capability table values (VRAM and license) will be checked against measurements later.

## Related

- #21 ComfyUI default flow / model family
- #266 Qwen-Image (registration in the capability table is later)
- #267 Workflow Preset Library
- #252 License manifest (input for license checks; connected later)
- #20 / #243 Evaluation (use-case evaluators are later)
