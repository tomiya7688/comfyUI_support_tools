# Txt2GIF Anime (generate short looping animated GIFs from text)

[日本語](../../txt2gif_anime/README.md)

## Summary

This is the parent page for a feature that generates short looping animated GIFs of 0.5 to a few seconds from text. It is separate from long-form video generation (txt2mov) and targets few-frame loop assets that repeat the same composition. This page gives the overall picture and the stage boundaries. Only the frame planning pure logic (frame count, frame rate, loop length, delays, and time distribution) is implemented in this first stage. Model calls, GIF writing, and UI are left for later stages.

- Related Issue: [#347](https://github.com/tomiya7688/comfyUI_support_tools/issues/347)
- Frame planning details: [Frame plan (pure logic)](frame_plan.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Frame plan pure logic (frame count, fps, loop length, delays, time distribution) | This PR |
| 2 | MotionIntent parsing, canonical still generation, motion preset registry | Later |
| 3 | Backend connections such as limited-motion and AnimateDiff loop | Later |
| 4 | Loop evaluator, anime consistency evaluator | Later |
| 5 | GIF encoder (palette / dither / file size), preview, candidate Top-N | Later |
| 6 | Job Queue / Workflow Preset integration, UI, CLI/API | Later |

## Design policy

- Do not require a txt2mov backend.
- Repeat the same moment and composition, and limit motion to a few regions.
- Use immutable dataclasses for input and output, with validation and deterministic calculation.
- Decide GIF delays as integers in units of 1/100 second.
- Keep generation and writing side effects out of the planning logic.

## Related

- Of the completion criteria in Issue #347, this stage covers only the frame planning pure logic and its unit tests. The remaining items are handled in later stages.
- Implementation: `src/comfyui_support_tools/shared/gif_anime/frame_plan.py`
- Tests: `tests/test_gif_anime_frame_plan.py`
