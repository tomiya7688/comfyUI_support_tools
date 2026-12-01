# Automatic ComfyUI Environment Setup Design

[日本語](../../comfyui_support/environment_setup.md) | [ComfyUI support layer design](overview.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Select a preset and have the missing custom nodes, Python dependencies, and models detected, installed, and verified until it is ready to use.
- Status: Proposal (not approved, not implemented)
- Last reviewed: 2026-12-01
- Parent page: [ComfyUI support layer design](overview.md)
- Related: [Practical workflow presets](presets.md), Issue #428 (pip and certifi baseline), #74

## Background and scope

- Problem: Finding and installing the custom nodes and models a preset needs by hand is tedious and breaks easily when versions differ.
- In scope: detecting what is missing, building an install plan, approval, installation, verification, recording, and rollback.
- Out of scope: installing ComfyUI itself (an existing environment is pointed to by `paths.json`), installing GPU drivers or CUDA, and buying paid models.

## Basic policy

"Automatic" means minimizing the user's effort. It does not mean running external code without approval, because installing custom nodes and Python packages runs external code.

| Mode | Behavior | Default |
| --- | --- | --- |
| Manual approval | Show the install plan; one user approval runs everything at once | Default |
| Auto-run for approved sources | For sources the user pre-approved (with pinned versions), run after showing the plan | Enabled only by explicit user choice |

In both modes, showing the plan, verifying versions and hashes, and recording are never skipped.

## Install plan (Setup Plan)

The Preflight Doctor compares the preset's `requirements.lock.json` with the actual environment and turns the difference into an install plan.

```mermaid
flowchart LR
    LOCK["requirements.lock.json<br/>what is required"] --> DIFF["compute difference<br/>Preflight Doctor"]
    ENV["ComfyUI environment state"] --> DIFF
    DIFF --> PLAN["install plan"]
    PLAN --> OK{"user approval"}
    OK -->|approved| RUN["Provisioner installs"]
    OK -->|rejected| STOP["stop (nothing changed)"]
    RUN --> VERIFY["verify and record"]
```

### requirements.lock.json

| Kind | What is recorded |
| --- | --- |
| ComfyUI core | Minimum required version |
| Custom nodes | Repository URL, pinned commit, license |
| Python dependencies | Package name, pinned version, hash |
| Models | Source, SHA256, size, license, destination folder |

`latest` and version ranges are not used. Everything is pinned.

### What the plan shows

- What will be added or changed, the source, the size, and the disk space needed
- The license name and URL shown by the source (displayed only; terms of use are not judged)
- Conflicts with existing nodes or models (version differences). Conflicts are reported, never overwritten.
- Whether code will run (install scripts, dependency installation)

## Installation steps

1. Check free disk space. If it is insufficient, report and do not install.
2. Save the state before changes (installed node commits, `pip freeze`). This is the rollback baseline.
3. Download into a temporary folder and verify SHA256 and commits. Discard anything that fails verification.
4. Move only verified items into place (no half-finished state remains if a step fails).
5. Install Python dependencies into ComfyUI's own environment, not this project's `.venv`.
6. Restart ComfyUI and re-confirm node presence through `object_info`.
7. Run the acceptance test with representative inputs and record the result in the Run Manifest.

## Safety

- Sources are restricted by an allowlist (pinned GitHub repositories, Hugging Face, the Civitai API, and so on). The allowlist is managed in settings.
- Source authentication tokens live only in the existing secret storage. They never appear in the plan, logs, or Run Manifest.
- Before installing, confirm the target Python environment meets the baseline in [Issue #428](https://github.com/tomiya7688/comfyUI_support_tools/issues/428) (pip 26.2.2 or later, certifi 2026.10.19 or later). If it does not, report and do not install.
- Rollback is provided as an operation that returns to the saved pre-change state. Nodes and models the user installed themselves are not changed unless the plan lists them.

## Failure and operations

| Failure | Response |
| --- | --- |
| Hash mismatch | Discard, stop, and report the source and expected value |
| Interrupted download | Resume from the temporary folder (restart for sources that do not support it) |
| Verification fails after install | Let the user choose whether to roll back (default: roll back) |
| Not enough disk space | Do not install; report the space needed |

## Validation

- Normal cases: for both an empty environment and a partly prepared one, the plan is the correct difference and acceptance tests pass after installation.
- Error cases: on hash mismatch, network loss, insufficient disk, and rejected approval, the environment stays in its pre-change state.
- Security: sources outside the allowlist are rejected, and tokens never appear in logs.
- Unverified: installation and rollback on a real ComfyUI environment (#74). Using external tools (ComfyUI-Manager, `comfy-cli`) is proposed only as an option because their behavior and version stability are unverified; direct, commit-pinned fetching is the proposed default.

## Open questions

1. Whether to use ComfyUI-Manager or `comfy-cli` behind the scenes, or fetch directly.
2. The unit for sources allowed under "auto-run for approved sources" (per repository or per organization).
3. Whether background downloads of very large models should run on the shared job queue.
