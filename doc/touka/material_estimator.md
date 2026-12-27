# Touka Material / Transmission Estimator（第1段階：純粋ロジック）

## 要約

本書は Issue #343 の第1段階として追加する、局所の透過率・散乱・表面色・不確かさを決定的に算出する純粋関数と不変データ型を定めます。入力は外部から与える領域ごとの輝度・色の統計量のグリッドで、画像の読み込み、モデル推論、GUIは含みません。既存のTouka処理コードは変更しません。

## 目的

同じ「白い布越し」でも薄い布・厚い布・光沢・しわで混合モデルが異なるため、画素ごとに一つの固定alphaを仮定せず、領域ごとの透過の差を表現できる推定結果を用意します。第1段階は後段（生成器の条件付け、#79 GT学習、#81比較）が使う共通の入出力契約を固めることに限定します。

## 入力

- `LocalStatsCell`: 1領域の統計量。
  - `mean_rgb`: 平均R,G,B（各0〜255）。
  - `luma_std`: 輝度の標準偏差（0〜255）。
  - `edge_strength`: 平均エッジ強度（0〜255）。
- `LocalStatsGrid`: 行優先の領域列。`width` と `height` は1以上の整数で、セル数は `width × height` と一致する必要があります。

範囲外、非有限値、型の不一致は `ValueError` で拒否します。

## 出力

`MaterialEstimate`（行優先、全て長さは `width × height`）:

| フィールド | 意味 | 算出 |
|---|---|---|
| `transmittance` | 局所透過率の指標（0〜1） | 輝度（BT.601重みの加重和）÷ 基準輝度を0〜1に丸めた値 |
| `scattering` | 散乱強度の指標（0〜1） | 1 − エッジ強度÷255。エッジが弱いほどぼけて散乱が強いとみなす代理値 |
| `surface_color` | 推定表面色（RGB、0〜255） | 入力の平均色をそのまま採用 |
| `uncertainty` | 不確かさ（0〜1） | 輝度標準偏差÷128を0〜1に丸めた値 |
| `conservative` | 保守的候補への退避を推奨するか | 平均不確かさが0.5以上なら真 |

`transmittance` と `scattering` は物理的に校正された値ではなく、後段の比較・条件付けに使う代理指標です。

## 関数

`estimate_material(grid, reference_luma=255.0)`:

- `reference_luma` は完全透過とみなす基準輝度で、0より大きく255以下を受け付けます。
- 乱数や外部状態を使わないため、同じ入力は常に同じ結果になります。

## 実装範囲と未実装

- 実装済み: 入力・出力の不変データ型、上記5指標の算出、保守的印、範囲検証。
- 未実装（後続段階）: intrinsic decomposition、シェーディング・スペキュラの推定、テクスチャ周波数、画像・動画からの統計量計算、生成器パラメータへの接続、#79 GT学習adapter、#81の複数estimator比較、real dataでのA/B評価。

## 関連

- 実装: `src/comfyui_support_tools/shared/touka_material_estimator.py`
- テスト: `tests/test_touka_material_estimator.py`
- 親Issue: #343（関連: #14, #65, #78, #79, #81）
- 英語版: [Touka Material / Transmission Estimator](../en/touka/material_estimator.md)
