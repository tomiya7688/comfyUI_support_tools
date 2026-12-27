# Modern Trainer Adapter (choose adapter kind from architecture)

[日本語](../../modern_trainer_adapter/README.md)

## Summary

This is the parent page for choosing which trainer adapter (SimpleTuner, AI Toolkit, or sd-scripts) trains a modern image-generation architecture such as FLUX.2 or Qwen-Image 2.1. It keeps trainer differences inside adapters, so the LoRA Generator does not gain a new `if` branch for each architecture. Only the first stage is implemented: a pure mapping table and a judgement from architecture name to adapter kind. Actual training runs, GPU use, confirmation on real models, and trainer-specific config translation are left for later stages.

- Related Issue: [#358](https://github.com/tomiya7688/comfyUI_support_tools/issues/358)
- Related: #31 LoRA training, #55 LoRA Generator, #21 model family, #266 Qwen-Image

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Mapping table and judgement from architecture name to adapter kind, with unit tests | This PR |
| 2 | TrainerAdapter contract, trainer version probe, support matrix | Later |
| 3 | SimpleTuner / AI Toolkit / sd-scripts adapters and config translation | Later |
| 4 | Smoke test (config validation, 1 to 8 steps, checkpoint, sample) | Later |
| 5 | Recipe provenance, capability recheck on trainer update | Later |

## Stage 1 judgement

- Input: an architecture name (matching ignores case, spaces, and `.` `_` `-`) and an optional pinned adapter.
- Output: the chosen adapter kind, the ordered list of supported adapters, and the reason.
- An architecture not in the table becomes `unsupported` and is never auto-selected.
- If the pinned adapter is not in the table for that architecture, the result is `unsupported`; it does not silently switch to another adapter.
- Existing family values (`sd1.5`, `sdxl`, `flux`, `anima` from `ModelFamily`) are reused, and only new architectures are added. FLUX.2 dev and klein are separate rows so that a preset is not shared between them.
- The order in the table is a provisional basis for choosing a trainer. Trainer measurements and checks on real models were not performed (not confirmed).

## Design policy

- The judgement is a pure function: no trainer calls, file I/O, or GPU use.
- Support is decided per architecture, not by trainer name alone.
- An unsupported combination is not silently routed to another path.

## Related

- Implementation: `src/comfyui_support_tools/shared/modern_trainer/adapter_routing.py`
- Tests: `tests/test_modern_trainer_adapter_routing.py`
- Existing family detection: `src/comfyui_support_tools/shared/model_identity.py`
