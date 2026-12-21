# LoRA Composition Lab: Interference Analysis for Multiple LoRAs (Stage 1)

[日本語](../lora_composition.md)

## Summary

Adds pure logic that deterministically computes, from the applied strengths of several LoRAs and externally supplied influence magnitudes, whether the total weight limit is exceeded, whether the total influence limit is exceeded, and whether pairs interfere. It does not include LoRA file loading, merge execution, inference, or GUI.

- Target: `src/comfyui_support_tools/shared/lora_composition.py`
- Related Issue: #359 (LoRA Composition Lab: interference analysis and automatic composition for multiple LoRAs)

## Background and Scope

Issue #359 asks for analyzing interference when several LoRAs are applied together, leading to automatic composition. Stage 1 builds only the judgment part, which can be verified independently of later loading and composition steps.

In scope:

- Validation of per-LoRA input (name, applied strength, influence magnitude) and immutable data types
- Pure function computing total weight, total influence, and pairwise interference
- Immutable warning type and a deterministic warning order

Out of scope:

- LoRA file loading and safetensors metadata parsing
- LoRA merge execution, submission to ComfyUI, inference
- GUI and settings persistence
- Automatic estimation of influence magnitude (supplied externally)

## Inputs and Ranges

| Field | Range | Note |
| --- | --- | --- |
| name | non-empty string, unique within one composition | duplicates raise an error |
| weight (applied strength) | finite number, absolute value at most 2.0 | bool is rejected |
| influence (influence magnitude) | finite number, from 0 to 1 inclusive | supplied externally |

## Judgment Rules

`assess_lora_composition(entries, *, total_weight_limit, total_load_limit, interference_threshold)` performs the following.

1. Validates that each threshold is finite and greater than 0.
2. Validates that every input is a `LoraEntry` and that names are unique.
3. Computes, in input order:
   - `total_abs_weight` = Σ |weight|
   - `total_load` = Σ |weight| × influence
4. If `total_abs_weight > total_weight_limit`, emits `total_weight_exceeded` (default 2.0).
5. If `total_load > total_load_limit`, emits `total_load_exceeded` (default 1.5).
6. For each pair whose weights are both non-zero, computes `overlap = min(load_i, load_j)`; if `overlap >= interference_threshold`, emits `pair_interference` (default 0.5).

The warning order is fixed: total weight, total influence, then pairs in input order (i < j). The same input always gives the same result.

Empty input returns a total of 0 and no warnings.

## Meaning of Warnings

- `total_weight_exceeded`: the sum of absolute applied strengths exceeded the limit.
- `total_load_exceeded`: the sum of influences exceeded the limit.
- `pair_interference`: the overlap of influences of two LoRAs reached the threshold.

No warnings does not guarantee the quality of the composed result. It only shows that no problem is evident under these criteria.

## Rationale for Defaults

The default thresholds are initial values, not values confirmed by measurement. They will be tuned on measured data in a later stage.

## Open Items

- Validity of the default thresholds (needs verification with real multi-LoRA composition).
- Which metric supplies the influence magnitude externally (to be decided in a follow-up Issue).
- Handling of negative applied strengths (currently summed by absolute value).

## Tests

`tests/test_lora_composition.py` verifies the following.

- Empty input produces no warnings
- Total weight limit exceeded (not at exactly the limit)
- Total influence limit exceeded
- Pairwise interference, and exclusion of zero-weight entries
- The same input gives the same result
- Out-of-range, non-finite, bool, empty name, duplicate names, invalid thresholds, and non-LoraEntry inputs are rejected
