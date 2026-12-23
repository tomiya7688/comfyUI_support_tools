# Pseudo Dataset Expansion for Few Images (parent page)

[日本語](../../pseudo_dataset/README.md)

## Summary

This is the parent page for building a pseudo dataset with auxiliary generation when only about 1 to 5 images are available, and connecting it to LoRA training. Generated pseudo images are not adopted unconditionally; only samples that pass evaluation and filtering are meant for training. Stage 1, implemented so far, is pure logic only: planning pseudo samples (ON/OFF, count limits, ratio control, deterministic order and seed) and assembling original and pseudo samples with their origin. Image generation, quality evaluation, rejection, visualization, and training connection remain for later stages.

- Related Issue: [#279](https://github.com/tomiya7688/comfyUI_support_tools/issues/279) (parent: #274)
- Details of planning and assembly: [Pseudo expansion plan (pure logic)](expansion_plan.md)

## Target pipeline

```text
reference images
 -> segmentation / caption / target analysis
 -> controlled variation generation
 -> identity/style evaluation
 -> bad sample rejection
 -> pseudo dataset
 -> LoRA training
```

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Pseudo sample planning (ON/OFF, limits, ratio), deterministic assembly, origin recording | This PR |
| 2 | Generation backend abstraction and image generation calls | Later |
| 3 | Evaluation (identity / target attribute / artifact / diversity / style) and rejection | Later |
| 4 | Connection to one-shot / low-shot training, applying the original/synthetic ratio on the training side | Later |
| 5 | Visualization of expansion results, persisting synthetic provenance (into a manifest) | Later |

## Design commitments

- Stage 1 performs no image generation, training, GPU use, or network access.
- The same input always yields the same plan and seeds.
- Pseudo samples always carry an origin (`original` / `synthetic`) and their source, so they can be told apart from originals.
- Expansion is OFF by default.
