# Model training: design for full-weight fine-tuning

This document describes the design of full-weight fine-tuning, planned after LoRA. Summary:

- Train all UNet weights of the base model and save the result as a new `.safetensors` file.
- Share the dedicated environment, plan validation, and the training entry point (`lora_trainer.py`) with LoRA; only the training core grows.
- Keep the same safety rules as LoRA (base model must be `.safetensors`, outputs are never overwritten, failures set `failed`).
- To limit memory use, the default is 8-bit AdamW and gradient checkpointing. Before training, the required memory is estimated and training does not start if free memory is not enough.
- Implemented (a plan with `method` set to `full`). The training core is `tools/model_training/lora_trainer.py`; the estimate is `scripts/backend/model_training_memory.py`.

## Goal and scope

| Item | Content |
| --- | --- |
| Target | The UNet of SD1.5 and SDXL (text encoders and VAE are frozen) |
| Output | UNet weights in diffusers format (`.safetensors`), written under a temporary name (`.partial`); the count and finiteness are checked before the final rename |
| Out of scope | Training text encoders or the VAE, installing external tools (kohya), multiple GPUs |

## Training method

1. Load the base model with diffusers; freeze the VAE and text encoders.
2. Make all UNet parameters trainable. Use the plan's `learning_rate`, with a smaller default than LoRA.
3. Use the same MSE loss (noise prediction error) as LoRA.
4. Use the 8-bit AdamW from `bitsandbytes` 0.50.2 by default. Measurements (below) showed that fp32 standard AdamW did not run in 15GB. If 8-bit cannot be imported, do not silently fall back to standard AdamW; record the reason and do not start training (standard AdamW is used only when `use_8bit_optimizer` is `false`).
5. Train the weights in fp32 (fp16 can drop small updates), so CUDA also uses fp32 for full training, unlike LoRA.
6. Save the trained UNet as safetensors. File names change on every run, as with LoRA.

## Plan additions

These fields are added to the plan JSON. Existing LoRA plans are unchanged.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `method` | `"lora"` or `"full"` | `"lora"` | Training method |
| `full_learning_rate` | number | `1e-6` | Learning rate when `method` is `full` |
| `use_8bit_optimizer` | boolean | `true` | Whether to use the 8-bit AdamW |

When When `method` is `full`, the plan records `required_bytes` (the memory estimate). Before training, the trainer reads free memory and does not start if the estimate exceeds 90% of it. If free memory cannot be read (outside Linux), full training does not start either.

## Memory estimate

The estimate is (`scripts/backend/model_training_memory.py`):

- Required memory = trainable UNet fp32 size × (weights 1 + gradients 1 + optimizer state) + frozen VAE and text-encoder fp32 size × 1 + activations
- Optimizer state: 0.5 for 8-bit AdamW, 2 for standard AdamW
- Activations: UNet fp32 size × 0.2 × (resolution ÷ 256)² × batch size
- The UNet is taken from tensors under the `model.diffusion_model.` prefix of a single-file checkpoint; a file without that prefix is estimated as if all of it were trained (the safe side)
- Device: CUDA and auto check the free memory of the device resolved at training start (VRAM on GPU via `torch.cuda.mem_get_info`); cpu and mps check /proc/meminfo (mps shares host memory)

Checked against the measurement of training only the SD1.5 UNet (about 3.44GB in fp32), this gives about 9.3GB with 8-bit and about 13.8GB with standard AdamW, matching the measured 9.4GB and 13.7–13.9GB. How memory grows with resolution and batch (square and linear) is an assumption that has not been measured.

## Memory and time

- Gradient checkpointing is enabled by default.
- The optimizer state is released before the output is saved to a temporary name. No intermediate saves during training.
- The pinned set of the dedicated environment now includes `bitsandbytes==0.50.2`. Because the pins changed, existing environments are rebuilt automatically on the next run.

## Failure and rerun

- On failure, set `state` to `failed` in `training_status.json` and record the reason.
- The output is written to a temporary name (`<name>.safetensors.partial`) and renamed only after the count and finiteness checks pass. If a check fails, the temporary file is kept and no final name is created.
- An existing result with the same name is never overwritten; the run stops.
- Do not run two jobs on the same output path at once (same rule as LoRA).

## Tests

`FullFineTuneTests` in `tests/test_model_training.py` checks:

- the estimate is close to the measurements (8-bit and standard AdamW);
- the three explanations (free memory unknown, not enough, enough);
- method validation, the memory problem in validation, and plan fields (`method`, `required_bytes`, the temporary-name prefix);
- the pinned set includes `bitsandbytes==0.50.2`;
- saving goes through the temporary name and is renamed, a same-name result is refused, and a count mismatch keeps the temporary file.

A real run (2 steps on SD1.5) is a manual check, not a test; its result is recorded in "Run check" below.
Quality on real models is outside this design (as with LoRA, it is checked after training a real model).

## Measurements (this environment, CPU, 4 threads, 15GB, 256px, batch 1)

| Optimizer | Result |
| --- | --- |
| Standard AdamW (fp32), no swap | Killed by OOM during the first step. Resident memory reached about 13.9GB (weights, gradients and Adam state alone are about 13.7GB) |
| 8-bit AdamW (`bitsandbytes` 0.50.2, CPU), no swap | Both steps completed. Peak resident about 9.4GB. Forward and backward 4–7s, optimizer 9–10s (about 13–16s per step). Loss 1.79 → 1.72 |
| Standard AdamW (fp32), 16GB swap | Both steps completed. Peak resident about 13.3GB. Forward and backward 6–8s, optimizer 11–12s (about 18–20s per step). Loss 1.83 → 1.75 |
| SGD (no state, measurement only) | Load 2.2s, peak about 7.1GB, about 5s per step (forward and backward 4.6–5.6s, optimizer 0.2s) |

8-bit AdamW runs on CPU and completed without swap. `bitsandbytes` 0.44.1 did not run on CPU, so 0.50.2 is used (it is recorded as a pinned version at implementation time).

## Open items

- 8-bit AdamW measurement on a GPU environment (not done). The CPU result is adopted first; the coefficients and the activation estimate are revised with GPU results.
- GUI: the "学習の方法" switch selects "全重み（full）". The full learning rate and the 8-bit AdamW toggle are also on the screen. The form was checked under a virtual display to pass values into the plan correctly (a real training start is not yet checked).

## Run check (manual, 6 December 2026)

Ran the training core with a plan of `method: full`, SD1.5 (`stable-diffusion-v1-5/stable-diffusion-v1-5`), resolution 256, batch 1, 2 steps, CPU, 8-bit AdamW.

- Result: `state: done`, 686 saved tensors (matches the UNet count), saved file 3.44GB.
- Loss: 0.0119 (step 1) → 0.0637 (step 2). Two steps cannot judge quality.
- Time: 50.4 seconds in total (including load and save).
- No temporary (`.partial`) file remains; only the renamed final file exists.
