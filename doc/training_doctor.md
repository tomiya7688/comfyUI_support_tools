# Training Doctor（過学習・leakage監視とBest Checkpoint選択）

[日本語](training_doctor.md) | [English](en/training_doctor.md)

## 要約
LoRA学習を「最後のcheckpointを採用して終わる」のではなく、checkpointごとの検証値から過学習の開始、停止理由、best checkpoint、推奨LoRA強度・trigger方式を決定的に求めます。判定は `shared/training_doctor.py`（純粋関数）と `shared/contracts/training_doctor.py`（immutableな契約）に置き、学習の実行・画像生成・検証画像の評価は行いません。これらは後続の作業です。

## 契約（shared/contracts/training_doctor.py）
- `CheckpointMetrics`: 1つのcheckpointの評価値。checkpoint_id、step（0以上）、fidelity・controllability・quality・diversity・base_preservation（高いほど良い）、leakage・memorization（高いほど悪い）。すべて0〜1の有限な値で、欠損は許しません。
- `TrainingDoctorPolicy`: 各評価軸の重み（0以上）、patience（既定 3）、min_improvement（既定 0）、signal_drop_threshold（既定 0.05）、leakage_rise_threshold（既定 0.1）、min_overfit_signals（既定 2、1〜6）。
- `CheckpointScore`: checkpointの複合スコア、評価軸ごとの内訳（`ScoreTerm`）、検出された過学習signal。
- `StrengthSample` / `TriggerSample`: LoRA強度・trigger方式ごとの評価試行。
- `TrainingDoctorReport`: best_checkpoint_id、final_checkpoint_id、best_score、overfit_onset_step、leakage_score、base_preservation、recommended_strength、recommended_trigger、scores、stop_reason、stop_detail。

契約は trainer に依存しません。入力は学習step昇順の `CheckpointMetrics` の系列だけです。

## 複合スコア
checkpointごとに次の式で求めます（各項は重み付き）。

```text
composite = fidelity + controllability + quality + diversity + base_preservation
          - leakage - memorization
```

## 過学習signal
直前までの最良値（leakage・memorizationは最小値）と比べ、次のsignalを数えます。

| signal | 条件 |
| --- | --- |
| `composite_drop` | 最良の複合スコアから signal_drop_threshold 以上下がった |
| `controllability_drop` | 最良の controllability から signal_drop_threshold 以上下がった |
| `base_preservation_drop` | 最良の base_preservation から signal_drop_threshold 以上下がった |
| `diversity_drop` | 最良の diversity から signal_drop_threshold 以上下がった |
| `leakage_rise` | 最小の leakage から leakage_rise_threshold 以上上がった |
| `memorization_rise` | 最小の memorization から leakage_rise_threshold 以上上がった |

同時に検出された signal 数が min_overfit_signals 以上なら、そのcheckpointを過学習と判定します。最初に判定されたstepが `overfit_onset_step` です。単一の signal では過学習にしません（一時的な揺れを1回で止めないため）。

## best checkpoint と停止
- checkpointを step 順に評価し、改善（複合スコアが最良を min_improvement 超えて上回る）でも過学習でもないcheckpointを「悪化」とみなします。
- 悪化が patience 回連続したら、そこで停止します。停止理由は `early_stop_overfit`（過学習による）か `early_stop_no_improvement`（改善なし）で、`stop_detail` に日本語で説明を入れます。停止後のcheckpointは評価しません。
- 完走したら `completed` です。
- best checkpoint は、過学習と判定されていないcheckpointのうち複合スコアが最大のものです。同点は先のcheckpointを選びます。最後のcheckpointは、最良でなければ採用しません。過学習後も best へ戻せるように、報告は best と final を分けて持ちます。

## 推奨LoRA強度・trigger
- `select_recommended_strength`: best checkpointでの強度ごとの試行から、スコアが最大の強度を選びます。同点は弱い強度を選びます。
- `select_recommended_trigger`: trigger方式ごとの試行から、スコアが最大の方式を選びます。同点は方式名の昇順で選びます。
- `diagnose_training` に試行を渡した時だけ、報告へ推奨値を入れます。

## 検証
- `tests/test_training_doctor.py` で、中盤の checkpoint が best になること、過学習開始の記録、patience による停止理由、一時的な揺れで止まらないこと、同点の決定規則、推奨値の決定、不正入力の拒否、契約の不変性を確認します。
- 実学習・GPU・実際の画像生成による評価は未確認です（この作業の範囲外です）。

## 範囲外（後続の作業）
- 固定validation matrixでの画像生成と、Fidelity・Leakage・Memorization・Diversityの実測（#20 画質評価との連携）。
- 学習trainerから `CheckpointMetrics` へ変換するadapter。trainerごとの違いはここで吸収します。
- 損失・LR・gradient norm・VRAMなどの学習曲線の保存。損失単独では品質を判定しません。
- checkpointのrollback実行と、#240 recommended prompt metadataへの保存。
- 推論時LoRA強度の実測（推論結果から試行を作るのは呼び出し側の責務です）。

## 配置の理由
判定は学習の実行に依存せず、Application固有の値を知らないため `shared/` に置きます。契約は `shared/contracts/` に分け、他のApplication（学習、評価、GUI）から同じ報告形式を使えるようにします。
