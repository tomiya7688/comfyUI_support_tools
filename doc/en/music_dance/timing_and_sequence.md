# Beat grid and choreography segment sequence (pure logic)

[日本語](../../music_dance/timing_and_sequence.md)

## Summary

From BPM, time signature, and the first beat time, this computes beat and bar start times and converts them to frame numbers at the given fps. It then places a list of sections (intro, verse, chorus, and so on) on the beat grid and decides a choreography segment sequence in which sections with the same label reuse the same movement. It does not call generation models or audio analysis, and the same input always gives the same result. The implementation is `shared/music_dance/timing.py` and `shared/music_dance/choreography_plan.py`.

## Conversion from time to frame

- The start time of beat `n` is `first beat time + n × 60 / bpm` seconds.
- The start time of bar `m` is the time of beat `m × beats per bar` counted from the first beat.
- The frame number is `floor(time × fps + 1/2)`. A half frame rounds up to the next frame.
- Times are computed as Fraction. When `bpm` or the first beat time is a float, it is converted to a rational through its repr.

## Inputs

| Type | Field | Range / meaning |
| --- | --- | --- |
| `BeatGrid` | `bpm` | 30 to 300 inclusive. Finite number |
| `BeatGrid` | `beats_per_bar` | 1 to 12 inclusive. Default 4 |
| `BeatGrid` | `first_beat_seconds` | 0 or more. Default 0.0 |
| `SectionSpec` | `label` | Non-empty string (intro, verse, chorus, and so on) |
| `SectionSpec` | `bar_count` | 1 to 256 inclusive |
| Argument | `fps` | Integer from 1 to 120 inclusive |
| Argument | `movement_palette` | One or more non-empty, unique strings |

Invalid types, out-of-range values, and duplicate movement names raise `ValueError`.

## How the choreography segment sequence is decided

1. Arrange the sections in song order and advance by each section's bar count from the first bar.
2. The start frame of a section comes from its start bar time, and the end frame from its end bar time. The end frame equals the next section's start frame, so there are no gaps or overlaps.
3. A label seen for the first time is assigned a movement by cycling through the palette in order of appearance (with `k` distinct labels so far, it takes the `k mod palette size`-th entry).
4. A later occurrence of the same label uses the movement of its first occurrence and sets `reuses_motif` to true.
5. If a segment would have 0 frames, `ValueError` is raised and the fps or bpm should be reviewed.

## Output

- `ChoreographySequence`: `fps`, `total_frames` (end frame of the last section), and `segments` (segments in song order). `movement_by_label()` returns the mapping from section label to movement.
- `ChoreographySegment`: `section_label`, `occurrence` (which occurrence of the label this is), `movement`, `start_frame`, `end_frame` (exclusive), and `reuses_motif`. The `frame_count` property returns its length.

## Example

- At 120 bpm, 4/4, and 24 fps, a song with intro 4 bars, verse 8 bars, chorus 8 bars, verse 8 bars, chorus 8 bars, and outro 4 bars has 1920 total frames (40 bars × 48 frames).
- For the same song with palette `A, B, C`, movements are assigned as intro=A, verse=B, chorus=C, outro=A, and the second verse and chorus reuse B and C.

## Out of scope

- Audio loading and automatic BPM, beat, and section analysis (audio library connection).
- Calls to generation backends, motion contents (bone rotations and positions), and MMD retargeting.
- Contact and IK repair, VMD export, PMX preview, evaluation, and per-section regeneration.
- Confirmation with real songs or real VMD is not performed (not confirmed).

## Related

- Parent page: [Music to MMD Dance](README.md)
- Tests: `tests/test_music_dance_stage1.py`
