# Novel authoring

[日本語](../../creative/novel.md)

Status: proposed design, not implementation evidence. Reviewed 2026-12-31. This is a design summary; linked Japanese sections and Issues retain detailed acceptance criteria.
## #751, #805 Editor foundation
Standalone GUI/CLI, offline manual writing, chapters/scenes, ghost text, Tab accept, Esc reject, partial acceptance, streaming and cancellation. Compare at least two OSS engines (CodeMirror, Monaco, ProseMirror, Tiptap Core, Lexical or Qt) using Japanese IME, long text, ruby, emphasis, vertical writing, accessibility, latency, memory and licensing. Record ADR; no engine selected. Horizontal editing with vertical preview is a fallback.
Public NovelDocument with stable IDs, UTF-8 text, annotations and revisions; EditorPort for snapshot, selection, transaction, changes, undo, decorations and composition. Avoid engine-only persistence and duplicate history. Export TXT/MD/DOCX/EPUB with loss warnings.
## #755–756 Generation
Scene request includes plot, character references, emotion, surrounding text, constraints, style and revision. Versioned prompt templates validate variables, separate references from instructions and retain author constraints. Preview candidates before acceptance; reject stale results.
## #768–771 Editing
Kakuyomu ruby and emphasis syntax, verify official format; no automatic posting. Fill-in-middle preserves fixed boundaries, continuity and character knowledge. Narrative direction and ending are independent; do not force rescue or moral resolution. Transactions capture before/after, range, selection and revision; one undo per accepted AI edit, IME commit boundaries, redo invalidation, atomic multi-chapter edits. Test cancellation, stale proposals, Unicode and recovery.
