# Character animation (pure logic)

[日本語](../../character_animation/README.md)

## Summary

This is the parent page for generating animation that keeps the identity and fixed regions of a character's source image (standing art, front view, single illustration). It is handled as an application independent of txt2mov. It does not call generative models, ComfyUI, or the GPU. It implements request validation, the shared backend contract and registry, evaluation (fixed-region pixel drift and per-part identity drift), the retry decision, and capability-based dispatch as pure logic. The implementation lives in `shared/character_animation/`.

- Related Issue: [#263](https://github.com/tomiya7688/comfyUI_support_tools/issues/263)
- Frame sequence plan: `shared/character_animation/frame_plan.py` (stage 1)

## Structure

| Module | Responsibility |
| --- | --- |
| `request.py` | Validation of the start request (1 or more reference images, prompt, mode, strengths, duration, fps) |
| `backend_contract.py` | Shared backend contract (describe / capabilities / health / animate / cancel) and a name-based registry |
| `evaluation.py` | Mean fixed-region pixel drift, per-part cosine distance, hard-reject decision |
| `review_loop.py` | Next action from evaluation (accept / raise identity / freeze region / stop), Best-of-N selection |
| `routing.py` | Dispatch to a backend chosen by the capability the mode needs |

## Request handling

- Reference images: 1 to 8. The first image is the canonical image, and a single image is enough to start.
- Modes: `precision_idle`, `expression`, `pose_full_body`, `prompt_view`. Small motion (`precision_idle`) requires the precision small-motion capability (`precision_small_motion`), expression (`expression`) requires the face-expression capability (`face_expression`), full-body motion (`pose_full_body`) requires the full-body capability (`full_body_motion`), and prompt view (`prompt_view`) requires the `prompt_view` capability.
- Backends are registered by name and selected by capability, so callers do not need to know the backend type. Backends whose health is `unavailable` are never dispatched to.

## Evaluation and retry

- Fixed-region pixel drift is the mean absolute pixel difference inside the mask, scaled to 0 to 1 (default limit 0.02).
- Identity is judged per part (face, hair, clothing, accessories) by cosine distance of feature vectors (default limit 0.15). The feature extraction model is provided separately.
- Exceeding either limit is a hard reject. Identity drift raises identity strength; pixel drift strengthens the fixed region; the retry stops at the attempt limit (default 3).
- Best-of-N chooses the lowest-score candidate that is not hard-rejected.

## Not yet done (requires a real environment or a decision)

- Live connection of the Wan2.2 Animate ComfyUI backend and import of the official workflow: [blocked:REAL_ENV] (needs a real ComfyUI environment and the workflow file)
- Feature extraction (face and hair embeddings) and real generation with LivePortrait or TPS: [blocked:GPU]
- Tuning of real generation quality and thresholds, and choice of backends with confirmed licenses: [blocked:DECISION]

## Related

- Frame sequence plan: separate from the [frame plan](../txt2gif_anime/frame_plan.md); character animation keeps its own `frame_plan.py`.
