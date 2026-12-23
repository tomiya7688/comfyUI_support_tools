# 東華候補評価契約（純粋ロジック・第1段階）

[English](../en/touka_evaluation/README.md)

## 要約

東華の候補評価を、固定係数の手作業式から「名前とversionを持つ評価器の契約」へ置き換えるための第1段階です。指標の定義、0〜1への正規化、重みの明示データ、校正記録の構造、同点を含む決定的なランキング規則を、数値だけを入力とする純粋関数として実装します。画像処理は行わず、既存の東華の呼び出し箇所も変更しません。実装は `shared/touka_evaluation/contract.py` です。関連Issueは #444 です。

## 第1段階の範囲

- 含む: 指標定義、正規化、重み、評価器の指紋、候補評価、食い違い幅、決定的ランキング、順位一致率・Top-K包含率、採用判定、校正記録。
- 含まない: 画像からの特徴抽出、合成GTの生成、各評価器（mask/shape、appearance、temporal、artifact）の実装、`touka_batch.py` からの移行、Repair/Retry・Export への接続、設定ファイル化、UI。これらは後続段階の残作業です（後述）。

## 指標と正規化

`MetricSpec` は1指標の名前・向き・正規化範囲を持ちます。

| フィールド | 意味 |
| --- | --- |
| `name` | 指標名（評価器内で一意） |
| `direction` | `higher`（大きいほど良い）または `lower`（小さいほど良い） |
| `scale_min` / `scale_max` | 正規化範囲。下限未満は0点、上限超は1点に切り詰める |

正規化は次のとおりです。`p = (値 - scale_min) / (scale_max - scale_min)` を求め、`higher` は `p`、`lower` は `1 - p` を使い、結果を 0 以上 1 以下に切り詰めます。1 が最良です。

## 重みと評価器

`EvaluatorSpec` は評価器の名前 `name`、version `version`、指標の列 `metrics`、指標名と重みの対の列 `weights` を持つ不変データです。

- 重みは指標と過不足なく対応しなければなりません。
- 重みは有限で 0 以上、合計は正でなければなりません。
- 総合点は `score = Σ(重み × 正規化点) / Σ重み` で、0 以上 1 以下です。
- 固定係数の式はこの重みデータとして外に出し、式や重みを変えたら `version` を変えます。

`evaluator_fingerprint` は評価器定義を並び順の決まったJSONにし、SHA-256 の16進文字列を返します。評価結果と校正記録は指紋を保存するため、同じ名前でも定義が変わった履歴を区別できます。

## 候補評価の結果

`evaluate_candidate` は候補IDと生の指標値（指標名から数値への対応）を受け取り、`CandidateEvaluation` を返します。

| フィールド | 意味 |
| --- | --- |
| `candidate_id` | 候補の識別子 |
| `evaluator_name` / `evaluator_version` / `spec_fingerprint` | 評価に使った評価器の由来 |
| `score` | 総合点（0 以上 1 以下） |
| `breakdown` | 指標名と正規化後の点数の対の列（定義順） |

指標が不足している場合、余分な指標がある場合、値が数値でない場合は `ValueError` にします。既定値で補うことはしません。

## 食い違いと不確かさ

- `score_disagreement` は、同一候補に対する複数評価器の点数の最大値と最小値の差を返します。
- `is_uncertain` は、食い違い幅が閾値以上なら不確かとみなします。

## 決定的ランキング

`rank_candidates` は同一評価器の結果だけを並べます。

1. 候補IDが重複していればエラーにします。
2. 評価器名・version・指紋が全て一致しなければエラーにします。
3. 点数を小数第9位で丸めた値の降順に並べます。
4. 丸めた点数が同じ候補は、候補IDの昇順に並べます。

入力の順序には依存しません。空の入力は空の列を返します。

## 評価指標（校正用）

