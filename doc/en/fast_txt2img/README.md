# Fast / Low-VRAM Txt2Img

[日本語](../../fast_txt2img/README.md)

## Summary

This is the parent page for Fast / Low-VRAM Txt2Img presets, aimed at 8–16GB GPUs and fast preview. The goal is to prioritize generation speed, VRAM use, and iteration speed without discarding quality. Stage 1, which is implemented, covers only pure logic: static preset data, selection rules from use case and VRAM budget, and VRAM tier classification. Model loading, GPU inference, workflow wiring, GUI, and benchmarking are left for later stages.

- Related Issue: [#349](https://github.com/tomiya7688/comfyUI_support_tools/issues/349)
- Related: Txt2Img Capability Router (#348, PR #540). This stage does not change the router and is a self-contained module.

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Preset data model, VRAM tiers, and selection rules by use case, VRAM budget, and priority (pure logic) | This PR |
| 2 | FLUX.2 [klein] 4B workflow / backend wiring (4-step distilled inference) | Later |
| 3 | Sana-family workflow / backend wiring (including the 4-bit path) | Later |
| 4 | Measured resource profile (GPU VRAM, RAM, CUDA/backend, quantization support, install status) | Later |
| 5 | Draft -> HQ handoff (send Top-K candidates to a high-quality model) | Later |
| 6 | Batch candidate mode and cheap evaluator integration | Later |
| 7 | Speed and VRAM benchmarks with history (first image latency, images/min, peak VRAM, etc.) | Later |
| 8 | Fallback to a compatible accelerated workflow, Preset Library registration, GUI for speed/quality choice | Later |

## Design policy

- Candidates are held as static data (immutable dataclasses) and no model is loaded.
- Quantized variants are not assumed to have the same quality; each variant is a benchmark target (`benchmark_status` defaults to unverified).
- Selection is deterministic. Speed priority picks the candidate with the fewest steps and lowest VRAM within budget; quality priority picks the highest quality rating within budget.
- Fast use does not keep offloading a high-quality model. When no candidate fits, the result is `no_fit` with a reason; the fallback path is decided in a later stage.
- VRAM tiers follow the Issue tiers (<=8GB, 8–12GB, 12–16GB, >16GB). A value exactly on a boundary belongs to the lower tier.

## Selection rules

1. Extract candidates that support the use case (instant preview, prompt iteration, batch draft, large-resolution draft).
2. Keep only candidates whose required VRAM fits the VRAM budget (GB).
3. Sort by priority and take the first.
   - `speed`: fewest steps, then smallest required VRAM, then ID.
   - `quality`: highest quality rating, then steps, required VRAM, and ID.
4. If no candidate remains, return `no_fit` with a reason.

## Initial catalog

The initial catalog (`FAST_PRESET_CATALOG`) contains design candidates: FLUX.2 [klein] 4B distilled (bf16 / fp8) and Sana-family variants (Sana-Sprint and Sana-1.5, 4-bit). Required VRAM, steps, and quality ratings are **design estimates, not measurements**. Official recommended values and on-device measurements are to be confirmed in later stages.

## Unverified items

- Real model inference, VRAM use, speed, and image quality are not verified.
- Whether fp8 / 4-bit variants match bf16 quality is not verified.
- Sana-Sprint's recommended step count is not verified.

## Related

- Implementation: `src/comfyui_support_tools/shared/fast_txt2img/presets.py`
- Tests: `tests/test_fast_txt2img_presets.py`
- Of Issue #349's completion criteria, this stage covers the pure logic for automatic candidate selection by use case and VRAM budget, with unit tests. The remaining Acceptance items (HQ handoff, history, user speed/quality choice, and not offloading HQ in Fast mode) are for later stages.
