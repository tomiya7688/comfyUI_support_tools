# Dataset-aware Strategy Resolver (LoRA training strategy selection)

> Summary: Stage 1 design of a deterministic pure function that selects a LoRA training strategy from aggregated dataset values (image count, duplicate ratio, diversity), and a result type that records the reasons. Training execution, GUI, and file I/O are out of scope.

Related Issue: #277 "Dataset-aware Strategy Resolver"

[日本語](../../dataset_strategy/README.md)

## Purpose

Separate the decision of LoRA training strategy (per-count-band policy, duplicate-removal recommendation, low-diversity warning) into a side-effect-free function. The same input always yields the same result, and the reasons are recorded.

## Scope (stage 1)

| Included | Not included |
| --- | --- |
| Input type `DatasetProfile` (count, duplicate ratio, diversity) with validation | Running training or applying training parameters |
| Decision function `resolve_lora_strategy` | GUI display and user operations |
| Result type `LoraStrategy` (strategy ID, flags, reason list) | Loading images or computing duplicate ratio and diversity |
| Unit tests | Sharing types with existing LoRA-related code |

Types are not shared with existing LoRA-related pure logic; the only dependency is the standard library.

## Input

| Field | Type | Allowed range |
| --- | --- | --- |
| `image_count` | int | 1 or more (bool is rejected) |
| `duplicate_ratio` | float | 0.0 to 1.0 |
| `diversity` | float | 0.0 to 1.0 (larger means more diverse) |

Out-of-range values and wrong types raise `ValueError`.

## Decision rules

1. Choose the strategy ID by count band (upper bound inclusive).

| Count | Strategy ID |
| --- | --- |
| 1 to 10 | `tiny` |
| 11 to 30 | `small` |
| 31 to 200 | `standard` |
| 201 or more | `large` |

2. If `duplicate_ratio` is at least `DUPLICATE_RATIO_THRESHOLD` (0.3), set `needs_dedup` to true and add a reason.
3. If `diversity` is below `LOW_DIVERSITY_THRESHOLD` (0.4), set `low_diversity` to true and add a reason.
4. Reasons are recorded in `reasons` in decision order (count, duplicates, diversity).

## Output

`LoraStrategy` (immutable): `strategy`, `needs_dedup`, `low_diversity`, `reasons` (tuple).

## Implementation

- Module: `src/comfyui_support_tools/shared/lora_strategy_resolver.py`
- Tests: `tests/test_lora_strategy_resolver.py` (count boundaries, thresholds, same input gives same result, input validation)

## Future stages (outside this PR)

- Converting a strategy ID into training parameters (epochs, repeats, and so on)
- Computing the aggregated values (duplicate ratio via image hashes, diversity via tag distribution)
- Connecting to training execution or the GUI. GPU training was not run; real-device verification is not confirmed.
