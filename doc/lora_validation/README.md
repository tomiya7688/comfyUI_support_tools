# LoRA 損失曲線の判定（Validation / Result Evaluation 第1段階）

[English](../en/lora_validation/README.md)

## 要約

LoRA 学習ログの数値系列（学習損失・検証損失のステップ列）から、最良ステップと過学習・未学習の兆候を決定的に判定する純粋関数と不変データ型を提供します。Issue #282 の第1段階で、学習の実行、GUI、ファイル I/O、画像生成による検証は含みません。判定は同じ入力に対して常に同じ結果を返します。

## 対象と範囲

| 項目 | 本段階の扱い |
| --- | --- |
| 損失系列の検証（整数ステップ・有限値・ステップ昇順） | 実装済み（`validate_loss_series`） |
| 最良ステップの判定（検証損失の最小、同値は先のステップ） | 実装済み（`evaluate_loss_curve`） |
| 過学習の兆候（検証損失の末尾連続上昇と起点ステップ） | 実装済み |
| 未学習の疑い（学習損失の相対改善率が小さい） | 実装済み |
| 検証損失の単調減少判定 | 実装済み |
| validation 画像生成・strategy別プリセット・スコア集計 | 範囲外（後続） |
| 再学習候補の提示・profile/version 比較・結果の保存 | 範囲外（後続） |
| GUI・ファイル I/O・学習の実行 | 範囲外 |

## 入出力

- 入力: `train_losses` と `validation_losses`。それぞれ `(ステップ, 損失値)` の列。
- 出力: `CurveAssessment`（不変のデータ型）。

| フィールド | 意味 |
| --- | --- |
| `status` | `ok` または `insufficient_data` |
| `best_step` / `best_loss` | 最良の検証損失の点（判定不能なら `None`） |
| `overfit_detected` | 過学習の兆候があるか |
| `overfit_start_step` | 検証損失の上昇の起点ステップ（兆候が無ければ `None`） |
| `underfit_suspected` | 学習損失の改善が小さく、未学習の疑いがあるか |
| `validation_monotonic_decreasing` | 検証損失が厳密に単調減少しているか |
| `reasons` | 理由コードのtuple（`overfit_validation_rising`、`underfit_train_flat`、`insufficient_validation_points`） |

## 判定規則

1. 両系列を検証する。ステップは整数（bool不可）で0以上、かつ厳密に昇順。損失値は有限の数（bool不可）。
2. 検証損失の点数が `min_validation_points`（既定 3）未満なら `insufficient_data` とし、他の判定（過学習・未学習）は行わない。
3. 最良: 検証損失が最小の点。同値は先に出た点を採用する。
4. 過学習: 検証損失の末尾から続く連続上昇回数が `overfit_patience`（既定 3）以上なら過学習。起点は上昇の始まりの点。
5. 未学習: 学習損失の相対改善率 `(先頭 − 末尾) ÷ |先頭|` が `underfit_min_relative_improvement`（既定 0.05）未満なら未学習の疑い。先頭が0、または2点未満なら改善率は0とみなす。

閾値（3点、3回、5%）は初期値です。実データでの調整は後続の段階で行います。

## 設計上の位置づけ

判定は `src/comfyui_support_tools/shared/lora_validation_curve.py` の純粋関数です。I/O・学習・GUI に依存せず、後続の validation 実行や結果評価から入力を受けて使います。

## 検証

- `tests/test_lora_validation_curve.py` で、短い系列、単調減少、過学習の形、上昇が閾値未満の場合、未学習、同値のタイブレーク、不正入力、不変性と決定性を確認します。
