# Pixiv Dataset Downloader (organize works you can access into a local dataset)

[日本語](../../pixiv_dataset/README.md)

## Summary

This is the parent page for organizing Pixiv works that you can access yourself into a local dataset. Stage 1 implements, as pure logic with no external communication, the work metadata, provenance, permission flags, storage layout planning, and exact-match (sha256) duplicate grouping. Authentication and search via PixivPy3, downloading, UI, and Job Queue integration are left for later stages. Permissions (training and redistribution) are never inferred; they default to `unknown`.

- Related Issue: [#368](https://github.com/tomiya7688/comfyUI_support_tools/issues/368)
- Related: #356 Dataset Curator / Caption Planner, #55 LoRA Generator, #225 UPD

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Models for work metadata, provenance, and permission flags; storage path and filename planning; sha256 exact-match duplicate grouping (pure logic) | This PR |
| 2 | PixivSourceAdapter (PixivPy3), authentication and health check, safe storage of the refresh token | Later |
| 3 | Fetching by tag / creator / bookmark / ranking; handling of ugoira originals and converted output | Later |
| 4 | Download itself, rate limit, retry, backoff, resume, Job Queue integration | Later |
| 5 | Near-duplicate detection (perceptual hash, embedding similarity), local quality filter | Later |
| 6 | QueryPreset storage, handoff to #356 Dataset Curator, UI, CLI | Later |

## Stage 1 deliverables

- Work metadata (`PixivWorkMetadata`): holds work ID, creator, type, page count, raw tags, dates, and restriction flags, and validates numeric IDs, known types, and the page count range. It contains no credentials.
- Provenance (`SourceProvenance`): holds the work ID, creator, source URL, and training/redistribution permission states. Each state is one of `unknown` / `allowed` / `disallowed` / `user-reviewed`, defaulting to `unknown`.
- Storage planning (`plan_work_layout`): derives paths only from the work ID and page number, such as `works/<work_id>/images/<work_id>_p<NNNN>.<ext>`. Titles and creator names never enter paths.
- Duplicate grouping (`group_exact_duplicates`): given (key, sha256) pairs supplied by the caller, returns groups of identical content. It never deletes anything; the groups are data for #356.

## Design policy

- Stage 1 logic contains no external communication, no PixivPy3 calls, and no real file writes.
- Permissions are never inferred as `allowed`; unknown stays `unknown`. Automatic redistribution is out of scope.
- Output order does not depend on input order.
- Pixiv-specific API handling is confined to the adapter in a later stage, so the UI and Dataset Curator do not depend on API details.

## Not confirmed / left for later

- The ugoira storage format (separating originals from frames and converted output) is decided in stage 3. The stage 1 layout covers image pages only.
- Near-duplicate detection, rate limit, retry, resume, QueryPreset, Job Queue integration, UI, and CLI are not implemented.
- Verification against live Pixiv and real image downloads is not confirmed. Stage 1 tests use no network and no real files.

## Implementation and tests

- Implementation: `src/comfyui_support_tools/shared/pixiv_dataset/` (`models.py` / `layout.py` / `dedupe.py`)
- Tests: `tests/test_pixiv_dataset_planner.py`
