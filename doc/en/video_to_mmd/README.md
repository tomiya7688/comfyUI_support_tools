# Video to MMD Motion Stage 1 (pure conversion from joint time series to VMD-equivalent data)

[日本語](../../video_to_mmd/README.md)

## Summary

As the first stage of Video to MMD Motion (Issue #378), this provides pure logic that converts a time series of externally obtained joint positions into a per-bone VMD-equivalent intermediate representation (the existing `VmdMotion`). It uses no pose estimation model, video processing, or GPU. Joints whose confidence is below a threshold are treated as missing and interpolated; interpolated spans are recorded with confidence 0.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Validation of joint samples (frame, joint name, position, confidence) | Implemented (`shared/motion/joint_motion.py`) |
| Shortest rotation of each bone from rest to current direction (world rotation) and conversion to local rotation | Implemented |
| Center (hip) translation (difference from rest times scale) | Implemented |
| Confidence-threshold missing handling and interpolation from neighboring frames | Implemented |
| Per-bone confidence series with interpolation flag | Implemented |
| Writing VMD format | Uses the existing `vmd_format.py` (no real-device check in this stage) |
| Pose estimation (GVHMR, WHAM, 2D pose), person tracking, camera/floor estimation | Out of scope (later) |
| Coordinate system conversion (right-handed / left-handed) | Out of scope (input is assumed to be MMD-style, Y-up) |
| Foot contact repair, IK, twist repair, keyframe reduction, PMX preview | Out of scope (later) |
| Unconfirmed items | GPU execution, real videos, and loading in MMD itself are not confirmed |

## Input and output

- Input: a list of `JointSample(frame, joint, position, confidence)`, a rest pose (positions of all 15 joints), a confidence threshold (default 0.5), a scale, and bone links.
- Output: `JointMotionResult(motion, confidences)`. `motion` is a `VmdMotion`; `confidences` is a list of `BoneConfidence` per bone and frame.

## Assumptions

- In the rest pose, each bone's local axes are assumed aligned with world axes.
- A bone's rotation is the shortest rotation from its rest direction to its current direction (world rotation), converted to local by multiplying with the inverse of the parent's world rotation.
- Missing frames are interpolated in world rotation and translation from neighboring valid frames (held at the nearest value when only one side exists).
- A bone with no valid joints at all raises an error.

## Next

Later stages connect pose estimation output to this conversion and handle foot contact repair, keyframe reduction, and PMX preview.
