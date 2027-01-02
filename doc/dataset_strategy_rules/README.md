# 学習データ枚数帯の戦略の設計（Dataset-aware Training Mode）

[日本語](#日本語) | [English](../en/dataset_strategy_rules/README.md)

## 要約

学習に使う画像の枚数から、LoRA 学習の戦略（`one_shot` から `very_large`）を決めます。基準は枚数だけです。そのうえで、重複と構図の多様性が低い場合に限り、戦略を1段だけ軽い側へ補正します。補正は下方向のみです。利用者は Auto・Manual・Advanced の3方式から選べます。戦略ごとに学習プロファイルを組み立て、モデル系統（sd15・sdxl・flux・qwen_image）ごとに解像度やキャプション形式を切り替えます。学習前にリスクを表示し、擬似データ拡張は少数枚の戦略だけで、利用者が選んだ場合に限り使えます。

この文書は設計の正本です。数値の初期値の調整、実データでの実行、ComfyUI と A1111 での生成確認は、まだ済んでいません（後述の「未達項目」）。

## 日本語

### 1. 目的と範囲

- 目的: 画像枚数と質の事実情報から、学習戦略と学習プロファイルを純粋関数で決める。学習開始前に、過学習・不足などのリスクを利用者へ見せる。
- 範囲: 解析（`dataset_analysis`）、戦略決定（`training_strategy_resolver`）、枚数帯（`dataset_strategy`）、プロファイル（`training_profiles`）、リスク（`training_risk`）、擬似拡張の利用可否（`pseudo_expansion`）、それらを束ねる入口（`dataset_training_plan`）。
- 範囲外（この文書では扱わない）: 実際の学習処理、画像生成、GUI の表示範囲（#280 との分担は判断待ち）。

### 2. 枚数帯

枚数は `resolve_strategy_name` で戦略名へ変換します。区間は両端を含む閉区間で、重なりも隙間もありません。境界値（20・100・1000）は、下側の区間に含めます。

| 戦略名 | 画像枚数 |
|---|---|
| `one_shot` | 1 |
| `low_shot` | 2〜5 |
| `few_shot` | 6〜20 |
| `standard` | 21〜100 |
| `large` | 101〜1000 |
| `very_large` | 1001 以上 |

- 0 以下は `ValueError`、`bool` を含む int 以外は `TypeError` にします。
- 同じ入力には常に同じ結果を返します。
- 第1段階では枚数だけを使い、画質などの品質情報は使いません。

### 3. 重複・多様性による下方向1段補正

基準戦略は枚数だけで決めます。次の情報量比が `LOW_INFORMATION_RATIO`（0.5）未満のときだけ、基準より1段軽い戦略へ補正します。

- 情報量比 = 構図の多様性（`composition_factor`） × （1 − 重複率（`duplicate_ratio`））
- 補正は下方向だけです。少数枚を重くすることはありません。
- 基準が `one_shot`（最も軽い）のときは補正しません。
- 補正の理由は `reasons` に文として残し、利用者へ表示します。

### 4. 選択方式（Auto / Manual / Advanced）

| 方式 | 戦略の決め方 | 個別設定 | 引数の制約 |
|---|---|---|---|
| Auto | 枚数の基準と補正から自動で決める | なし | `manual_strategy` を指定できない |
| Manual | 利用者が戦略名を指定する。自動推奨は `reasons` に残す | なし | `manual_strategy` が必須。値は6段階のいずれか |
| Advanced | Auto と同じ戦略を使い、個別設定を重ねる | あり（`advanced_overrides`） | `manual_strategy` を指定できない。個別設定は advanced の時だけ |

- 対象の種類（`target_type`）は `character`・`person`・`outfit`・`object`・`style`・`concept` のいずれかです。
- 不正な方式・対象・戦略名は `ValueError` にします。

### 5. モデル系統別プロファイル

プロファイルは `resolve_training_profile(戦略, 対象, モデル系統, 個別設定)` で組み立てます。値の合成順は、戦略の基本値、対象の上書き、モデル系統の上書き、Advanced の個別設定です。

- モデル系統（`MODEL_FAMILIES`）: `sd15`・`sdxl`・`flux`・`qwen_image`
- モデル系統の上書きの例: 解像度（sd15 は 512、それ以外は 1024）、テキストエンコーダ学習の有無、キャプション形式（sd15・sdxl は `tags`、flux・qwen_image は `natural_language`）
- 戦略の基本値の例: 学習率、エポック数、rank、オプティマイザ（AdamW8bit）、擬似拡張の既定（one_shot・low_shot は有効）
- プロファイルは JSON に保存・復元できます（`profile_to_json`・`profile_from_json`）。
- 数値は初期値です。実学習での調整は GPU 検証が必要です（未達項目を参照）。

### 6. リスク表示

`estimate_risks` は次の8項目の段階（低・中・高）と理由を返します。`format_recommendation` は、それを推奨理由と合わせて表示文にします。

- `overfitting`（効果的サンプル数が少ないほど高い）
- `underfitting`（大きい戦略でキャプション被覆が低いと中）
- `background_leakage`
- `insufficient_diversity`
- `duplicate_dominance`
- `caption_quality`（キャプション被覆が低いと高、質が低いと中）
- `insufficient_resolution`（中央値の短辺で判定）
- `class_imbalance`

### 7. 擬似データ拡張の採用ゲート

擬似データ拡張は、少数枚の戦略（`one_shot`・`low_shot`）だけで有効にできます。判定は次の2段です。

1. 利用可否: `is_expansion_enabled(戦略, 利用者の選択)`。戦略が少数枚で、かつ利用者が選んだ時だけ真になります。既定では選ばれていません。
2. 生成候補の採用: `judge_synthetic_candidates`。候補ごとに次の閾値をすべて満たすものだけを採用します。
   - 本人・キャラクターの一貫性（identity）が 0.8 以上
   - 属性の保持（attribute）が 0.7 以上
   - 破綻の少なさ（artifact）が 0.8 以上
   - 構図の新しさ（composition_novelty）が 0.2 以上
   - 閾値は 0 から 1 の範囲で指定します。範囲外は `ValueError` です。

採用候補の評価スコアそのものは、ComfyUI などの生成環境から得る値です。その値の算出は、この設計の範囲外です。

### 8. 入口と返り値

`plan_dataset_training` が、解析・戦略・プロファイル・リスク・擬似拡張の可否・表示文を一度に組み立てて `TrainingPlan` を返します。同じ入力には常に同じ結果を返し、副作用はありません。

### 9. 検証項目と合否

| 項目 | 合格の条件 | 状態 |
|---|---|---|
| 枚数帯の境界 | 全境界値（1・2・5・6・20・21・100・101・1000・1001）で想定の戦略名を返す。区間は連続している | 単体テストで確認済み（`test_dataset_strategy.py`） |
| 不正入力 | 0 以下・bool・非 int を拒否する | 単体テストで確認済み |
| 冗長データの下方向補正 | 重複・多様性が低い大量データは、基準より1段軽い戦略になる。少数枚は重くならない | 単体テストで確認済み（`test_training_strategy_plan.py`） |
| Manual / Advanced の引数制約 | 不正な組み合わせを拒否する | 単体テストで確認済み |
| プロファイルの網羅 | 全戦略・全モデル系統で組み立てられる。個別設定の未知キーを拒否する。JSON の往復で同じ値に戻る | 単体テストで確認済み |
| 計画の入口 | 方式ごとの戦略・擬似拡張の可否・表示文が想定どおり | 単体テストで確認済み |
| 解析の入力検証 | 解析の入力を検証し、同じ入力で同じ結果を返す | 単体テストで確認済み（`test_dataset_analysis.py`） |
| 閾値の数値 | 0.8・0.7・0.8・0.2 と情報量比 0.5 が実データで妥当である | 未確認。実データでの検証が必要 |
| 学習プロファイルの数値 | 学習率などの初期値が実学習で収束する | 未確認。GPU 待ち |

単体テストは純粋関数の仕様を確認します。実データや実学習の良し悪しは確認していません。

### 10. 未達項目（未確認のまま残すもの）

- 実学習による数値調整: 学習率・エポック数・閾値などの調整には GPU での実学習が必要です。GPU 環境が使えるまで未確認です。実学習はローカルの予約キューで行います。
- 閾値の実データ検証: 採用閾値（0.8・0.7・0.8・0.2）と情報量比 0.5 が実データで妥当かは未確認です。実データでの検証が必要です。
- 実データでの実行: 実際の画像一覧での解析と戦略決定は、実環境で確認するまで未確認です。
- ComfyUI と A1111 での生成確認: 擬似拡張の候補評価と学習結果の確認は、実環境（ComfyUI・A1111）での確認が必要です。
- GUI の表示範囲: どの項目を GUI に出すかは、#280 との分担が未決です。判断待ちです。

### 11. 関連

- 実装: `src/comfyui_support_tools/shared/dataset_strategy.py`、`dataset_analysis.py`、`training_strategy_resolver.py`、`training_profiles.py`、`training_risk.py`、`pseudo_expansion.py`、`dataset_training_plan.py`
- テスト: `tests/test_dataset_strategy.py`、`tests/test_dataset_analysis.py`、`tests/test_training_strategy_plan.py`
- Issue: #274（Dataset-aware Training Mode）、#280（GUI 表示との分担）
