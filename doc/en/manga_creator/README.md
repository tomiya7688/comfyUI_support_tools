# Manga Creator (semi-automatic manga generation)

[日本語](../../manga_creator/README.md)

## Summary

Manga Creator is a higher-level Application that builds a multi-page manga from a story in stages (Issue #354). Instead of generating a whole image in one shot, it keeps editable intermediate data (page layouts, panels, dialogue) as the source of truth and generates, edits, and regenerates per panel.

This document describes the **Stage 1 (pure logic)** design. Stage 1 uses no image model, GUI, or file storage. It implements only page-layout validation, reading order, and dialogue ordering.

## Stage breakdown

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Value models for panels, page layouts, and dialogue; page-layout validation; reading order (panel order and dialogue order) | Implemented ([Page layout and reading order](page_layout.md)) |
| 2 | Story decomposition (story → scene → page → panel), Character / Location Bible | Not started |
| 3 | Section Memory, PanelSpec planning (composition, pose, expression, camera) | Not started |
| 4 | Connection to image generation backends, character consistency, per-panel routing | Not started (needs GPU and models; real-device check required outside this stage) |
| 5 | Balloon placement, Japanese typesetting, page composition, editable lettering | Not started |
| 6 | Evaluation, local repair (regeneration of problem panels), Best-of-N, save and resume, Job Queue and Workflow Preset integration | Not started |

## Stage 1 scope

- `PanelRect`: a panel rectangle in normalized coordinates (0 to 1). Rejects out-of-page rectangles, zero or negative width/height, and non-finite values.
- `PageLayout`: the panel layout of one page. Holds the reading direction (`rtl` / `ltr`). Rejects duplicate panel IDs and overlaps with positive area.
- `DialogueLine`: one line of dialogue. Holds the balloon type (normal, thought, shout, whisper, narration, caption, off_panel, electronic) and the speaking order.
- `reading_order(layout)`: returns the reading order of panels. Panels that overlap vertically are grouped into rows; rows go top to bottom, and panels within a row follow the reading direction.
- `order_dialogue_lines(layout, lines)`: sorts dialogue by "panel reading order", then "sequence", then "line_id". Rejects references to unknown panels and duplicate line IDs.

The implementation is in `src/comfyui_support_tools/shared/manga_creator/`, and the tests are in `tests/test_manga_creator_layout.py`.

## Out of scope for Stage 1 (mapping to the Acceptance items of Issue #354)

- Planning multi-page and multi-panel output from a story: not yet (Stage 2 onward). Stage 1 provides only models and validation.
- Reuse of the Character Bible and keeping the same character: not yet (Stage 2 onward).
- Layout editing UI and drag-and-drop: not yet (GUI is outside this stage).
- Separating balloon text from image generation (placement and drawing): not yet. Stage 1 only holds dialogue as text data.
- Japanese lettering (vertical text, line-break rules, fonts): not yet.
- Regenerating only problem panels, and repairing only expressions: not yet (needs a generation backend).
- Save and resume: not yet. Stage 1 does not define a storage format.
- 4-koma, webtoon, and other formats: Stage 1 has only the reading direction and the row concept. Dedicated 4-koma layout rules are not yet included.

The following is not verified. Every item that needs real images or models is unverified.

## Related

- [Page layout and reading order (Stage 1 details)](page_layout.md)
- [Txt2GIF Anime frame plan](../txt2gif_anime/frame_plan.md) (an earlier example that also started from pure logic)
