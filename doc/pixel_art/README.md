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
| Text to Pixel Art の段階1計画（サイズ選択・戦略名・パレット指定・縮約適用、`shared/pixel_art_plan.py`） | 実装済み（#372 段階1） |
| 生成モデル呼び出し（#372 段階2以降） | 範囲外 |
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

## Text to Pixel Art 段階1の計画（#372）

`shared/pixel_art_plan.py` は、生成モデルを呼ばずに変換計画を決める純粋ロジックです。

- `select_size_preset(size)`: 1辺が `SIZE_PRESETS`（256〜8）のいずれかかを確認します。プリセット外の値は受け付けません。
- `strategy_for_size(size)`: サイズ帯ごとの戦略名を返します。256/192/128 は `illustration`、96/64 は `character`、32 は `rpg_sprite`、16 は `tiny_icon`、8 は `symbol` です。段階2以降の生成と評価がこの名前で分岐します。
- `resolve_palette_limit(palette)`: パレット指定名を色数上限へ変換します。`auto`（制限なし）、`32`、`16`、`8`、`4` を受け付けます。`monochrome` と custom palette は未対応です。
- `build_plan(size, palette="auto")`: 上の結果を `PixelArtPlan`（width、height、strategy、palette、max_colors の不変オブジェクト）にまとめます。
- `apply_plan(plan, grid)`: 既存コアの `downsample_grid` で目標サイズへ縮約し、その後 `limit_palette` で色数を制限します。サイズ検証と量子化は既存の関数を再利用し、再実装しません。

透明背景、Best-of-N、評価器、プレビュー・書き出し、生成モデル呼び出しは段階1の範囲外です。

## 決定性と副作用

- 同じ入力には常に同じ出力を返します。乱数・時刻・辞書の挿入順に依存しない順序付けを使います。
- 入力の `PixelGrid` は変更しません（不変）。

## テスト

- `tests/test_pixel_art_core.py`: サイズ検証、区間割当、縮約の多数決・同数・透明の扱い、色数制限、決定性。
- `tests/test_pixel_art_image_io.py`: Pillow との相互変換とファイル読込。
- `tests/test_pixel_art_plan.py`: 標準サイズの受理、サイズ帯ごとの戦略、パレット指定の変換、計画の適用（縮約と色数制限）、決定性。

## 後続 Issue

- #372 Text to Pixel Art / #373 Image to Pixel Art / #374 Pixel Retouch は、この純粋コアを共通利用する。
- 親 Issue #377 の Required と Acceptance のうち、Application 化・3入口の統合・nearest preview・transparent PNG 出力は未完了。
