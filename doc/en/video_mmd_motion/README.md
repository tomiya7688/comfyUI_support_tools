# Video to MMD Motion (video to MMD motion)

[日本語](../../video_mmd_motion/README.md)

## Summary

This is the parent page for a feature that recovers full-body motion from a person video, retargets it to an MMD skeleton, and exports it as VMD. It gives the overall picture and the stage boundaries. In this first stage, only the deterministic post-processing of joint position time series (confidence-based exclusion, short-gap interpolation, and moving-average smoothing) is implemented as pure logic. The implementation is `shared/video_motion/joint_series.py`.

- Related Issue: [#378](https://github.com/tomiya7688/comfyUI_support_tools/issues/378)
- Joint series post-processing: [Joint series post-processing (pure logic)](joint_series.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Joint series post-processing pure logic (confidence exclusion, gap interpolation, smoothing) | This PR |
| 2 | Video loading, person tracking, and 2D/3D pose estimation backend connections (such as GVHMR) | Later |
| 3 | Camera and floor separation, foot contact repair, motion cleanup | Later |
| 4 | MMD retarget, IK and twist repair, keyframe reduction, VMD export | Later |
| 5 | PMX preview, manual correction UI | Later |

## Unverified items

- Behavior on real videos, GPUs, and pose estimation models is not verified in the first stage. Hardware verification is not confirmed.
- First-stage functions do not define a coordinate system or unit. They use the same coordinate system as the input.

## Related

- Related Issues: #1 development roadmap, #228 Video Capability, #263 Character Animation, #376 Music to MMD Dance (destination of reference motion)
