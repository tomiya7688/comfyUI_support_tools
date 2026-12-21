# Music to MMD Dance Choreography Section Plan (Stage 1)

[日本語](../../music_to_mmd_dance/README.md)

## Summary

As Stage 1 of Music to MMD Dance (Issue #376), this provides pure logic that builds a choreography section plan (`ChoreographyPlan`) from beat times and a per-beat intensity curve. Section splitting reuses `split_sections` in `shared/camera_director_core.py` from MMD Camera Director (#380). Audio analysis, 3D motion generation, VMD export, PMX preview, and GPU processing are out of scope for this stage. Nothing has been verified on real music, real models, or VMD, so these remain unconfirmed.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Section plan (`plan_choreography`) | Implemented (`shared/music_dance_planner.py`) |
| Section splitting | Reused (`split_sections` in `shared/camera_director_core.py`) |
| BPM specification and estimation | Implemented (explicit value first; otherwise the median beat interval) |
| Intensity tier and movement type | Implemented (provisional categories: `calm` / `mid` / `high`) |
| Motif reuse ID | Implemented (sections with the same tier and beat count share an ID) |
| Audio analysis (beat and intensity extraction) | Out of scope (later stage; inputs are given as numbers) |
| 3D motion generation and backend selection | Out of scope (later stage) |
| VMD export and PMX preview | Out of scope (later stage; unconfirmed) |
| Partial section regeneration | Out of scope (later stage) |

## Inputs and Outputs

- Inputs are beat times in seconds (strictly increasing), a non-negative intensity value per beat (same length as the beat times), minimum and maximum beats per section (the maximum must be at least twice the minimum), a change threshold, and an optional BPM.
- The output contains the BPM, the total beat count, and a list of sections (start beat, end beat exclusive, start and end times, intensity tier, movement type, and motif ID). `to_dict()` converts it to a dictionary of plain values.

## Processing

1. Validate the beat times and the BPM. If there is only one beat, a BPM must be given.
2. Split the intensity curve into sections with `split_sections`.
3. A section's end time is the time of the next beat. The last section adds the median beat interval.
4. Normalize each section's mean intensity by the overall maximum, then classify it as `calm` (below 0.33), `mid`, or `high` (0.66 or above). If the overall maximum is 0, every section is `calm`.
5. Provisionally map `calm`→`sway`, `mid`→`step`, and `high`→`burst`. Later stages will replace these with atomic movements or similar.
6. Sections with the same tier and beat count share the `motif_id` of the first such section. This is the basis for reflecting repeated parts such as the chorus in the choreography.

## Tests

- `tests/test_music_dance_planner.py`: section splitting at an intensity step, agreement of section times with beat times, BPM estimation and specification, intensity tiers, motif reuse, dictionary conversion, a single beat, and invalid inputs.

## Later Stages

- Stage 2: audio analysis (beat, intensity, and section extraction) connected to the plan.
- Stage 3: swappable 3D motion generation backends, MMD retargeting, and VMD export.
- Stage 4: PMX preview, evaluation, and partial section regeneration.
- None of the above has been verified in this stage.

## Dependency

- `camera_director_core.py` is taken unchanged from the #380 branch. Until #380 is merged into main, this PR contains the same file.
