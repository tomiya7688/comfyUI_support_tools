# Migration from A1111 to Stable Diffusion WebUI Neo: feasibility and differences (Issue #35)

[日本語](../a1111_neo_migration.md)

## Summary

This document inventories the Automatic1111 (A1111) dependencies in the repository from the code. Neo's API, launch arguments, and folder compatibility cannot be checked in this environment, so they are unverified. The final migration decision and whether Neo can be launched and used as a new backend both require a real environment. The document therefore separates facts confirmed from the code from items to check in a real environment. The existing A1111 backend is not changed and keeps working as before.

## Status of the decision

| Item | Status | Reason |
| --- | --- | --- |
| Inventory of A1111 dependencies | Done (this document) | Can be confirmed from the code |
| Neo API, launch, and folder compatibility | [blocked:REAL_ENV] Unverified | Needs a real Neo installation |
| Final migration decision | [blocked:REAL_ENV] Not decided | Needs the results above |
| Launch and generation with Neo as a new backend | [blocked:REAL_ENV] Not done | Needs a real environment and models |
| Existing A1111 use is not broken | Kept in code (verified by existing tests) | This PR does not change A1111 behavior. Real-environment checks are not done |

## A1111 dependencies in the code

### API endpoints

| Endpoint | Purpose | Referenced in |
| --- | --- | --- |
| `/sdapi/v1/txt2img` | Image generation | `scripts/backend/image_generation_profile.py`, `src/comfyui_support_tools/applications/sequence/data/processing/a1111_generate_command.py` |
| `/sdapi/v1/img2img` | Image-to-image generation | `scripts/backend/image_to_image_profile.py` |
| `/sdapi/v1/interrogate` | Tag estimation from an image (A1111 standard) | `scripts/backend/image_to_image_profile.py` |
| `/sdapi/v1/interrupt` | Interrupt generation | `scripts/backend/a1111_image_generation_backend.py` |
| `/sdapi/v1/progress` | Connection check after launch (health URL) | `scripts/backend/backend_launch_spec.py` |
| `/sdapi/v1/sd-models` | Fetch checkpoint candidates | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/loras` | Fetch LoRA candidates | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/sd-vae` | Fetch VAE candidates | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/upscalers` | Fetch upscaler candidates | `scripts/backend/a1111_backend_catalog.py` |
| `/sdapi/v1/samplers` | Fetch sampler candidates | `scripts/backend/a1111_backend_catalog.py` |

`scripts/backend/a1111_api_url.py` normalizes the base API URL and removes the endpoint suffixes above.

### Launch settings (`_create_a1111_launch_spec`)

| Item | Value | Note |
| --- | --- | --- |
| Launch script | `launch.py` | Unverified whether Neo uses the same name |
| Default port | 7860 | Unverified |
| Launch flags | `--lowvram`, `--disable-safe-unpickle`, `--api` | Unverified whether Neo uses the same names |
| Shared folder flags | `--ckpt-dir`, `--lora-dir`, `--vae-dir`, `--embeddings-dir`, `--hypernetwork-dir`, `--esrgan-models-path`, `--gfpgan-models-path`, `--codeformer-models-path` | Unverified whether Neo uses the same names |
| Folder names | `Stable-diffusion`, `models/Lora`, `models/VAE`, `models/ESRGAN`, etc. | Neo folder names unverified |

### Default candidates

- Samplers: Euler a, Euler, DPM++ 2M (including Karras), DDIM, UniPC, etc. (`_A1111_SAMPLER_CHOICES`)
- Upscalers: None, Lanczos, Nearest, Latent, R-ESRGAN 4x+, etc. (`_A1111_UPSCALER_CHOICES`)

## Differences to check on the Neo side (in a real environment)

1. All endpoints above exist, and the response field names (`title`, `model_name`, `filename`, `name`, etc.) are the same.
2. The launch script name, port, the `--api` equivalent flag, and the shared folder flag names are the same.
3. The folder names for checkpoints, LoRA, VAE, and upscalers are the same.
4. The response formats of `interrupt` and `progress` are the same.
5. Compatibility of extensions (such as NudeNet) and settings files.
6. Generated results (seed, size, output location) reproduce under the same conditions as A1111.

## Coexistence policy

- The A1111 backend (`a1111`) keeps its existing registration and is not changed.
- Neo is not registered as a backend ID. Registering it before the real API and launch method are confirmed could run on wrong assumptions.
- When Neo is registered, record the confirmed results in this document and add it as a new backend ID in a separate PR.

## Re-check procedure

- `tests/test_a1111_neo_migration_inventory.py` checks the endpoint list in this document against `/sdapi/v1/` references in the source. When an endpoint is added or removed, update this document and the Japanese version in the same PR.
- Real-environment checks (launching Neo, regression checks for existing A1111 use) are run locally, and their results are added to the decision table in this document.
