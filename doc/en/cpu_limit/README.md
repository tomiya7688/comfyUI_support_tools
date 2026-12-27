# Shared CPU Limit for Subprocess Tabs (pure logic) — #33

[日本語](../../cpu_limit/README.md)

## Summary

This is the parent page for sharing the CPU limit of every subprocess-based tab, so that its settings format, validation, defaults, and apply plan do not drift apart. Stage 1 implements only the pure logic: the settings data type (`CpuLimitSettings`), validation of the core-count text (`parse_cpu_cores`), and conversion into an apply plan (`build_affinity_plan`). The UI, actual process launch, OS calls (such as `SetProcessAffinityMask`), and switching existing tabs remain for later stages.

- Related Issue: [#33](https://github.com/tomiya7688/comfyUI_support_tools/issues/33)

## Settings format (decided in stage 1)

- The only input is the number of logical CPUs (cores) to use. No existing tab uses a CPU usage percentage, so it is not adopted this time.
- The preset key is `cpu_cores`, the same key used by existing tabs (video re-encoder, FFmpeg repair, YouTube download, Touka enhancer, and others). Existing presets can be read as they are.
- An empty value means unlimited, as in the current behavior.
- Only ASCII digits are accepted. Zero or negative values, signs, decimals, full-width digits, and underscores are rejected as invalid. The existing `core_count` rounded 0 up to 1; this stage rejects it instead.
- A value above the logical CPU count is clamped to that count (as before). It is also clamped to 64, the width of one processor group.
- The apply plan returns one of four states: `none`, `apply`, `unsupported`, or `invalid`. Only `apply` requests an affinity change. Unsupported OS and invalid input are not silently ignored; they are returned with a state and message to the caller.

## Structure

| Part | Location | Role |
| --- | --- | --- |
| Settings contract | `shared/contracts/cpu_limit_settings.py` | Frozen dataclass `CpuLimitSettings` with `from_preset(values, current)` and `to_preset()` |
| Pure logic | `shared/cpu_limit/affinity_plan.py` | `parse_cpu_cores`, `AffinityPlan`, `build_affinity_plan`. The OS name and logical CPU count are passed in as arguments |

- The logical CPU count and OS name are not read inside the functions, so tests give the same result in any environment.
- The pure logic has no Tkinter, process launch, or OS calls.

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Settings data type, core-count validation, apply plan (affinity mask) as pure logic | This PR |
| 2 | Shared CPU-limit GUI widget (`cpu_cores` input); tabs use the settings contract | Later |
| 3 | Thin OS-dependent adapter that applies affinity from the plan (Windows `SetProcessAffinityMask`) | Later |
| 4 | Apply to each subprocess tab step by step; save to preset / last settings | Later |

## Out of scope for stage 1

- UI (widget, placement in tabs, display).
- Actual process launch and OS-dependent calls such as `SetProcessAffinityMask` after launch.
- Switching existing tabs (`scripts/tabs/*.py`, `scripts/backend/process_cpu_limiter.py`). The existing `ProcessCpuLimiter` is not changed.
- Connecting preset saving in existing tabs.
- Limiting by CPU usage percentage.

## Related

- Implementation: `src/comfyui_support_tools/shared/contracts/cpu_limit_settings.py`, `src/comfyui_support_tools/shared/cpu_limit/affinity_plan.py`
- Tests: `tests/test_cpu_limit_affinity_plan.py`
- Processing settings contract: [Processing Settings Contract](../settings_contract.md)
