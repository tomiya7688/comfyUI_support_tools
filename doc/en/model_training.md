# Model training (LoRA and fine-tuning)

## Summary
Make existing image-generation models (SD1.5, SDXL, and others whose family can be identified from the file header) trainable as an app-wide feature. This is not part of Nuno or Touka. Training gets its own tab, "モデル学習".
Two targets:

- **LoRA training**: keep the base model unchanged and produce a small add-on file (LoRA). This is built first.
- **Fine-tuning**: retrain the model checkpoint itself. It needs much more GPU memory and time, so it comes after LoRA.

Two ways to run training:

- **Call an external training tool** (recommended, built first): run tools such as kohya-ss sd-scripts in a dedicated environment. The app only builds the settings, requests the run, and tracks logs and outputs. Apps talk only through APIs or executables (ARCH rules).
- **Built-in implementation**: run training inside the app with libraries such as diffusers. This adds dependencies, so it is considered after the external tool.

## Background and related code
- Issue #31 "Add LoRA training" is the requirement source. Its completion criteria: a training job can start for at least one model family; settings and outputs are tracked; a trained LoRA can be selected from the generation side.
- `src/comfyui_support_tools/shared/model_identity.py` and `doc/model_structure.md`: identify the SD1.5, SDXL, Flux, and Anima families from the header. Reused to check the base model.
- `scripts/backend/touka_training_plan.py`: a training plan saved as JSON and handed to the trainer (for Touka). The job format follows the same approach.
- Real training needs a GPU. The cloud container cannot run it, so the real run is verified on the user's local GPU.

## Scope (stage 1)
1. Base model: choose a checkpoint from the existing model list whose family can be identified. Unidentified models are not selectable, or show a warning.
2. Training data: a folder of images with caption `.txt` files. Show the image count and caption coverage before starting.
3. Settings: per-family defaults (resolution, learning rate, step count, LoRA rank) as presets.
4. Job: save the settings as JSON and launch the external trainer. Show logs and the output location.
5. Outputs: record the output path, the settings used, and the base model family. Surface the trained LoRA in the generation side's LoRA list.

## Out of scope (for now)
- Automatic generation or tagging of training data (separate Issue).
- Multi-GPU distributed training.
- Automatic installation of the training tool (the user prepares the dedicated environment).

## Failure handling
- Input problems (zero images, missing captions, unknown family) stop before start, with the reason shown on screen.
- Launch failures or early exits record the logs and exit code in the output record. Partial outputs never overwrite the final destination.

## Verification
- Plan creation, validation, and saving are tested without a GPU. Test data is created in a temporary folder; no training data is stored in the repository.
- The real training run is done once on the user's local GPU, and the result is reported.
