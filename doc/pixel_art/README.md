# Pixel Art Creator 共通コア（純粋ロジック）

[English](../en/pixel_art/README.md)

## 要約

Pixel Art Creator（Issue #377）の共通基盤のうち、決定的に動く純粋ロジックだけを提供します。対象は、グリッド決定（目標サイズへの区間割当と代表色への縮約）、色数制限の量子化、サイズ検証です。生成モデルの呼び出し、UI、Application化、プレビュー・書き出しは後続の Issue で扱います。Pillow の読込・変換は薄いアダプタに分け、中核は画素配列だけを入力とします。

## 対象と範囲

| 項目 | 本PRの扱い |
| --- | --- |
| `PixelGrid`（RGBA画素の不変グリッド） | 実装済み（`shared/pixel_art_core.py`） |
| サイズ検証（8〜256、任意のWxHを許容） | 実装済み |
| グリッド決定と縮約（セル代表色） | 実装済み |
| 色数制限の量子化（メディアンカット） | 実装済み |
| Pillow の読込・変換アダプタ | 実装済み（`shared/pixel_art_image_io.py`） |
| 生成モデル呼び出し（#372/#373） | 範囲外 |
| UI・Application 化・プレビュー・書き出し | 範囲外 |
| monochrome・custom palette・palette import/export | 範囲外（後続） |
| 評価器（silhouette、cluster など） | 範囲外（後続） |

## サイズ

- 標準プリセット: 256, 192, 128, 96, 64, 32, 16, 8（`SIZE_PRESETS`）。
- 1辺は 8〜256 の整数で、標準以外のWxHも許容範囲内なら受け付けます。
- 入力画像は任意の大きさを持てます。目標サイズの範囲検証は縮約の目標にだけ適用します。

## グリッド決定

- 1軸の長さ `source` を目標セル数 `target` へ割り当てます。セル `i` の区間は `[floor(i×source/target), floor((i+1)×source/target))` です。
- 目標が元より大きい場合は空区間を1画素分に広げ、1画素を複数セルで共有します（最近傍的な拡大）。
- 各セルは区間内の画素から代表1色を選びます。
  - 透明画素（alpha 0）はRGBに関係なく1つの色として数えます。
  - 同数の色は、セル内で先に出現した色を選びます。これにより結果は入力だけで決まります。

## 色数制限

- `max_colors` は `None`（制限なし）または 1〜256 の整数です。
- 不透明画素（alpha ≠ 0）のRGB出現数を数えます。色数が上限以内ならそのまま返します。
- 超える場合はメディアンカットで代表色を作ります。
  1. 全色を1つの箱に入れる。
  2. 上限に届くまで、チャンネル幅が最大の箱を選び、そのチャンネルでソートして出現数の中央位置で2つに分ける。
  3. 各箱の出現数加重平均を代表色とし、重複を除く。
- 各画素は最も近い代表色（RGB二乗距離、同距離は先頭）へ置き換えます。alpha は元の値を保ちます。
- 透明画素は色数に数えず、そのまま残します。

## 決定性と副作用

- 同じ入力には常に同じ出力を返します。乱数・時刻・辞書の挿入順に依存しない順序付けを使います。
- 入力の `PixelGrid` は変更しません（不変）。

## Pixel Retouch 純粋ロジック（#374 段階1）

Pixel Retouch / Cleanup（Issue #374）の最初の段階として、決定的に動く純粋ロジックを `shared/pixel_retouch_core.py` に提供します。UI・Application 化・自動修正候補の生成は後続で扱います。

- `apply_pixel_edits(grid, edits)`: 指定した画素だけを1px単位で差し替えた新しいグリッドを返します。座標の範囲外・重複・不正な画素はエラーにします。
- `snap_to_palette(grid, palette)`: 不透明画素のRGBを、パレット内で最も近い色（RGB二乗距離、同距離は先頭の色）へ寄せます。alpha と透明画素は変えません。
- `find_isolated_pixels(grid)`: 4近傍に同一RGBAの画素が無い不透明な画素の座標を、行優先で返します。削除はせず、候補の提示にだけ使います。

入力のグリッドは変更しません。同じ入力には常に同じ結果を返します。テストは `tests/test_pixel_retouch_core.py` にあります。

## テスト

- `tests/test_pixel_art_core.py`: サイズ検証、区間割当、縮約の多数決・同数・透明の扱い、色数制限、決定性。
- `tests/test_pixel_art_image_io.py`: Pillow との相互変換とファイル読込。
- `tests/test_pixel_retouch_core.py`: 1px差し替え、パレットへの寄せ、孤立画素検出、入力不変、決定性。

## 後続 Issue

- #372 Text to Pixel Art / #373 Image to Pixel Art / #374 Pixel Retouch は、この純粋コアを共通利用する。
- 親 Issue #377 の Required と Acceptance のうち、Application 化・3入口の統合・nearest preview・transparent PNG 出力は未完了。
