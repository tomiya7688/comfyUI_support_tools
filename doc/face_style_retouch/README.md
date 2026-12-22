# Face Style Retouch（顔だけの描画スタイル変更）

[English](../en/face_style_retouch/README.md)

## 要約

既存画像の顔領域だけについて、線・塗り・媒体・時代感・情報量を変える機能の設計書です。表情・本人性・顔向き・視線・髪・衣装・背景は維持することを目的にします。Issue #384 のうち、**段階1（画像や生成モデルを使わない純粋ロジック）** を実装済みです。顔検出・マスク生成・バックエンド呼び出し・GUI は後段の段階に残しています。

## 段階1の範囲（実装済み）

| 項目 | 実装 |
| --- | --- |
| 描画スタイル目標（線・塗り・媒体・時代感・情報量、表現の強さ、保持フラグ） | `shared/face_style_retouch/style_target.py` |
| 編集範囲（モード・対象顔の選択・変更軸と保持軸の分割、保持方針の検証） | `shared/face_style_retouch/edit_scope.py` |
| 顔領域の矩形幾何（余白の拡張、画像内への切り詰め、重なり率、解像度判定） | `shared/face_style_retouch/face_region.py` |
| 評価契約（スタイル成功と本人性・表情保持を分けたスコア、hard reject） | `shared/face_style_retouch/evaluation_contract.py` |
| 単体テスト | `tests/test_face_style_retouch.py` |

## 描画スタイル目標（FaceStyleTarget）

語彙は #64 Style Analyzer の軸に揃えます。未指定（`None`）の軸は変更しません。

| 軸 | 許容値 |
| --- | --- |
| `line_style` | `thin_line`, `thick_line`, `clean_lineart`, `rough_sketchy`, `soft_line`, `sharp_line` |
| `shading_style` | `cel_shading`, `flat_color`, `soft_shading`, `painterly`, `gradient_heavy`, `high_contrast_shading` |
| `medium` | `digital_anime`, `watercolor_like`, `oil_painterly_like`, `pencil_like`, `ink_like` |
| `era` | `retro_anime`, `anime_2000s`, `modern_anime`, `contemporary_illustration` |
| `detail_density` | `simplified`, `standard`, `detailed`, `highly_detailed`, `chibi_deformed` |

- `stylization_strength`: 0.0 から 1.0 の有限の数値（既定 0.5）。
- 保持フラグ（既定はすべて True）: `preserve_identity`, `preserve_expression`, `preserve_pose`, `preserve_gaze`, `preserve_hair`, `preserve_palette`。

## 編集モードと対象顔

| モード | 変更してよい軸 |
| --- | --- |
| `line_only` | `line_style` |
| `shading_only` | `shading_style` |
| `density_only` | `detail_density` |
| `full_face_style` | 5軸すべて |

- 顔の選択方式: `main`（面積が最大の顔。同面積は検出順が早い方）、`all`（全顔）、`selected`（1人）、`selected_group`（2人以上）。
- `main` と `all` では手動の顔番号を指定できません。番号は 0 以上で顔の数未満、重複不可です。
- 解決した対象顔の番号は昇順で返します。同じ目標を複数顔へ適用すれば、顔だけ絵柄を統一できます。

## 検証ルール（resolve_face_edit）

1. モードが既知であること。
2. `preserve_identity`, `preserve_expression`, `preserve_pose`, `preserve_gaze` が False ではないこと。False は本人性・表情・顔向きの変更を伴うため、この機能では拒否し、別Retouch（#353 等）へ振り分けます。
3. 変更する軸が1つ以上あり、すべてモードで変更可能であること。
4. 顔が1つ以上検出され、顔の選択方式が上の規則を満たすこと。

結果（ResolvedFaceEdit）は、モード、目標、変更軸、保持軸（残りの軸）、対象顔の番号を持ちます。保持軸は AXIS_NAMES を変更軸と過不足なく分けます。

## 顔領域の幾何（face_region）

- `FaceBox` は画像座標の整数矩形です。右端と下端は排他的な境界です。
- `expand_box` は長い辺に余白比率を掛けて整数画素へ四捨五入（0.5 は切り上げ）し、四方向に広げて画像内へ切り詰めます。
- `clip_box` は画像内に収め、完全に画像外の矩形は拒否します。
- `overlap_ratio` は自分の面積に対する共通部分の割合です。髪（前髪）との重なりの判定に使えます。
- `is_resolution_sufficient` は短い辺が `FACE_MIN_SIDE_PX`（暫定 64px）以上かを判定します。

画素単位のマスク、輪郭、髪の精密な境界は段階2以降で作ります。この段階の矩形は粗い領域として扱います。

## 評価契約（evaluation_contract）

評価器（画像モデル等）が出した 0.0 から 1.0 の個別スコアを受け取ります。評価値そのものは作りません。

- `style_score` = `style_match`（スタイル成功の単独指標）。
- `identity_expression_score` = 本人性と表情の平均（保持の単独指標）。
- `total` = style + identity + expression + pose + boundary + general − non_target_change − artifact_penalty。
- hard reject: 本人性が `IDENTITY_HARD_REJECT_THRESHOLD`（暫定 0.5）未満なら `identity_drift`、表情が `EXPRESSION_HARD_REJECT_THRESHOLD`（暫定 0.5）未満なら `expression_drift`。

閾値は暫定値です。実画像での校正は未確認です。

## 段階1で決めたこと（理由）

- 顔検出、マスク生成、バックエンド、GUI は含めません。純粋ロジックだけで契約を固め、後段が同じ契約を使えるようにするためです。
- `main` は面積最大の顔にしました。顔検出の並びに依存しないためです。
- `selected` は1人、`selected_group` は2人以上にしました。両者の意味を分けるためです（可逆な設計選択）。
- `density_only` モードを追加しました。Issue の「Preserve-first strategy」にある情報量だけの変更を表すためです。
- 閾値と最小解像度は暫定値です。実画像で決め直します。

## 段階1の対象外（残りの受入条件）

- 顔検出・顔パース・ランドマーク、画素マスクとブレンド（顔・髪の境界）。
- #64 Style Analyzer との接続（before/after の軸評価）。
- 自然言語の指示と reference 画像からのスタイル抽出。
- バックエンドの能力ルーティング、候補生成、Top-K、局所repair、バッチ・複数顔の統一実行。
- 結果・メタデータのスキーマ（FaceStyleRetouchResult）、UI。
- 実画像・モデルによる検証（未確認）。

受入条件（Issue #384 の Acceptance）のうち、段階1で満たすのは「保持方針の契約（本人性・表情・顔向き・視線を変えない）」「線だけ・塗りだけ・全体を選べる（編集モードの契約）」「style成功と保持を別々に示す評価契約」の3点を契約データとして表すところまでです。実際の画像での達成は未確認です。

## 関連

- 親ページ: [Issue #384 Face Style Retouch](https://github.com/tomiya7688/comfyUI_support_tools/issues/384)
- 関連: #24 Semantic Tag Retouch, #353 Expression Retouch, #64 Style Analyzer
- 実装: `src/comfyui_support_tools/shared/face_style_retouch/`
- テスト: `tests/test_face_style_retouch.py`
