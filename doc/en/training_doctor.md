# Training Doctor (Overfitting and Leakage Monitoring, Best Checkpoint Selection)

[Japanese](../training_doctor.md) | [English](training_doctor.md)

## Summary
Instead of ending LoRA training by adopting the last checkpoint, Training Doctor deterministically derives, from per-checkpoint validation values, the onset of overfitting, the stop reason, the best checkpoint, and the recommended LoRA strength and trigger method. The decision logic lives in `shared/training_doctor.py` (pure functions), and the immutable contracts live in `shared/contracts/training_doctor.py`. It does not run training, generate images, or evaluate validation images; those are follow-up work.

## Contracts (shared/contracts/training_doctor.py)
- `CheckpointMetrics`: validation values for one checkpoint: checkpoint_id, step (0 or more), fidelity, controllability, quality, diversity, and base_preservation (higher is better), and leakage and memorization (higher is worse). All are finite values in 0 to 1; missing values are not allowed.
- `TrainingDoctorPolicy`: per-axis weights (0 or more), patience (default 3), min_improvement (default 0), signal_drop_threshold (default 0.05), leakage_rise_threshold (default 0.1), and min_overfit_signals (default 2, range 1 to 6).
- `CheckpointScore`: the composite score of a checkpoint, its per-axis breakdown (`ScoreTerm`), and the overfit signals detected.
- `StrengthSample` / `TriggerSample`: trial evaluations per LoRA strength or trigger method.
- `TrainingDoctorReport`: best_checkpoint_id, final_checkpoint_id, best_score, overfit_onset_step, leakage_score, base_preservation, recommended_strength, recommended_trigger, scores, stop_reason, and stop_detail.

The contracts do not depend on any trainer. The only input is a series of `CheckpointMetrics` in ascending step order.

## Composite score
Each checkpoint is scored with the following weighted formula.

```text
composite = fidelity + controllability + quality + diversity + base_preservation
          - leakage - memorization
```

## Overfit signals
Each checkpoint is compared with the best values so far (the minimum for leakage and memorization), and the following signals are counted.

| Signal | Condition |
| --- | --- |
| `composite_drop` | The composite score fell from its best by at least signal_drop_threshold |
| `controllability_drop` | Controllability fell from its best by at least signal_drop_threshold |
| `base_preservation_drop` | Base preservation fell from its best by at least signal_drop_threshold |
| `diversity_drop` | Diversity fell from its best by at least signal_drop_threshold |
| `leakage_rise` | Leakage rose from its minimum by at least leakage_rise_threshold |
| `memorization_rise` | Memorization rose from its minimum by at least leakage_rise_threshold |

A checkpoint is judged overfit when the number of signals detected at the same time is at least min_overfit_signals. The first step judged this way is `overfit_onset_step`. A single signal alone does not mark overfitting, so that a transient fluctuation does not stop training after one checkpoint.

## Best checkpoint and stopping
- Checkpoints are evaluated in step order. A checkpoint that is neither an improvement (its composite score exceeds the best by more than min_improvement) nor overfit counts as "worse".
- When worse checkpoints occur patience times in a row, training stops at that point. The stop reason is `early_stop_overfit` (caused by overfitting) or `early_stop_no_improvement` (no improvement), and `stop_detail` explains it in Japanese. Checkpoints after the stop are not evaluated.
- If the series completes without a stop, the reason is `completed`.
- The best checkpoint is the one with the highest composite score among checkpoints not judged overfit. On a tie, the earlier checkpoint is chosen. The last checkpoint is not adopted unless it is the best. The report keeps the best and the final checkpoint separately, so that a rollback to the best after overfitting is possible.

## Recommended LoRA strength and trigger
- `select_recommended_strength`: from the trials of each strength on the best checkpoint, chooses the strength with the highest score. On a tie, the weaker strength is chosen.
- `select_recommended_trigger`: from the trials of each trigger method, chooses the method with the highest score. On a tie, the method name in ascending order is chosen.
- The report contains recommended values only when trials are passed to `diagnose_training`.

## Verification
- `tests/test_training_doctor.py` checks that a middle checkpoint becomes the best, that the overfit onset is recorded, that the patience-based stop gives the correct reason, that a transient fluctuation does not stop training, that tie rules are deterministic, that recommended values are chosen correctly, that invalid input is rejected, and that the contracts are immutable.
- Actual training, GPU use, and evaluation by real image generation are not verified (out of scope for this work).

## Out of scope (follow-up work)
- Image generation on the fixed validation matrix and actual measurement of Fidelity, Leakage, Memorization, and Diversity (integration with #20 image quality evaluation).
- An adapter that converts each trainer's output into `CheckpointMetrics`. Differences between trainers are absorbed there.
- Saving training curves such as loss, LR, gradient norm, and VRAM. Loss alone is not used to judge quality.
- Executing rollback to a checkpoint, and saving results into #240 recommended prompt metadata.
- Measuring LoRA strength at inference time. Building trials from inference results is the caller's responsibility.

## Placement rationale
The decisions do not depend on running training and know no Application-specific values, so they live in `shared/`. The contracts live in `shared/contracts/`, so that other Applications (training, evaluation, GUI) can use the same report format.
