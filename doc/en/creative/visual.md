# Visual creation and storyboards

[日本語](../../creative/visual.md)

Status: proposed design, not implementation evidence. Reviewed 2026-12-31. This is a design summary; linked Japanese sections and Issues retain detailed acceptance criteria.
## #800–801 Video assets and timeline
Generate backgrounds, characters, expressions, poses, props, alpha assets, loops, titles, subtitles, effects, narration, music and 3D assets. Track resolution, aspect, fps, duration, alpha, color, sample rate, anchors, version and rights. Script-to-shot planning uses stable scene/shot IDs, dialogue, camera, timing and transitions; distinguish suggestions from confirmed choices. Export subtitles and manifests; verify editor-specific formats before adoption.
## #802 Storyboard Studio
Standalone manual and AI editing: draw, import scans, layers, reorder/split/merge panels, camera arrows, notes, dialogue, sound and duration. Stable shot IDs, locked references, region regeneration, review annotations, revisions, undo and autosave. Japanese storyboard sheets and animatic preview; PDF/PNG/JSON/CSV and timeline handoff. Initial three-panel workflow tests approval, undo, locks and export.
## #803 Drawing Studio
Enable people without drawing skills to create their own art. Standalone GUI/CLI with manual canvas, brushes, pressure, palette, selection, masks, transforms, layers, undo, recovery and standard image export. Separate document from AI backend; assess OSS and existing Image Drawer reuse. AI rough-to-line-to-color-to-shading and partial repair are optional candidates or layers; protect locked regions and reject stale revisions. Verify performance, color, tablet support and layered formats before adoption.
## #804 Guided drawing
Optional construction lines, perspective, anatomy, palette, shading, stroke assistance and practice mode. Adjustable assistance, no forced AI, guides excluded from output. Evaluate actual beginner outcomes; no learning-effect guarantee.
