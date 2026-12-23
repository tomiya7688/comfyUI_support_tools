# Model Profiles and Per-Use-Case Resolution (Pure Logic)

[日本語](../../llm/model_profile.md)

## Summary

`LlmModelProfile` describes a registered LLM model, and `UseCaseAssignment` holds the per-use-case enable flag and assigned profile. Both are immutable data. `resolve_use_case` decides, for each use case, whether it is "ready", "disabled", "unassigned", or "model missing". This is pure logic: it does not check files, call a backend, or touch the GUI. The implementation lives in `shared/llm_profile/`.

## Model profile: LlmModelProfile

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `profile_id` | str | none | Identifier that uniquely points to the profile. Must not be empty |
| `display_name` | str | none | Display name. Must not be empty |
| `backend` | str | none | Backend identifier (for example `llama_cpp` or `ollama`). Must not be empty. The actual backend is resolved on the #234 side |
| `model_path` | str | none | Model path or model name. Must not be empty. Existence is not checked |
| `enabled` | bool | `True` | Whether this model itself may be used |
| `default_parameters` | tuple of pairs | `()` | Default generation parameters. Passing a `dict` normalizes it to name-sorted pairs |

Values in `default_parameters` may only be bool, int, finite float, or str. Names must not be empty, and duplicates raise `ValueError`.

## Per-use-case assignment: UseCaseAssignment and LlmUsageSettings

Use case identifiers are defined in `USE_CASES`: `chat`, `prompt_generation`, `prompt_correction`, and `lora_caption`.

- `UseCaseAssignment(use_case, enabled, profile_id)`: the enable flag for each use case and the identifier of the profile to use (`None` when unset).
- `LlmUsageSettings(profiles, assignments)`: the set of registered profiles and the per-use-case assignments. Duplicate profile identifiers and duplicate use cases raise `ValueError`. An assignment that refers to a missing profile is not rejected at construction; it is returned as `model_missing` at resolution time.

## Resolution rule: resolve_use_case

Resolution runs in this order and returns the first state that applies.

1. If the use case is not in `USE_CASES`, raise `ValueError`.
2. If there is no assignment for the use case, return `disabled`. This is the safe default.
3. If the assignment's `enabled` is false, return `disabled`.
4. If the assignment's `profile_id` is `None`, return `unassigned`.
5. If no profile is registered for `profile_id`, return `model_missing`.
6. If the profile's `enabled` is false, return `disabled`.
7. Otherwise return `ready` with that profile.

The result is `UseCaseResolution(use_case, status, profile)`. `profile` is set only for `ready`; otherwise it is `None`. `resolve_all_use_cases` resolves every use case in name order.

## Examples

- Chat is assigned `qwen-7b` and enabled; Prompt Generation is disabled: Chat is `ready` (`qwen-7b`), and Prompt Generation is `disabled`.
- Chat is assigned `qwen-7b` and Prompt Generation is assigned `llama-8b`: each use case returns its own model.
- Empty settings: every use case is `disabled`, and no exception is raised.

## Out of scope

- Actual model-missing detection by file existence (involves file I/O, so later).
- Backend and model metadata display (later, together with the UI).
- Fallback policy (automatic switch to another model). Stage 1 never switches automatically and only returns the resolution.
- Changes from Global Settings, saving and loading the setting, and connection to GUI variables (later).
- Definition of the LLM Capability (#234) backend and Capability types. This stage keeps `backend` as an identifier string and does not redefine those types.
- LLM execution, networking, and Ollama / llama.cpp integration.

## Related

- Parent page: [LLM Model Profiles and Per-Use-Case Enable/Disable](README.md)
- Implementation: `src/comfyui_support_tools/shared/llm_profile/model_profile.py`, `src/comfyui_support_tools/shared/llm_profile/use_case_policy.py`
- Tests: `tests/test_llm_model_profile.py`
