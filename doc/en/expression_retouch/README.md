# Expression Retouch

[日本語](../../expression_retouch/README.md)

## Summary

This is the parent page for a feature that changes only the expression of an existing image, keeping the face, hair, clothing, composition, and background as far as possible. It edits only the local regions needed (eyes, eyebrows, mouth) instead of regenerating the whole image with img2img. This page shows the overall picture and the stage boundaries. Implemented in stage 1 is only the pure logic for expression presets, intensity, natural-language conversion, edit-region decisions, backend capability selection, and candidate scoring with Top-N selection. Face detection, mask generation, image generation, image evaluation, and UI are left for later stages.

- Related Issue: [#353](https://github.com/tomiya7688/comfyUI_support_tools/issues/353)
- Details of the pure logic: [Stage 1: pure logic](pure_logic.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Expression presets, intensity, natural-language conversion, edit regions and selection groups, edit plan, backend capability selection, candidate strength plan, final score, rejection, and Top-N | This PR |
| 2 | Face detection, landmarks, face-part segmentation, mask generation, and manual mask refinement | Later |
| 3 | Backend execution (masked inpaint, low-denoise img2img, instruction edit) and composite | Later |
| 4 | Expression, identity, non-target change, and quality evaluators that compute the values | Later |
| 5 | ExpressionEditResult, metadata/history, preview UI, candidate grid | Later |
| 6 | Workflow Preset integration, batch expression sheet, detailed UI controls | Later |

## Design policy

- Expressions are interpolated from neutral. Intensity 0 gives neutral, and intensity 1 gives the preset itself.
- Edits are limited to the minimum required regions. Changes outside the selected regions are reset to neutral, and the reset names are kept in the plan.
- The backend is not fixed to one; it is chosen from declared capabilities (anime/photo, mask, reference image, resolution).
- Candidates are not produced in a single shot; they are made at conservative, standard, and stronger levels, then scored and the top ones are chosen.
- Images, models, and GUI are not called. The same input always gives the same result.

## Related

- Implementation: `src/comfyui_support_tools/shared/expression_retouch/`
- Tests: `tests/test_expression_retouch.py`
- Connection to other features: #83 (VTuber Character Creator). This feature is independent as general image retouching.
