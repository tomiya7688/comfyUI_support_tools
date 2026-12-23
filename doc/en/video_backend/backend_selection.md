# Video backend selection and resolution (pure logic)

[日本語](../../video_backend/backend_selection.md)

## Summary

This is the pure logic for choosing among the three video backends, Built-in libav, Bundled FFmpeg CLI, and External FFmpeg CLI. It covers candidate enumeration, priority, the availability result type, and resolution. It does not search files, start external processes, or load libav; file existence checks are injected as a function. The implementation is `shared/video_backend/backend_selection.py`. The parent Issue is #228, and this page covers stage 1 only. The Japanese page is the canonical version.

## Backends and priority

| Backend | Value | Priority (auto) |
| --- | --- | --- |
| Built-in libav | `built_in_libav` | 1 |
| Bundled FFmpeg CLI | `bundled_cli` | 2 |
| External FFmpeg CLI (user-specified) | `external_cli` | 3 |

The user selects `auto` or one specific backend. `auto` tries candidates in priority order and adopts the first one that satisfies the required capabilities. A specific mode does not fall back to another backend; if it is unusable, resolution fails, so the choice is never silently changed.

## Capabilities

`probe` (metadata), `frame_extract` (single-frame extraction), `reencode`, and `remux_repair`. In stage 1, Built-in is expected to cover probe and frame_extract; other capabilities go to a CLI backend.

## Flow

1. `enumerate_backend_candidates` builds candidates in priority order from the bundled directory and external paths (no file access).
2. The caller builds an `Availability` per kind.
   - CLI: `evaluate_cli_candidate` checks ffmpeg and ffprobe with the injected `exists`.
   - Built-in: `evaluate_builtin_candidate` converts the load result.
3. `resolve_backend` picks the backend from the mode and required capabilities. A kind with no judgement is treated as "not evaluated" and rejected.
4. `BackendResolution.require_kind()` returns the selected kind; otherwise it raises `BackendUnavailableError` listing each rejection reason.

## Stage 1 scope and follow-up

- In scope: candidate enumeration, priority, availability result type, resolution, unit tests.
- Follow-up: wiring real file discovery, version/health/capability queries for ffmpeg/ffprobe, the actual libav load, the VideoCapability and backend implementations, migrating representative features (Screenshot from Movie, Video Reencoder, FFmpeg Repair, Touka), removing direct ffmpeg lookup from the GUI, settings UI, PyInstaller onedir packaging, and license metadata management.

## Related

- Parent Issue: #228 Redesign FFmpeg dependency into Built-in libav, Bundled CLI, and External CLI
- #227 Move externally dependent features to Built-in implementation and External Adapter
- #439 Video Frame Analysis Normalization (the shared contract for judgements is connected later)
