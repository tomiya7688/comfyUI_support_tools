# 構図テンプレート（Composition Template）の純粋ロジック

[English](../en/composition_template/README.md)

## 要約

Composition Template Extractor（Issue #355）の第1段階として、構図テンプレートの正規化・保存形式・再利用時の適用を純粋ロジックで提供します。画像解析は行わず、入力された数値データ（正規化座標）だけを扱います。テンプレートは内容・絵柄・色・キャラクター固有情報を含まず、それらを含むdictは保存・読込の両方で拒否します。画像解析アダプタ（SAM・Pose・Depth等）、UI、テンプレートライブラリ、プロンプト出力、生成ガイド、#348・#56・#82・#84・#354 への統合は後続段階で扱います。

## 対象と範囲

| 項目 | 第1段階の扱い |
| --- | --- |
| 正規化座標（ピクセル範囲 → 0〜1） | 実装済み（`normalize_box`） |
| `SubjectRegion`（役割・範囲・奥行き・向き・注目度・相対サイズ・任意の姿勢） | 実装済み |
| `CompositionTemplate`（アスペクト比・寄り・カメラ角度・地平線・消失点・領域・信頼度・抽出元） | 実装済み |
| 保存形式（dict / JSON、schema_version 1、決定的な順序） | 実装済み |
| 禁止キー（style・identity・colorなど）の拒否 | 実装済み（保存・読込の両方） |
| 別アスペクト比への適用（`crop` / `fit`） | 実装済み |
| `stretch`（歪ませる変換） | 禁止（ValueError） |
| 目標サイズへのピクセル範囲投影 | 実装済み（`to_pixel_regions`） |
| 画像からの抽出（検出・セグメンテーション・Pose・Depth・消失点推定） | 範囲外（後続。入力は数値データ） |
| 領域の smart reflow・foreground/midground/background 一覧の別フィールド化 | 範囲外（後続）。一覧は役割と奥行きの層から導く |
| 視覚的重心・三分割・対称性・斜線フロー等の評価項目 | 範囲外（後続） |
| テンプレートライブラリ・JSON 書き出しのファイル入出力・UI | 範囲外（後続） |
| プロンプト出力・生成ガイド・#348 / #56 / #82 / #84 / #354 への統合 | 範囲外（後続） |

## 座標系

- 座標は 0〜1 の正規化座標で、左上が原点です（x は右方向、y は下方向）。
- 領域の範囲は `[x0, y0, x1, y1]` で、`x0 < x1` かつ `y0 < y1` が必要です。
- 地平線（`horizon`）と消失点（`vanishing_points`）は、画面外を表せるよう 0〜1 の範囲外も許容します。
- 元画像の解像度に依存せず、同じ構図は同じ正規化座標になります。

## 保存形式

- 直下のキーは `schema_version`（1）、`aspect_ratio`、`shot_type`、`camera_angle`、`horizon`、`vanishing_points`、`regions`、`confidence`、`extraction_provenance` のみです。
- 領域のキーは `role`、`bbox`、`depth_layer`、`depth_order`、`facing_direction`、`attention_weight`、`relative_scale`、`pose_keypoints` のみです。
- `pose_keypoints` は任意で、`[名前, x, y]` の列です。人物以外のテンプレートでは空にできます。
- 出力は JSON のキーを並べて作るため、同じテンプレートからは常に同じ文字列になります。
- 禁止キー（`identity`、`character_id`、`style`、`artist`、`color`、`colors`、`palette`、`clothing`、`texture`、`object_appearance`、`source_object` など）と未知のキーは ValueError で拒否します。

## 適用（別アスペクト比への再配置）

| 方式 | 動作 |
| --- | --- |
| `crop` | 目標が細ければ横を、太ければ縦を切り出します。窓の位置は主題の中心に合わせ、画像内に収めます。主題が窓に収まらない場合は ValueError にします。窓の外になった領域は除き、はみ出した領域は窓で切ります。窓の外になった地平線は無い扱いにします。 |
| `fit` | 全体を目標の中へ余白付きで収めます。余白は縦または横に入り、全体の情報は失われません。 |
| `stretch` | 禁止です。 |

- 適用は元のテンプレートを変更せず、新しいテンプレートを返します。
- 例: 16:9 の元テンプレートを 9:16 へ `crop` すると、主題は窓の中央に寄り、横方向の座標だけが拡大されます。

## 投影（目標サイズのピクセル範囲）

- `to_pixel_regions(template, width, height)` は、各領域を目標サイズの整数範囲（半開区間）へ変換します。
- 開始位置は床、終了位置は天井で整数化するため、範囲は必ず 1px 以上になります。
- テンプレートのアスペクト比と目標のアスペクト比が違う場合は、先に `adapt_template` で適用します。

## 決定性と副作用

- すべての関数は入力だけで結果が決まります。乱数・時刻・ファイル・ネットワークは使いません。
- テンプレートと領域は不変（frozen）です。

## テスト

- `tests/test_composition_template.py`: 正規化（解像度非依存）、値の検証、保存形式の往復・決定性・禁止キーの拒否、crop / fit / stretch 拒否、地平線の扱い、目標解像度への投影。

## 後続 Issue

- 画像からの抽出アダプタ（検出・セグメンテーション・Pose・Depth・消失点）は、このテンプレートの入力を生成する。
- 親 Issue #355 の Required と Acceptance のうち、本段階で扱っていない項目（UI、ライブラリ、プロンプト出力、生成ガイド、各用途への統合、評価）は未完了。
