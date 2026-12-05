# Model training: design for full-weight fine-tuning

This document describes the design of full-weight fine-tuning, planned after LoRA. Summary:

- Train all UNet weights of the base model and save the result as a new `.safetensors` file.
- Share the dedicated environment, plan validation, and the training entry point (`lora_trainer.py`) with LoRA; only the training core grows.
- Keep the same safety rules as LoRA (base model must be `.safetensors`, outputs are never overwritten, failures set `failed`).
- To limit memory use, the default is 8-bit optimizer and gradient checkpointing. Without a GPU, only the CPU proof model is covered.

## Goal and scope

| Item | Content |
| --- | --- |
| Target | The UNet of SD1.5 and SDXL (text encoders and VAE are frozen) |
| Output | UNet weights in diffusers format (`.safetensors`), checked by reading back shape and finiteness |
| Out of scope | Training text encoders or the VAE, installing external tools (kohya), multiple GPUs |

## Training method

1. Load the base model with diffusers; freeze the VAE and text encoders.
2. Make all UNet parameters trainable. Use the plan's `learning_rate`, with a smaller default than LoRA.
3. Use the same MSE loss (noise prediction error) as LoRA.
4. Use the 8-bit AdamW from `bitsandbytes` by default. Measurements (below) showed that fp32 standard AdamW did not run in 15GB. If 8-bit cannot be imported, do not silently fall back to standard AdamW; record the reason and do not start training.
5. Save the trained UNet as safetensors. File names change on every run, as with LoRA.

## Plan additions

These fields are added to the plan JSON. Existing LoRA plans are unchanged.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `method` | `"lora"` or `"full"` | `"lora"` | Training method |
| `full_learning_rate` | number | `1e-6` | Learning rate when `method` is `full` |
| `use_8bit_optimizer` | boolean | `true` | Whether to use the 8-bit AdamW |

When `method` is `full`, the total tensor size of the base model (read from the header) is checked. If it exceeds the limit, training does not start and the reason is returned. The limit is fixed before training and written into the plan.

## Memory and time

- Gradient checkpointing is enabled by default.
- The output is saved once, after training. No intermediate saves (to avoid leftovers after failures).
- The dedicated environment's pinned versions (`PINNED_PACKAGES`) do not change. If `bitsandbytes` is needed, its version is pinned and included in the `ready.json` fingerprint.

## Failure and rerun

- On failure, set `state` to `failed` in `training_status.json` and record the reason.
- Write to a temporary name first and rename to the final name only after the read-back check passes.
- Do not run two jobs on the same output path at once (same rule as LoRA).

## Test plan

- Plan: validation of `method` (lora vs full), learning-rate range, defaults.
- Limit: training does not start when the total tensor size exceeds the limit.
- Training core: on a small public test model, full-weight training → save to a temporary name → read back → rename, on CPU with few steps.
- Quality on real models is outside this design (as with LoRA, it is checked after training a real model).

## Measurements (this environment, CPU, 4 threads, 15GB, 256px, batch 1)

| Optimizer | Result |
| --- | --- |
| Standard AdamW (fp32), no swap | Killed by OOM during the first step. Resident memory reached about 13.9GB (weights, gradients and Adam state alone are about 13.7GB) |
| 8-bit AdamW (`bitsandbytes` 0.50.2, CPU), no swap | Both steps completed. Peak resident about 9.4GB. Forward and backward 4–7s, optimizer 9–10s (about 13–16s per step). Loss 1.79 → 1.72 |
| Standard AdamW (fp32), 16GB swap | Both steps completed. Peak resident about 13.3GB. Forward and backward 6–8s, optimizer 11–12s (about 18–20s per step). Loss 1.83 → 1.75 |
| SGD (no state, measurement only) | Load 2.2s, peak about 7.1GB, about 5s per step (forward and backward 4.6–5.6s, optimizer 0.2s) |

8-bit AdamW runs on CPU and completed without swap. `bitsandbytes` 0.44.1 did not run on CPU, so 0.50.2 is used (it is recorded as a pinned version at implementation time).

## Open items

- Limit value (provisional decision): required memory ≈ fp32 size of the base model × 2.7 + activation memory. For the SD1.5 UNet (3.44GB) this matches the measured 9.4GB. If the estimate exceeds 90% of available memory, training does not start and the reason is returned. The activation term depends on resolution and batch, so the formula is provisional and based on the 256px, batch 1 measurement.
- 8-bit AdamW measurement on a GPU environment (not done). The CPU result is adopted first; the formula is revised with GPU results.
