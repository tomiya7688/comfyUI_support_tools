# 第1段階: 純粋ロジック

[English](../en/expression_retouch/pure_logic.md)

## 要約

表情プリセットから目標パラメータを作り、強度を適用し、編集すべき領域だけを残す計画を決める純粋ロジックです。自然文の表情指示を英語キーワードで変換し、backend の能力条件で選択し、候補の評価値から足切りと Top-N 選択を行います。画像・マスク・モデルを扱わず、同じ入力から必ず同じ結果を返します。実装は `shared/expression_retouch/` です。

## モジュール

| ファイル | 責務 |
| --- | --- |
| `expression_presets.py` | 表情パラメータ（`ExpressionParameters`）、プリセット表、強度の補間、自然文の変換（`parse_expression_prompt`）、`ExpressionTarget` |
| `edit_request.py` | 編集領域、選択グループ、パラメータと領域の対応、`ExpressionEditRequest`、`build_edit_plan` |
| `backend_routing.py` | `ExpressionRetouchBackend` の能力宣言、`requirements_for`、`select_backend` |
| `candidate_ranking.py` | 候補の強さ計画（`plan_candidates`）、`CandidateScores` と最終スコア、`rank_candidates` |

## 表情パラメータ

| パラメータ | 範囲 | 中立値 | 領域 |
| --- | --- | --- | --- |
| `smile_strength` | -1 から 1（負は口角を下げる） | 0 | 口 |
| `mouth_open` | 0 から 1 | 0 | 口 |
| `mouth_asymmetry` | -1 から 1 | 0 | 口 |
| `eye_openness_left` / `_right` | 0 から 1（0 は閉じ） | 1 | 左目 / 右目 |
| `eyebrow_raise_left` / `_right` | -1 から 1 | 0 | 眉 |
| `eyebrow_inward` | 0 から 1 | 0 | 眉 |
| `blush_strength` | 0 から 1 | 0 | 頬 |
| `tear_strength` | 0 から 1 | 0 | 涙 |
| `gaze_x` / `gaze_y` | -1 から 1 | 0 | 両目 |

「左」「右」は画像上の向きで、被写体の左右とは限りません。

## プリセット

`neutral`、`slight_smile`、`smile`、`laugh`、`angry`、`sad`、`crying`、`surprised`、`embarrassed`、`worried`、`sleepy`、`wink_left`、`wink_right`、`smirk`、`shout` の 15 種です。各プリセットは中立からの差分だけを持ちます。

## 強度

表情強度 `intensity`（0 から 1）は、中立値を起点にした線形補間です。

`値 = 中立値 + (プリセット値 − 中立値) × 強度`

強度 0 は中立、強度 1 はプリセットそのものになります。

## 自然文の変換

`parse_expression_prompt` は英語の自然文を `ExpressionTarget` に変換します。

1. 表情キーワード（例: smile、angry、sad、cry、wink left）を、小文字化した文から探す。
2. 最も早く現れた句を選ぶ。同じ位置なら長い句を選ぶ（`slight smile` は `smile` より優先）。
3. 側の指定がない `wink` は `wink_right` にする（既定値）。
4. `slight` の修飾があり、プリセットが `slight_smile` でなければ強度を 0.5 にする。

例: `slight smile` は `slight_smile`、`angry but cute` は `angry`、`sad expression with teary eyes` は `sad`、`wink with an open-mouth smile` は `wink_right`。

上限は 200 文字です。表情を判定できない場合は `ValueError` にします。日本語の表現、「口を開けて」などの複合指示、パラメータ単位の自由指定は後続段階で扱います。

## 編集領域

- 領域名: `full_face`、`left_eye`、`right_eye`、`eyebrows`、`mouth`、`cheeks`、`tear_region`。
- 選択グループ: `face_all`（顔全体、制限なし）、`eyes`（両目）、`eyebrows`、`mouth`、`left_eye`、`right_eye`。
- 選択が空なら制限しません。選択があれば、その領域に属さないパラメータを中立へ戻し、戻した名前を `dropped_parameters` に残します。
- 必要領域は、中立から変化したパラメータが属する領域の和です。変化が無い計画は `is_noop` になります。

## 編集計画

`build_edit_plan` は `ExpressionEditRequest` から `ExpressionEditPlan` を作ります。

- `style_mode`（`anime` または `photo`）
- `parameters`（領域制限後の表情パラメータ）
- `edit_regions`（必要領域、ソート済み）
- `dropped_parameters`（選択外として中立へ戻した名前）

## backend の能力選択

`ExpressionRetouchBackend` は `name`、`supports_anime`、`supports_photo`、`local_mask`、`identity_reference`、`instruction_edit`、`max_resolution`、`recommended_vram_gb` を宣言します。

- 条件は `requirements_for(style_mode, identity_strength, image_max_side)` で作る。局所編集は常にマスクを必要とし、同一性保持の強さが 0.5 以上なら参照画像を必要とする。
- `select_backend` は登録順（優先順）に、条件を満たす最初の backend を返す。名前の重複は `ValueError`。条件を満たす backend が無ければ `ValueError`。

VRAM は宣言値であり、計測や実行可否の判断は行いません。

## 候補の強さ計画

候補数は 1 から 3 です。段は次のとおりです。

| 候補数 | 使う段 |
| --- | --- |
| 1 | standard |
| 2 | conservative、standard |
| 3 | conservative、standard、stronger |

| 段 | 強度係数 | denoise | マスク拡張（px） | 同一性の重み |
| --- | --- | --- | --- | --- |
| conservative | 0.6 | 0.30 | 0 | 1.0 |
| standard | 0.8 | 0.45 | 4 | 1.0 |
| stronger | 1.0 | 0.60 | 8 | 0.8 |

強度は `min(1, 表情強度 × 強度係数)` で求めます。denoise、マスク拡張の値は backend 実行の段（後続）で使う宣言値です。

## 採点と Top-N

最終スコアは次の式です（後続の評価器が各値を与える）。

`最終スコア = 表情一致 + 同一性保持 + 局所性 + 画質 − 非対象変化 − 破綻`

- 各値は 0 から 1 の範囲です。非対象変化と破綻は低いほど良い値です。
- 足切り（hard reject）は次の 2 つです。
  - `identity_drift`: 同一性保持が 0.5 未満。
  - `non_target_change`: 非対象変化が 0.3 を超える。
- `rank_candidates` は足切りされていない候補を最終スコアの高い順に並べ、同点はラベル順にします。上位 `top_n`（1 から 3）件に順位 1 から付けます。足切りされた候補は `rejected` にラベル順で分けます。

## 段階ごとの未実装

第1段階に含めないもの（Issue #353 の完了条件のうち残るもの）です。

- 顔検出、landmark、顔部位の segmentation、マスク生成、手動マスクの微調整。
- backend の実行（masked inpaint、low-denoise img2img、指示編集）と composite。
- 表情分類、眼の開き・眉・口の形状の計測、同一性と非対象変化の数値化、画質評価。これらは評価値（`CandidateScores`）を外から受け取るだけです。
- `ExpressionEditResult`、metadata/history の保存、preview UI と candidate grid。
- Workflow Preset 連携、batch expression sheet、パラメータの直接指定（自由な数値入力）。
- 実画像・実モデルによる確認。本段階では未確認です。

## 関連

- 親ページ: [Expression Retouch](README.md)
- テスト: `tests/test_expression_retouch.py`
