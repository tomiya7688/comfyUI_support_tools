# Per-person MMD VMD generation from dance videos

[日本語](../ダンスモーション生成.md)

## Summary

Design document for generating per-person MMD VMD files from dance videos (Issue #511). The input is one of four kinds, detected automatically: a video of one human, a video of several humans, a video of one MMD model, or a video of several MMD models. At present only the first stage is implemented: pure logic that does not call any estimation model.

## Stages and status

| Stage | Content | Status |
| --- | --- | --- |
| Stage 1 | VMD keyframe format (`shared/motion/vmd_format.py`), time-order and frame-number validation, per-person track split and merge (`shared/motion/person_tracks.py`) | Implemented (unit tests included) |
| Stage 2 | Automatic detection of the input kind, pose estimation, person ID tracking | Not started |
| Stage 3 | External model adapters (ONNX / PyTorch / safetensors / TorchScript), GPU first, CPU must work | Not started |
| Stage 4 | Measurement against the acceptance criteria and a confidence report | Not started |

## Stage 1 pure logic

- `VmdBoneFrame` / `VmdMorphFrame` / `VmdMotion`: data types for the VMD v2 format and conversion to bytes.
- `validate_keyframes`: checks that frame numbers are integers in the uint32 range, that values are finite, and that no bone/frame pair appears twice. Duplicates are rejected even when their contents are identical.
- `sort_keyframes`: after validation, sorts by frame number (bone name breaks ties within a frame). The same input always gives the same output.
- `split_by_person`: splits person-tagged keyframes into per-person tracks and returns them in ascending person ID order.
- `merge_person_tracks`: merges several segments of the same person into one track. When the same bone and frame carry different values, it raises an error because the correct value cannot be chosen.

Stage 1 uses no video, GPU, or external model, so it has not been checked against real VMD files or in MMD itself (not confirmed).

## Acceptance criteria (not measured)

These five items were fixed before implementation. Stage 1 does not measure them.

- Usable as MMD VMD (choreography reproduced, manual correction smaller than redoing the work)
- Identity swaps (count per minute)
- Foot sliding while grounded
- Joint error in mm (only where ground truth exists)
- Miss rate of low-confidence segments

If a criterion is not met, the measured numbers and the broken segments are reported as they are.

## Related

- [VMD format](../../src/comfyui_support_tools/shared/motion/vmd_format.py)
- #376 Music to MMD Dance / #378 Video to MMD Motion / #379 Audio to MMD Face / #380 MMD Camera Director / #381 MMD Model Doctor
- #233 Built-in AI model and third-party binary license/notice management
