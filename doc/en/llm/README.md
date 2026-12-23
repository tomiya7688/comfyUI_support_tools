# LLM Model Profiles and Per-Use-Case Enable/Disable

[日本語](../../llm/README.md)

## Summary

This is the parent page for a setting that registers multiple LLM models and decides, for each use case (Chat, Prompt Generation, Prompt Correction, LoRA Caption, and so on), whether to use an LLM and which model to use. Only the first stage is implemented: model profile data types, per-use-case enable/disable and model assignment resolution, and validation of setting values. The implementation is pure logic without external dependencies. It does not include LLM execution, networking, UI, or Ollama / llama.cpp integration.

- Parent Issue: [#234 LLM Capability common foundation](https://github.com/tomiya7688/comfyUI_support_tools/issues/234)
- Related Issue: [#237](https://github.com/tomiya7688/comfyUI_support_tools/issues/237)
- Details of model profiles and resolution: [Model profiles and per-use-case resolution (pure logic)](model_profile.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Model profile types, per-use-case enable/disable and assignment resolution, validation (pure logic) | This PR |
| 2 | Actual model-missing check by file existence, backend / model metadata display | Later |
| 3 | Changes from Global Settings, persistence of the setting schema, separation from GUI variables | Later |
| 4 | Connection to LLM Capability (#234), backend resolution, LLM execution | Later (on the #234 side) |

## Design policy

- The setting schema is expressed as immutable dataclasses separated from GUI variables.
- A use case with no assignment, or with a disabled assignment, does not use an LLM (disabled). This is the safe default.
- An assignment that points to an unregistered model is returned as model_missing. The system never switches to another model automatically (fallback is decided later).
- A feature that does not use an LLM resolves normally even when the settings are empty.
- The backend is kept as an identifier string and does not redefine the #234 Capability types.

## Related

- Implementation: `src/comfyui_support_tools/shared/llm_profile/` (`model_profile.py`, `use_case_policy.py`)
- Tests: `tests/test_llm_model_profile.py`
