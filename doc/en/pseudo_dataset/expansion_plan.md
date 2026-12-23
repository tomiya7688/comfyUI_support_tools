# Pseudo Expansion Plan (pure logic)

[日本語](../../pseudo_dataset/expansion_plan.md)

## Summary

Pure logic that, from 1 to 5 original images and a policy, decides the plan for pseudo samples and assembles originals and pseudo samples in an order with origin information. It performs no image generation or evaluation, and the same input always returns the same result. Implementation: `shared/pseudo_dataset/expansion_plan.py`.

## Policy: PseudoExpansionPolicy

| Field | Default | Range and meaning |
| --- | --- | --- |
| `enabled` | `False` | ON/OFF for expansion. When OFF, no pseudo samples are planned |
| `max_per_original` | 3 | 1 to 16. Upper limit of pseudo samples per original image |
| `max_total_synthetic` | 12 | 0 to 200. Upper limit of pseudo samples in total |
| `min_original_percent` | 25 | 1 to 100. Minimum share (%) of originals in the whole dataset |
| `variation_axes` | composition, pose, background | Ordered tuple of axes. Only known axes; duplicates and empty are not allowed |

Invalid types, out-of-range values, and unknown or duplicated axes raise `ValueError`.

## Planning: plan_pseudo_expansion

1. Original IDs must be 1 to 5 non-empty strings with no duplicates; otherwise `ValueError`.
2. When expansion is OFF, an empty plan is returned.
3. The total budget is `min(max_total_synthetic, n * (100 - p) // p)` (n is the number of originals, p is `min_original_percent`). This keeps the originals at or above p%.
4. Round numbers (0 to `max_per_original - 1`) form the outer loop and originals in input order form the inner loop; pseudo samples are added until the budget is reached. One input image follows the same rule.
5. The variation axis is chosen by the round number modulo the number of axes.
6. The seed is the first 4 bytes of SHA-256 over `source|axis|round`. Python's built-in `hash()` is not used.

## Assembly: assemble_pseudo_dataset

- Originals are listed in input order as `origin=original`, followed by pseudo samples in plan order as `origin=synthetic`.
- A pseudo sample whose source is not among the originals raises `ValueError`.
- `original_share_percent` returns the share of originals across all entries as an integer percent, rounded down.

## Not included in stage 1

Image generation, generation backends, quality evaluation and rejection, connection to one-shot / low-shot training, visualization, and persistence into a manifest are later stages (see the [parent page](README.md)).
