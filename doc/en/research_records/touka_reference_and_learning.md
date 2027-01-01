# Touka reference matching and learning results (handoff record)

[日本語](../../研究記録/touka_参照画像と学習の結果.md)

## Summary

This records the Touka experiments from the previous cloud container: reference matching, cover estimation, loss weights and training length. The code and intermediate files were lost when the container moved. This record is the primary source so the same experiments are not repeated. The acceptance bar (covered-pixel colour error ≤ 10) is not yet met.

## Acceptance bar and evaluation

- Metrics: covered-pixel colour error (pixel-weighted RGB MAE) and IoU against the full ground-truth mask.
- Evaluation: synthetic data, seeds 0–39, sheer, frames 4–20. Gentle clips 2 and 3 excluded.
- Training data: 489 clips, seeds 100–599. An audit fixed a crop offset that affected 81 clips.

## Results

| Method | Overall colour error | Full-GT IoU | Verdict |
|---|---|---|---|
| Baseline (cover input on, 18000 steps, weights 1.0 / 0.5, 4 threads) | 26.13 | 0.827 | baseline |
| Loss weight colour 2.0 / segmentation 0.5 | 31.82 | 0.652 | rejected |
| Loss weight colour 0.5 / segmentation 0.5 | 33.33 | 0.668 | rejected |
| 36000 steps (ungated windows) | 31.71 | 0.625 | rejected |
| Trained and evaluated on cover-gated windows | 27.16 | 0.861 | colour rejected; best IoU |
| True cover substituted (diagnostic) | 26.7 | — | no gain |

- Cover estimation accuracy is not the main cause of colour error.
- Round-trip window gating changed the error by at most 0.5.
- Torch thread count changes results (2 vs 4 threads: 32.58 vs 26.13). Compare only at equal thread counts.
- Longer training got worse. Under-training is not the bottleneck.

## Rejected methods (measured)

z-score calibration, patch-level matching, edge-based gating, colour conditioning, SAM masks, logistic gate, relief-shape estimation (opaque IoU 0.006). None beat the baseline.

## What to measure next

1. Train with the cover input removed (`--no-cover`) under the same conditions to measure the cover's contribution.
2. Measure an upper bound with oracle correspondence (true underlying motion) to decide whether correspondence is the main cause.

## Lost in the move

Uncommitted work in the previous worktree (experimental code under `nuno/_touka`, trained weights, evaluation tables, the dance design and model-acquisition design) was lost. GitHub Issues #510 and #511 remain.
