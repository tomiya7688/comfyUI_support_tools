# Pixel Art Creator 共通コア（純粋ロジック）

[English](../en/pixel_art/README.md)

## 要約

Pixel Art Creator（Issue #377）の共通基盤のうち、決定的に動く純粋ロジックだけを提供します。対象は、グリッド決定（目標サイズへの区間割当と代表色への縮約）、色数制限の量子化、サイズ検証、そして変換計画をデータとして表す仕組み（段階2）、および候補の検証と採用（段階3）です。生成モデルの呼び出し、UI、Application化、プレビュー・書き出しは後続の Issue で扱います。Pillow の読込・変換は薄いアダプタに分け、中核は画素配列だけを入力とします。

## 対象と範囲

| 項目 | 本PRの扱い |
| --- | --- |
| `PixelGrid`（RGBA画素の不変グリッド） | 実装済み（`shared/pixel_art_core.py`） |
| サイズ検証（8〜256、任意のWxHを許容） | 実装済み |
| グリッド決定と縮約（セル代表色） | 実装済み |
| 色数制限の量子化（メディアンカット） | 実装済み |
| 変換計画（目標サイズと色数上限のデータ）と適用 | 実装済み（`shared/pixel_art_plan.py`、段階2） |
| 候補の検証と採用（計画を満たす候補の選択） | 実装済み（`shared/pixel_art_candidate.py`、段階3） |
| ニアレストネイバーのプレビュー拡大（1x〜32x） | 範囲外（後続） |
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

## 変換計画（段階2）

- `ConversionPlan`: 目標の横幅・縦幅・色数上限（`max_colors`、`None` は制限なし）を保持する不変のデータです。生成時に `validate_grid_size` と `validate_palette_limit` で検証します。
- `build_conversion_plan(width, height, max_colors=None)`: 検証済みの計画を作ります。範囲外の値は `ValueError` になります。
- `apply_conversion_plan(grid, plan)`: 次の順で適用します（`PLAN_STEPS`）。
  1. `downsample_grid` で目標サイズへ縮約する。
  2. `limit_palette` で、縮約後のセルの不透明色を上限以内にする。
- 色数は元画像ではなく縮約後のセルで数えます。透明画素は色数に数えず、そのまま残します。
- 計画は画像や画素を持たず、同じ入力と計画には常に同じ結果を返します。入力の `PixelGrid` は変更しません。
- 目標サイズは 8〜256 の範囲が必要です（`downsample_grid` の検証に従う）。

## 候補の検証と採用（段階3）

- 生成や変換の候補（`PixelGrid` の列）から、変換計画を満たすものを決める純粋な計算です（`shared/pixel_art_candidate.py`）。
- `validate_candidate(grid, plan)`: 候補の幅と高さが計画と一致するか、不透明色の種類数が上限以内かを判定し、`CandidateCheck`（`size_ok`・`palette_ok`・`color_count`、`conforms` で両方の成否）を返します。候補は変更しません。透明画素（alpha 0）は色数に数えません。
- `select_candidate(candidates, plan)`: 入力順で最初に `conforms` となる候補の添字を返します。満たす候補が無ければ `None` です。
- `adopt_candidate(candidates, plan)`: 満たす候補があれば、その候補をそのまま返します。無ければ先頭候補に `apply_conversion_plan` を適用して返します。候補が空なら `ValueError` です。
- 候補の選択は入力順だけで決まり、乱数や時刻に依存しません。入力の `PixelGrid` は変更しません。
- 候補の alpha 品質（半透明の扱い）や、画像からの構造推定（grid detection）は段階3の範囲外です。

## 決定性と副作用

- 同じ入力には常に同じ出力を返します。乱数・時刻・辞書の挿入順に依存しない順序付けを使います。
- 入力の `PixelGrid` は変更しません（不変）。

## テスト

- `tests/test_pixel_art_core.py`: サイズ検証、区間割当、縮約の多数決・同数・透明の扱い、色数制限、決定性。
- `tests/test_pixel_art_plan.py`: 変換計画の作成と検証、不変性、適用後の大きさ・色数・透明の扱い、決定性。
- `tests/test_pixel_art_candidate.py`: 候補の寸法・色数の判定、最初の適合候補の選択、採用時の変換の補い、空入力、決定性。
- `tests/test_pixel_art_image_io.py`: Pillow との相互変換とファイル読込。

## 後続 Issue

- #372 Text to Pixel Art / #373 Image to Pixel Art / #374 Pixel Retouch は、この純粋コアを共通利用する。
- 親 Issue #377 の Required と Acceptance のうち、次は未完了です。
  - UI・Application 化（3入口の統合）。
  - 生成モデル呼び出し（#372 Text to Pixel Art の生成バックエンド）。
  - nearest preview（1x/4x/8x/16x/32x の整数倍拡大）。
  - transparent PNG 出力・メタデータ・書き出し。
  - monochrome・custom palette・palette import/export。
  - 評価器（silhouette、cluster coherence など）。