- `pairwise_ranking_accuracy(predicted, reference)`: 参照点（GTや人手評価）の大小関係を予測が再現する割合です。参照点が同じペアは除外します。予測が同点のペアは 0.5 点、逆転したペアは 0 点とします。比較可能なペアが無い場合はエラーにします。
- `top_k_inclusion_rate(samples, k)`: 各サンプルの順位の先頭 K 件に正解候補が 1 件でも含まれる割合です。K=1 の場合は Top-1 正解率になります。

## 校正記録

`CalibrationRecord` は校正結果を保存するための不変データです。

| フィールド | 意味 |
| --- | --- |
| `evaluator_name` / `evaluator_version` / `spec_fingerprint` | 校正した評価器の由来 |
| `preset` | 対象の object / material preset 名 |
| `ground_truth_source` | 正解の出所（例: `synthetic_gt`、`curated_human`） |
| `sample_count` | 校正に使ったサンプル数（1 以上） |
| `pairwise_accuracy` / `top1_rate` / `top_k_inclusion_rate` | 0 以上 1 以下の率 |
| `top_k` | 包含率を見た上位件数 K（1 以上） |

`to_dict()` で保存用の辞書にできます。

## 採用規則

`is_ranker_adoptable(candidate_accuracy, baseline_accuracy)` は、新しい ranker の順位一致率が旧 heuristic の順位一致率を下回らない場合のみ真を返します。Issue #444 の「旧heuristicより悪化したrankerを採用しない」を判定する最小の規則です。

## 第2段階: 検証集計と採用判定

第2段階では、ランキングの品質を検証する純粋な集計と判定を `shared/touka_evaluation/validation.py` に追加します。第1段階の `contract.py` は変更しません。

- `failure_case_recall(samples)`: 実際に失敗しているケースのうち、ランカーが検出できた割合を返します。サンプルは (実際に失敗か, 検出したか) の組です。実際の失敗が1件も無い場合は計算できないためエラーにします。
- `false_improvement_rate(samples)`: 改善したと主張したケースのうち、実際には改善していなかった割合を返します。値は低いほど良く、主張が1件も無い場合は0を返します。
- `ValidationSummary`: 1つのrankerの順位一致率、Top-1正解率、失敗再現率、誤改善率を保持します。すべての率は0以上1以下で検証します。
- `adoption_violations(candidate, baseline)`: 新rankerが旧heuristicより悪化した指標名を定義順に返します。誤改善率だけは低いほど良いため、基準より高い場合を悪化とみなします。
- `is_adoptable_on_validation(candidate, baseline)`: 悪化した指標が1つも無い場合のみ採用可能と判定します。1指標でも悪化したrankerは採用しません。
- `summarize_calibration_by_preset(records)`: 校正記録を (preset, 評価器名, version, 指紋, K) ごとに分け、サンプル数で重み付けした順位一致率、Top-1正解率、Top-K包含率を集計します。version や指紋が異なる記録は混ぜません。

本段階でも画像処理、合成GTの生成、モデル呼出し、ファイル入出力は行いません。実装は純粋関数のみです。

## 残作業（後続段階）

- `scripts/backend/touka_batch.py` の候補スコア式を `EvaluatorSpec` の heuristic baseline へ移行し、既存の呼び出し箇所を差し替える。
- 合成GTの生成と、mask/shape・appearance・temporal・artifact 各評価器の実装（画像処理を伴うため別段階）。
- #20 の `EvaluationResult` への adapter、#81 orchestrator、#16 history optimizer への接続。
- 重みの config/learned/calibrated policy への移動と、object/material preset 別の校正の実施。
- 校正履歴の保存先と、候補スコア更新時の version 区別の運用。
- 実画像・GPU による検証は未確認です。本段階はこれを行いません。

## 関連

- 親Issue: #444（東華候補評価）、#20（共通Quality Evaluator）、#81（Best-of-N）、#16（探索予算最適化）、#247（Evaluation -> Repair/Retry）
- 実装: `src/comfyui_support_tools/shared/touka_evaluation/contract.py`（第1段階）、`src/comfyui_support_tools/shared/touka_evaluation/validation.py`（第2段階）
- テスト: `tests/test_touka_evaluation_contract.py`、`tests/test_touka_evaluation_validation.py`
