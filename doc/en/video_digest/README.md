# Digest Segment Selection from Long Videos (Stage 1, pure logic)

[日本語](../../video_digest/README.md)

## Summary

As stage 1 of Issue #284, this provides a deterministic pure function and immutable data types that build a digest plan fitting a specified duration, from per-segment scores supplied from outside and a target duration. Video loading, AI inference (VLM/LLM/Tagger), and ffmpeg execution are not included. The same input always yields the same plan; the total of selected segments never exceeds the target duration, and selected segments do not overlap.

## Scope

| Item | Handling in this stage |
| --- | --- |
| `SegmentScore` (immutable segment id, start, end, score) | Implemented (`shared/digest_selection.py`) |
| `DigestPlan` (immutable plan with target duration and selected segments) | Implemented |
| `select_digest_segments` (pure segment selection function) | Implemented |
| Video loading, shot/scene segmentation, feature extraction | Out of scope (later) |
| Score computation by VLM/LLM/Tagger | Out of scope (later). Scores are supplied externally |
| Boundary refinement, Edit Decision List, ffmpeg execution, Digest.mp4 output | Out of scope (later) |
| UI, Application wiring, Job Queue integration | Out of scope (later) |

## Input and output

- Input: a list of `SegmentScore` (may be empty) and a target duration in seconds (a positive finite real number).
- Output: a `DigestPlan`. `segments` is a tuple of the selected segments sorted by start time ascending, and `total_duration_sec` is the total length of the selected segments. When the candidates are empty, or none fit within the target, the plan has no segments.

## Selection algorithm (deterministic greedy)

1. Validate the target duration and the candidates (types and duplicate identifiers).
2. Sort by score descending. Ties are broken by start time, end time, then identifier ascending. The result does not depend on the input order.
3. Walk the sorted list and select a segment only when (a) the total after adding it does not exceed the target duration, and (b) it does not overlap any segment already selected.
4. Return the selected segments sorted by start time ascending.

Segments that merely touch at an endpoint (end equals the other's start) are not treated as overlapping.

## Numeric handling

- Segment lengths and the total check are computed with exact rationals (`fractions.Fraction`), so floating-point rounding cannot push the total over the target.
- Only finite real numbers (excluding bool) are accepted. NaN, infinity, a negative start, or an end not greater than the start raise `ValueError`.

## Future extension

Score sources (VLM, audio, motion, and so on) and later stages such as boundary refinement are meant to connect without changing the input (`SegmentScore`) and output (`DigestPlan`) of this function.
