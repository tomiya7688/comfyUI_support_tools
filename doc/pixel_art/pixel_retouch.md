# Pixel Retouch 純粋ロジック（1px編集・パレット縮減）

[English](../en/pixel_art/pixel_retouch.md)

## 要約

Issue #374「既存ドット絵をパレット・輪郭・1px単位で修正する」の第1段階として、既存ドット絵グリッドに対する純粋関数と不変データ型を提供します。対象は、1px単位の置換（`PixelEdit` と `apply_pixel_edits`）、不透明色の一覧（`list_palette`）、パレット縮減（`reduce_palette`）、指定パレットへの写像（`apply_palette`）です。画像の読み書き、GUI、モデル推論は含めません。土台は `shared/pixel_art_core.py`（`PixelGrid`、色数制限の `limit_palette`、サイズ検証）で、本モジュールはそれを再利用します。既存ファイルは変更しません。

## 対象と範囲

| 項目 | 本段階の扱い |
| --- | --- |
| `PixelEdit`（1画素の置換指示、不変） | 実装済み（`shared/pixel_retouch_core.py`） |
| 1px単位の置換（複数座標を一括適用） | 実装済み |
| 不透明色の一覧（出現数順） | 実装済み |
| パレット縮減（上限色数、`limit_palette` の再利用） | 実装済み |
| 指定パレットへの写像（最近色、alpha保持） | 実装済み |
| 輪郭（outline）の修正 | 範囲外（後続段階） |
| 画像の読込・書出し、GUI、モデル推論 | 範囲外 |

## PixelEdit

- 座標 `x`、`y` は 0 以上の整数です（bool は不可）。
- `color` は RGBA の4チャンネル（各 0〜255）です。list で渡されても tuple に正規化します。
- 生成後は変更できません。グリッド内に収まるかは `apply_pixel_edits` で検証します。

## 1px単位の置換（apply_pixel_edits）

- 指定画素だけを置き換え、新しい `PixelGrid` を返します。入力は変更しません。
- 空の編集列は、同じ内容のグリッドを返します。
- 次の場合は拒否します。
  - 座標がグリッド外。
  - 同一座標への重複指定（どちらが優先か曖昧になるため）。
  - `PixelEdit` 以外の要素（`TypeError`）。

## 不透明色の一覧（list_palette）

- alpha が 0 でない画素の RGB を出現数で数えます。
- 出現数の降順に並べ、同数は RGB の昇順にします。これにより結果は入力だけで決まります。
- 不透明画素が無い場合は空の tuple を返します。alpha が異なる同じ RGB は同一色として数えます。

## パレット縮減（reduce_palette / apply_palette）

- `reduce_palette(grid, max_colors)` は、`pixel_art_core.limit_palette` へそのまま委譲します。`None` は制限なし、1〜256 の整数で上限を指定します。
- `apply_palette(grid, palette)` は、指定したRGB色の一覧へ不透明画素を写像します。
  - 各画素を RGB の二乗距離で最も近いパレット色に置き換えます。同距離は指定順で先頭の色を選びます。
  - alpha は保持します。透明画素（alpha 0）はそのまま残します。
  - パレットが空、または色が 0〜255 の3チャンネルでない場合は `ValueError` にします。

## 決定性と副作用

- 同じ入力には常に同じ出力を返します。乱数・時刻に依存しません。
- すべての関数は入力の `PixelGrid` を変更しません（不変）。

## テスト

- `tests/test_pixel_retouch_core.py`: 置換の正当性と副作用なし、座標・重複・型の拒否、一覧の順序と透明の扱い、縮減の上限・alpha保持、写像の最近色・同距離・空パレットの拒否。

## 後続

- 輪郭（outline）の修正、Pixel Retouch の入口（GUI・Application 化）は後続段階で扱います。
- 親の共通コアは [Pixel Art Creator 共通コア](README.md) を参照してください。
