# Mouth morph curve (pure logic)

[日本語](../../audio_to_mmd_face/mouth_curve.md)

## Summary

This is the pure logic that deterministically builds MMD mouth morph (あ, い, う, え, お) weight curves from a list of phoneme segments and a volume timeline. It does not load audio or estimate phonemes; it only computes from the timelines given. The output is keyframe curves that keep only the frames where the value changes. The implementation is `shared/audio_face/mouth_curve.py`.

## Inputs

| Name | Type | Meaning |
| --- | --- | --- |
| `segments` | list of PhonemeSegment | Phoneme segments, sorted by start, non-overlapping, within the duration |
| `volume_samples` | list of VolumeSample | Volume points (0 to 1), strictly increasing in time, not empty |
| `fps` | int | 1 to 120, frames per second |
| `duration_seconds` | float | Greater than 0 and at most 3600 |
| `max_weight` | float | 0 to 1, maximum vowel weight (upper limit of mouth opening) |

`PhonemeSegment` holds a start and end (seconds) and a phoneme label. Japanese vowels are `a`/`i`/`u`/`e`/`o` (matched in lowercase). Other phonemes (consonants and silence) are treated as a closed mouth.

## Output

`MouthCurveSet` holds `fps`, the total frame count `frame_count`, and `curves` per morph. `curves` is in the fixed order あ, い, う, え, お. Each `MouthMorphCurve` holds keyframe frame numbers `frames` and weights `weights`.

## Calculation rules

1. The total frame count is the quantized value of duration × fps, plus 1 (frames 0 through the last one).
2. The time of frame `f` is `f / fps`. If a vowel segment contains that time, the weight of that vowel's morph is `volume × max_weight`. Volume is linearly interpolated between the surrounding volume points. The weights of other morphs are 0.
3. Weights are rounded to 6 decimal places so that floating-point representation differences do not change the result.
4. For each morph, only the first frame, the last frame, and frames where the value changes from the previous frame are kept as keyframes.
5. Quantizing time to a frame number (`quantize_time_to_frame`) uses Decimal rounding of time × fps (half rounds up). For example, 0.05 s at 30 fps gives 2, and 0.58 s at 25 fps gives 15.

## Example

- あ for 0 to 1 s, い for 1 to 2 s, う for 2 to 3 s (10 fps, 3 s, volume 1): total frames 31. あ keyframes are `(0, 10, 30)` with weights `(1.0, 0.0, 0.0)`. い keyframes are `(0, 10, 20, 30)` with weights `(0.0, 1.0, 0.0, 0.0)`.

## Errors

Wrong types, non-finite values, out-of-range values, overlapping or too-long segments, an empty volume list, and out-of-order times raise `ValueError`.

## Out of scope

- Audio loading, phoneme and timing estimation, volume extraction.
- Smooth interpolation of mouth shapes (attack/release), consonant mouth shapes, expression, blink, gaze, and head motion.
- Calibration to PMX morph ranges, VMD export, and merging into a body VMD.
- Checks with real audio, a GPU, or a real VMD (not confirmed).

## Related

- Parent page: [Audio to MMD Face](README.md)
- Tests: `tests/test_audio_face_mouth_curve.py`
