# External model acquisition

[日本語](../外部モデル取得.md)

## Summary

External pretrained models such as those on Hugging Face are fetched at a pinned commit recorded in a registry, checked by SHA-256, and only then placed. The fetch logic is `scripts/backend/external_model_hub.py`; the registry is `scripts/backend/external_model_registry.json`. `tools/models/build_registry.py` fills the revision and SHA-256 mechanically from the public API. A GUI button per feature will call the same fetch function.

## How it works

1. Add the model to the registry (id, source repository, feature, slot, files, licence).
2. `build_registry.py` fills the pinned revision (commit), size and SHA-256 from the public API.
3. `fetch_model` downloads from the pinned URL into `.part`, checks size and SHA-256, and only then renames the file.
4. On mismatch it deletes `.part` and raises `ModelIntegrityError`; nothing is placed.
5. `model_status` returns `not_fetched`, `fetched` or `corrupt` for display.

## Rules

- A model with no pinned revision is not fetched.
- HF_TOKEN is read only from the environment and sent only in the Authorization header. It never appears in URLs, logs or error messages.
- Placement paths reject `..` and absolute paths.
- Licences are recorded in the registry. Models are fetched by the user, not redistributed.

## Initial registry entries

- `sd15`: Stable Diffusion 1.5 (creativeml-openrail-m), `v1-5-pruned-emaonly.safetensors`.
- `sdxl-base-1.0`: Stable Diffusion XL base 1.0 (openrail++), `sd_xl_base_1.0.safetensors`.

## Not yet done

- The GUI button is not implemented.
- Only single-file models are supported; diffusers folder layouts are not.
