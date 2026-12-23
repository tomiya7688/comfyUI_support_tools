# Music to MMD Dance (generate MMD dance VMD from music)

[日本語](../../music_dance/README.md)

## Summary

This is the parent page for a feature that takes a song (MP3/WAV/FLAC) and generates full-body dance for MMD as VMD. Audio analysis, section structure estimation, choreography planning, generation models, retargeting to MMD, contact repair, VMD export, and evaluation are implemented in stages. This page gives the overall picture and the stage boundaries. Only the pure logic for converting beat and bar times to frame numbers and for deciding the section split and the choreography segment order is implemented in this first stage. Audio analysis, generation models, GPU execution, and confirmation with real VMD are left for later stages.

- Related Issue: [#376](https://github.com/tomiya7688/comfyUI_support_tools/issues/376)
- Beat grid and choreography segment sequence details: [Beat grid and choreography segment sequence (pure logic)](timing_and_sequence.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Conversion from beat and bar times to frames, section split and deterministic choreography segment sequence | This PR (not confirmed: real-device and real VMD checks are not performed) |
| 2 | Audio loading, BPM / beat / section analysis (audio library connection) | Later |
| 3 | Generation backend connection and registry, common motion schema | Later |
| 4 | MMD retargeting, contact and IK repair, VMD export | Later |
| 5 | Evaluation, PMX preview, per-section regeneration | Later |

## Design policy

- Times are handled as Fraction so that floating-point error does not shift half-frame boundaries. Rounding rounds 0.5 up.
- Sections with the same label (such as a repeated chorus) reuse the movement of their first occurrence.
- Inputs and outputs are immutable dataclasses, and validation and deterministic computation are performed.
- Audio analysis, generation models, and file I/O side effects are kept out of the planning logic.

## Related

- Implementation: `src/comfyui_support_tools/shared/music_dance/`
- Tests: `tests/test_music_dance_stage1.py`
