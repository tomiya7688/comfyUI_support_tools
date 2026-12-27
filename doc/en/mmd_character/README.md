# MMD Character Creator rig, morph and physics spec (pure logic)

[日本語](../../mmd_character/README.md)

## Summary

As stage 1 of MMD Character Creator (Issue #375), this provides only the **rig (bone), morph, and physics (rigid body / joint) specification data** that precedes PMX generation, along with its **validation logic**. Model generation, PMX writing, GUI, and external backends are out of scope. Everything is a pure function over immutable data; no real model or PMX is used.

## Scope

| Item | Stage 1 handling |
| --- | --- |
| `MmdRigSpec` (immutable rig, morph, and physics data) | Implemented (`shared/mmd_rig_spec.py`) |
| MMD standard bone table (simplified hierarchy) | Implemented (`standard_bone_specs`) |
| Required morph table (blink, basic expressions, あいうえお) | Implemented (`required_morph_specs`) |
| Bone hierarchy validation (duplicates, parent existence, single root, cycles, required bones) | Implemented (`shared/mmd_rig_validation.py`) |
| Morph panel and required morph validation | Implemented |
| IK (foot IK) reference and iteration validation | Implemented |
| Rigid body and joint reference, range, and spring validation | Implemented |
| Collect all errors and raise (`collect_rig_spec_errors` / `validate_rig_spec`) | Implemented |
| Skinning weight and vertex data generation | Out of scope (later stage) |
| 3D generation, mesh cleanup, autorig adapters (SkinTokens / UniRig, etc.) | Out of scope (later stage) |
| VRM / VRoid route and Free3D route switching | Out of scope (later stage) |
| Vertex morph generation for expressions and あいうえお shapes | Out of scope (later stage) |
| Automatic rigid body and joint inference (hair, skirt, etc.) | Out of scope (later stage) |
| PMX writing, PMX reading, and running PMX validation | Out of scope (later stage) |
| Preview (T-pose, walk, physics simulation) | Out of scope (later stage) |
| GUI (Basic / Advanced / Review) | Out of scope (later stage) |
| Verification on real models and real PMX files | Not confirmed (this stage uses no GPU or model inference) |

## Data model

- `BoneSpec(name, parent)`: one bone. Only the root (`全ての親`) has `parent` set to `None`.
- `MorphSpec(name, panel)`: one vertex morph. `panel` is the MMD panel number (1: eyebrow, 2: eye, 3: mouth, 4: other).
- `IkChainSpec(name, effector_bone, chain_length, loop_count)`: one IK chain.
- `RigidBodySpec(...)`: one rigid body. Follow bone, collision group (0 to 15), non-collision mask (0 to 0xFFFF), shape (sphere / box / capsule), size, mass, damping / restitution / friction (0 to 1), mode (0 / 1 / 2).
- `JointSpec(...)`: a joint between two rigid bodies. Move and rotation limits and move and rotation springs (three components each).
- `MmdRigSpec(bones, morphs, ik_chains, rigid_bodies, joints)`: an immutable aggregate. Lists are converted to tuples on construction.

## Validation rules

- Bones: names are non-empty and unique. The root is exactly `全ての親`. Every parent exists. Walking up parents reaches the root without a cycle. All names in the MMD standard bone table are present.
- Morphs: names are non-empty and unique. Panels are 1 to 4. Required morphs (blink, smile, angry, sad, surprised, あいうえお) are present.
- IK: names are unique. Required IKs (`左足ＩＫ`, `右足ＩＫ`) are present. The effector bone exists. Chain length and loop count are integers of at least 1.
- Rigid bodies: the follow bone exists. Collision group, mask, shape, and mode are within their allowed values. Size is three positive reals. Mass is 0 or more. Damping, restitution, and friction are 0 to 1.
- Joints: both connected rigid bodies exist. Limits are three components each, and each lower limit is less than or equal to its upper limit per axis. Spring values are three components each, all 0 or more.
- Numbers must be finite reals (bool, NaN, and infinity are rejected).
- All errors are returned together. `validate_rig_spec` raises one `ValueError` whose message joins every error with newlines.

## Determinism and side effects

- The result depends only on the input. No random numbers, clocks, or file I/O are used. Importing has no side effects.
- Specs are immutable (frozen dataclasses). Validation does not modify its input.

## Paths

- This stage handles no file paths. If later stages handle files, use logical paths via `PurePosixPath`.

## Tests

- `tests/test_mmd_rig_spec.py`: properties of standard data, valid cases, each error kind for bones, morphs, IK, rigid bodies, and joints, error aggregation, and immutability.

## Later stages

1. An input path for bones and weights from model generation adapters (3D generation and autorig).
2. MMD bone mapper and skinning weight validation, using this spec as input.
3. Morph generation (あいうえお and expressions) and automatic physics setup.
4. PMX writing and PMX validation, preview, and GUI.
