# Model training (LoRA)

[日本語](../モデル学習.md)

## Summary

A feature that trains LoRA on SD1.5 and SDXL models inside the app. Training runs in a dedicated environment (`user_data/training_env`), which the app creates automatically, so users never install training tools by hand. It prefers an NVIDIA GPU (CUDA) and falls back to the CPU. It is independent of Nuno (clothing / Fashionpedia).

## Status

| Item | State |
| --- | --- |
| Automatic dedicated environment (venv, pinned versions, GPU/CPU choice) | Implemented (`scripts/backend/model_training_env.py`) |
| Plan creation and validation (family detection, data check, value ranges) | Implemented (`scripts/backend/model_training_plan.py`) |
| Trainer (diffusers + peft, LoRA, MSE loss, save and reload) | Implemented (`tools/model_training/lora_trainer.py`) |
| CPU proof with a public test model | Implemented (`tools/model_training/prove_cpu.py`) |
| External engine (kohya sd-scripts) | Not implemented. The plan accepts only `in_app` as `engine` |
| GUI tab (Model training) | Implemented (`scripts/tabs/model_training.py`). Input check, start, and log view |
| Run orchestration | Implemented (`scripts/backend/model_training_runner.py`). Saves the plan and starts the trainer |
| Full fine-tuning | Implemented (plan `method` set to `full`). Design and run check: [full-weight fine-tuning design](model_training_full_finetune.md). selectable on the screen as "全重み（full）" |

## Structure

1. **Plan (GUI side)**: the form input becomes a `TrainingInputs`. The family (SD1.5 / SDXL) is detected, and a plan JSON is saved. The GUI never imports the trainer; it only hands over the JSON.
2. **Dedicated environment**: created under `user_data/training_env/venv`. Versions are fixed in `PINNED_PACKAGES`. A `ready.json` fingerprint (versions and index URL) must match to skip installation. A change in GPU availability changes the fingerprint, so the install runs again.
3. **Trainer**: runs in the dedicated environment's Python as `lora_trainer.py --plan <plan JSON> --device auto`. `auto` picks CUDA, then MPS, then CPU. Progress and the result go to `training_status.json`.

## Method (in_app)

- The base model is loaded with diffusers. Images become latents through the VAE, and captions become embeddings through the text encoder(s).
- A peft LoRA is attached to the UNet (`to_q`, `to_k`, `to_v`, `to_out.0`), and only the LoRA weights are trained.
- Each step adds noise and minimizes the MSE between the predicted and actual noise.
- The result is saved as a diffusers-format safetensors file. After saving, the file's contents are checked (LoRA weights exist and every value is finite). Loading it back into the base model and confirming that the output changes is done by the CPU proof (`prove_cpu.py`).
- Safety and re-run rules: only `.safetensors` base models are accepted (`.ckpt` is refused because it is pickle-based). Each run gets a new output name and never overwrites an existing LoRA. Two runs cannot use the same output folder at once. On failure, `training_status.json` is set to `failed`.

## CPU proof

Run `python tools/model_training/prove_cpu.py`. It uses a small public test model (`hf-internal-testing/tiny-stable-diffusion-pipe`) and three images. It trains for 20 steps on CPU only, reloads the LoRA, and checks that the output changes.

Recorded output (this environment, CPU):

```
学習結果: {"state": "done", "device": "cpu", "steps": 20, "steps_done": 20, ...}
読み戻し: LoRA の層 96 個 / 出力の画素差の平均 0.006488
結果: 証明できました
```

Note: the proof shows that training, saving, and reloading work and that the output changes. The model has about 1.4M parameters and is only for testing, so the loss curve says nothing about image quality. Quality is judged after training a real model.

## Family Training Profile (stage 1, pure logic)

`src/comfyui_support_tools/shared/training_profile_family.py` returns recommended values (rank, learning rate, resolution, precision) for each detected family (SD1.5 and SDXL). A manual family selection and per-field overrides take precedence. When the family is unknown, the base values (same as the existing UI defaults) are used. For a Strategy Resolver result, only missing fields are filled from the family, and manual overrides always win. GUI, training runs, GPU, and real models are out of scope. The values are initial defaults and are not yet verified on real hardware.

## Tests

`tests/test_model_training.py` covers family detection from tensor layout and file names, refusal of unreadable files, data checks, validation, plan saving, environment markers (first install, skipped re-run, reinstall after GPU change, no marker after a failed install), and the trainer's device choice. It performs no real installs or downloads.

## Open items

- Automatic installation of kohya sd-scripts and running `train_network.py`. The source version pin is decided then.
- Measuring a real SD1.5 model on CPU, and running on a GPU environment.
- Family detection uses file-name markers plus the safetensors header (metadata and tensor shapes); tensor data is not read. A file that cannot be read is refused before training starts. Known limits: SDXL uses a center crop, and the original size and crop offset are passed as the time conditions.
- Family Training Profile, later stages: integration into the training inputs (no Strategy Resolver or Training Profile Registry exists in this repository yet), GUI family selection, FLUX and Qwen-Image defaults, and verification of the recommended values on real hardware.
- The dedicated environment is rebuilt when pinned versions or the GPU/CPU choice change. A failed install leaves no marker, so the next run installs again.
