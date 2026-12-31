# キャラクターアニメーション（純粋ロジック）

[English](../en/character_animation/README.md)

## 要約

キャラクターの元画像（立ち絵・正面絵・一枚絵）から、元画像の同一性と固定領域を保ったアニメーションを作る機能の親ページです。txt2mov とは独立した Application として扱います。生成モデル・ComfyUI・GPU は呼ばず、開始要求の検証、backend の共通契約と登録簿、評価（固定領域の画素ずれ・部位別の同一性ずれ）、再生成の判定、能力による振り分けを純粋ロジックとして実装します。実装は `shared/character_animation/` です。

- 関連Issue: [#263](https://github.com/tomiya7688/comfyUI_support_tools/issues/263)
- フレーム列の計画: `shared/character_animation/frame_plan.py`（第1段階）

## 構成と実装

| モジュール | 責務 |
| --- | --- |
| `request.py` | 開始要求（参考画像1枚以上、prompt、モード、強度、長さ、fps）の検証 |
| `backend_contract.py` | backend の共通契約（describe / capabilities / health / animate / cancel）と名前による登録簿 |
| `evaluation.py` | 固定領域の平均画素ずれ、部位別のコサイン距離、hard reject の判定 |
| `review_loop.py` | 評価から次の手（accept / 同一性の強化 / 固定領域の強化 / 停止）の決定、Best-of-N の選択 |
| `routing.py` | モードに必要な能力から backend を選び、animate へ渡す振り分け |

## 要求の扱い

- 参考画像は1枚以上8枚以下。先頭を正準画像とみなし、1枚だけでも開始できます。
- モードは `precision_idle`、`expression`、`pose_full_body`、`prompt_view` のいずれかです。小さな動き（`precision_idle`）は精密な小動作の能力（`precision_small_motion`）、表情（`expression`）は表情の能力（`face_expression`）、全身の動き（`pose_full_body`）は全身モーションの能力（`full_body_motion`）、プロンプトによる視点（`prompt_view`）は `prompt_view` の能力を要求します。
- backend は名前で登録し、能力で選びます。呼び出し側は backend の種類を知らずに済みます。利用不可（health が unavailable）の backend へは振り分けません。

## 評価と再生成

- 固定領域の画素ずれは、マスク内の画素差の平均を 0〜1 で表します（既定の上限 0.02）。
- 同一性は部位（顔・髪・服・小物など）ごとの特徴ベクトルのコサイン距離で見ます（既定の上限 0.15）。特徴量の抽出モデルは別途用意します。
- どちらかが上限を超えると hard reject です。同一性のずれは同一性の強さを上げ、画素のずれは固定領域を強めて再生成します。試行上限（既定 3 回）に達したら停止します。
- Best-of-N では hard reject でない候補の中から、スコアが最小のものを選びます。

## 未実施の範囲（実環境・判断が必要なもの）

- Wan2.2 Animate の ComfyUI backend の実接続と公式 workflow の取り込み: [blocked:REAL_ENV]（ComfyUI 実環境と workflow ファイルが必要）
- 特徴量抽出（顔・髪などの埋め込み）と LivePortrait・TPS などの実生成: [blocked:GPU]
- 実際の生成品質と閾値の調整、ライセンス確認済みの backend の選定: [blocked:DECISION]

## 関連

- フレーム列の計画: [フレーム計画](../txt2gif_anime/frame_plan.md) とは別に、キャラクターアニメーション側で `frame_plan.py` を持ちます。
