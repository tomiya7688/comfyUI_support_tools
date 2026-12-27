# Touka Capture Assistant 段階1（純粋ロジック）

[English](../en/capture_assistant/README.md)

## 要約

Touka Capture Assistant（Issue #345）の第1段階として、撮影条件の検証・品質評価・生成経路の選択を、カメラ・ファイルI/O・GUIに依らない純粋ロジックとして提供します。CaptureSet（フレーム群と露出・偏光・由来の記録）を入力に、枚数・ぶれ・白飛び/黒潰れの補完・視点差・偏光角度を判定し、使える入力に応じてバースト・偏光・単一画像の経路へ退避付きで振り分けます。実カメラ撮影、RAW/DNGの読込、GUI、Touka本体への接続は後続段階です。

## 対象と範囲

| 項目 | 段階1の扱い |
| --- | --- |
| CaptureSet schema（frames・露出・偏光・時刻・移動量・品質） | 実装済み（`shared/capture_assistant_core.py`） |
| burst import（時刻順への取り込み、最低枚数） | 実装済み（`import_capture_set`） |
| exposure metadata と白飛び・黒潰れの補完判定 | 実装済み（`summarize_exposure`） |
| RAW/DNG optional path | 由来の区分（`source_kind`）と別provenanceの保持まで。RAWの読込は後続 |
| quality scoring | 実装済み（フレーム単位の簡易スコア、判定コード） |
| polarization optional metadata/input | 角度の記録・検証・専用経路への入力組立まで。偏光カメラ・回転偏光子の制御は後続 |
| compatible generator routing | 実装済み（`choose_generator_route`、退避理由つき） |
| single-image fallback | 実装済み（`build_single_image_set`、退避経路） |
| privacy/local-only default | 実装済み（既定 `local_only=True`、`ensure_remote_transfer_allowed`） |
| 実カメラ撮影・GUI・Touka本体への接続 | 範囲外（後続）。未確認 |

## CaptureSet

- `CaptureSet` は `capture_id`、`mode`、撮影時刻順の `frames`、`local_only` を持つ不変の記録です。
- モードは `single` / `burst` / `exposure_bracket` / `polarization` / `lighting` です。RAWはモードではなく、フレームの由来 `source_kind`（`rgb` / `raw`）として区別します。
- フレームは `FrameObservation` で表し、画素データは持ちません。シャープネス・白飛び比率・黒潰れ比率・移動量・露出記録・偏光角度は外部の前処理が求めた値を受け取ります。
- フレーム数は 1〜64 です。単一画像モードは1枚だけです。

## 判定（assess_capture）

| 判定コード | 意味 |
| --- | --- |
| `blur` | シャープネスが 0.2 未満のフレームがある |
| `too_few_frames` | ぶれていないフレームが、モードの最低枚数に届かない（バースト3、ブラケット2、偏光3角度） |
| `exposure_clipping` | 白飛びフレームを、より暗い露出の観測で補えていない |
| `dark_region` | 黒潰れフレームを、より明るい露出の観測で補えていない |
| `viewpoint_difference_insufficient` | バーストで、移動量の最大の2点間距離が 2.0 画素未満 |
| `missing_exposure_metadata` | 露出ブラケットに露出記録の無いフレームがある |
| `polarization_angles_insufficient` | 偏光の角度の種類が 3 未満 |

- 白飛び（比率 > 0.05）・黒潰れ（比率 > 0.5）は、露出の違うフレームで補えるかを判定します。同露出のバーストでは補えません。
- 品質スコアは `sharpness × (1 − 白飛び比率) × (1 − 0.5 × 黒潰れ比率)` を 0〜1 に収めた簡易指標です。画質の絶対評価ではありません。

## 生成経路の退避

1. 偏光入力（角度の種類が3以上）があれば `polarization`、無ければ `burst` へ退避（`polarization_unavailable`）。
2. バースト（3枚以上）も無ければ `single_image` へ退避（`burst_unavailable`）。
3. RAWが無ければ RGB へ退避（`raw_unavailable`）。

`build_generator_inputs` は選んだ由来のフレームだけを生成側へ渡します。RGBとRAWは混ぜず、別の入力として扱います。偏光経路は角度順、それ以外は撮影時刻順です。`single_image` は先頭の1枚だけを使います。

## 既存機能への影響

- 新規モジュールの追加のみで、既存の Touka 入力・生成経路・設定には触れません。Capture Assistant を使わなければ従来どおり動きます。

## 外部送信

- 既定の `local_only=True` のCaptureSetは、外部送信が要求されると `PermissionError` で拒否します。外部送信は明示的に `local_only=False` にした時だけ許可されます。

## テスト

- `tests/test_capture_assistant_core.py`: 露出値の計算、フレームと CaptureSet の検証、補完判定、判定コード、経路の退避順、由来ごとの入力の分離、local_only の拒否。

## 後続（段階2以降）

- 実カメラ・バースト撮影の取込み、RAW/DNG の読込アダプタ、偏光入力の撮影制御、ライティング変化の取込み。
- Touka 本体への接続（生成器の呼出し）と GUI の撮影ガイダンス表示。
- 実機での撮影・動作確認は未確認です。
