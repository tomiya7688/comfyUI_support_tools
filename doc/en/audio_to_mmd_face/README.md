# Audio to MMD Face (generate MMD facial motion from audio)

[日本語](../../audio_to_mmd_face/README.md)

## Summary

This is the parent page for a feature that generates MMD mouth morphs (あいうえお), expressions, blinks, gaze, and head motion from speech or singing, and outputs a facial VMD that can be combined with a body VMD. It is implemented in stages. Stage 1 is only the pure logic that builds mouth morph weight curves from phoneme and volume timelines (deterministic computation, frame quantization, and validation). Audio loading, phoneme estimation models, VMD export, and checks on real PMX models are handled in later stages.

- Related Issue: [#379](https://github.com/tomiya7688/comfyUI_support_tools/issues/379)
- Mouth morph curve details: [Mouth morph curve (pure logic)](mouth_curve.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Mouth morph curve pure logic (phoneme and volume to あいうえお weights, frame quantization, validation) | This PR |
| 2 | Audio loading, phoneme and timing estimation (connecting an estimation model) | Later |
| 3 | Generation of expression, blink, gaze, and head motion | Later |
| 4 | PMX calibration, non-destructive merge into body VMD, VMD export | Later |
| 5 | Preview, lip-sync evaluation, UI/CLI | Later |

## Design policy

- Separate the deterministic parts (curve building, quantization, validation) from estimation models and external I/O as pure logic.
- Use immutable dataclasses for inputs and outputs, and raise `ValueError` for out-of-range or malformed input.
- Quantize times to frame numbers with Decimal rounding (half rounds up) so that floating-point error does not move half-frame boundaries.
- Checks that need real audio, a GPU, or a real VMD are not done in this stage. Real-device verification is not confirmed.

## Related

- Implementation: `src/comfyui_support_tools/shared/audio_face/mouth_curve.py`
- Tests: `tests/test_audio_face_mouth_curve.py`
