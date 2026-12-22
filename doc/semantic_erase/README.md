# Semantic Erase Retouch 純粋ロジック（段階1）

[English](../en/semantic_erase/README.md)

## 要約

Semantic Erase Retouch（Issue #385）のうち、モデルや GPU を使わずに決定的に検証できる純粋ロジックだけを提供します。対象は、消去対象の意味指定（`SemanticEraseTarget`）、タグと範囲の検証、二値マスクの検証、消去候補の信頼度・範囲・保護領域による絞り込みと選択方針、履歴レコード、残存確認後の次の行動の決定です。検出器・分割器・inpaint backend・評価器・UI は後続段階で扱います。実画像・実モデルによる確認は未確認です。

## 対象と範囲

| 項目 | 段階1の扱い |
| --- | --- |
| 検索語の正規化（タグ・自然文の入力形） | 実装済み（`normalize_tag`） |
| `SemanticEraseTarget`（対象種別・選択方針・補完方針・保護項目・信頼度） | 実装済み（`build_target`） |
| 範囲制約 `RectRange`（半開矩形、中心点判定） | 実装済み |
| 二値マスク `MaskSpec`（寸法検証・外接矩形） | 実装済み |
| 対象画像に対する範囲・マスクの寸法検証 | 実装済み（`validate_target_for_image`） |
| 候補 `RegionCandidate` と消去計画 `plan_matches` | 実装済み |
| 保護領域（protected）と信頼度・範囲による除外 | 実装済み |
| 履歴レコード `EraseRecord`（非破壊の不変条件） | 実装済み（`build_erase_record`） |
| 残存確認後の行動の決定 `decide_residual_action` | 実装済み（判定規則のみ） |
| 自然文から `SemanticEraseTarget` への変換（Semantic Query Resolver） | 範囲外（段階2以降） |
| GroundingDINO / SAM 2 / Grounded SAM 2 / CLIPSeg の adapter | 範囲外（段階2以降） |
| 属性・状態（bruise, tear 等）の VLM / 顔・人体パース fallback | 範囲外（段階2以降） |
| LaMa / MAT / BrushNet / PowerPaint / diffusion inpaint の backend と Router | 範囲外（後続） |
| マスクの拡張・dilation・soft boundary 候補の生成 | 範囲外（後続。段階1はマスクの形だけ定義） |
| fill 方針の実処理、補完品質・非対象保持・境界の評価器 | 範囲外（後続） |
| 残存の再検出（同じ query の再 detect） | 範囲外（後続。段階1は閾値判定の規則のみ） |
| 局所 repair、Best-of-N、Fast/Standard/Quality/Overnight | 範囲外（後続） |
| batch、履歴の保存・undo/redo・UI | 範囲外（後続） |
| 実画像・実モデルによる評価 | 未確認 |

## 値域

- 消去対象の種別: `object`, `attribute`, `state`, `mark`, `text`, `artifact`。
- 選択方針: `remove_all`, `remove_selected`, `remove_all_except_selected`, `review_before_erase`。
- 補完方針: `auto`（既定）, `restore_natural_skin`, `restore_cloth`, `restore_background`, `neutral_clean`, `custom_prompt`。
- 保護項目: `identity`, `expression`, `hair`, `clothing`, `background`, `style`（重複は不可）。
- 信頼度の閾値: 0〜1 の数値（既定 0.5）。
- 検索語: 空白を1つにまとめ小文字化した後、空でなく200文字以内。
- 補完指示: 最大500文字。`custom_prompt` のときは必須、それ以外は任意。

## 範囲と保護領域の規則

- 範囲制約は半開矩形 `[left, right) × [top, bottom)` で表します。
- 候補の所属は候補矩形の中心点で決めます（範囲をまたぐ候補の判定を決定的にするため）。
- 保護領域は、候補矩形が1画素でも重なれば除外します（安全側）。
- 除外の順序は、信頼度未満 → 範囲外 → 保護領域です。除外理由は `low_confidence`, `out_of_range`, `protected` です。
- 選択系の方針は、選択IDが適格候補の中に無い場合に拒否します。

## 履歴レコード

- `EraseRecord` は1回の操作を表します。状態は `applied`（消去あり）、`needs_review`（確認待ち）、`rejected`（すべて除外）、`no_match`（候補なし）のいずれかです。
- `original_kept` は常に真でなければなりません。元画像を上書きする記録は作れません（非破壊）。

## 残存確認の規則

- 残存信頼度が閾値未満なら `accept`。
- 閾値以上で試行回数が上限未満なら `expand_mask_retry`（マスクを広げて局所 retry）。
- 上限に達したら `report_residual`（残存として報告）。
- 全画像の再生成は行いません。

## 決定性と副作用

- すべて純粋関数です。乱数・時刻・ファイルI/O・モデル呼び出しはありません。
- データクラスは不変で、入力は変更しません。

## テスト

- `tests/test_semantic_erase_core.py`: 正規化、範囲・マスク、対象の検証、画像寸法の検証、候補計画（選択方針・除外・重複）、履歴、残存判定。

## 後続段階へ残す Acceptance（#385）

- tag だけで指定要素を削除できる、tag + range で候補を絞れる、などの実動作は、検出器と backend を接続する段階で確認します。段階1は、その判断に使う純粋な規則と型だけを提供します。
- 未完了: 自然文入力、検出器 adapter、属性 fallback、backend、評価器、局所 repair、batch、UI、履歴の保存。
