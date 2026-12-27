# Prompt Stability Guard（破綻しやすいプロンプトの検出）

[English](../../en/prompt_stability_guard/README.md)

## 要約

Prompt Stability Guard（Issue #383）の第1段階として、プロンプト文字列から「破綻しやすい要素」を検出する純粋関数と、検出結果のデータ型を提供します。検出項目には根拠を付け、検出結果に基づく調整の提案（重複の削除、過剰な重みの縮小、矛盾するタグの削除候補、見直しの提案）を返します。本段階では、モデル推論・GUI・I/O・出力の拒否は扱いません。拒否は mod の方針で行い、本体には入れません。

## 対象と範囲

| 項目 | 本段階の扱い |
| --- | --- |
| プロンプトのタグ分解・重み・正規化 | 実装済み（`shared/prompt_stability_guard.py`） |
| 重複・矛盾・過剰な重み・人物数・細部の過積載・視点競合・タグ数の検出 | 実装済み（共通ルール） |
| 根拠つきの検出項目（`RiskFinding`）と全体リスク | 実装済み |
| 調整の提案（`SuggestedAdjustment`）と採用済み提案の適用 | 実装済み（純粋関数） |
| SFW / NSFW 別の閾値・プロファイル | 後続（本段階は内容モードを記録するだけ） |
| LoRA 競合（#288）、モデル族ごとの書き換え（#348/#350） | 範囲外（後続） |
| 生成後の評価（#20）、再試行・局所修復（#247/#24） | 範囲外（後続） |
| 生成前の提示・プレビューの GUI、手動 override の UI | 範囲外（後続） |
| 履歴（PromptFailureHistory）、Fast/Standard/Quality/Overnight の予算 | 範囲外（後続） |
| 出力・操作の拒否、単純な禁止語フィルタ | 対象外（mod の方針） |

## 公開API

- `analyze_prompt_risk(prompt, content_mode)`: プロンプトを解析し、`PromptRiskReport` を返します。`content_mode` は `sfw` または `nsfw` です。
- `build_adjusted_prompt(prompt, adjustments)`: 呼び出し側が採用した `SuggestedAdjustment` だけを適用し、調整後の文字列を返します。
- `parse_prompt(prompt)`: タグ列（`PromptToken`）へ分解します。

データ型（すべて不変）:

| 型 | 内容 |
| --- | --- |
| `PromptToken` | 位置、元の文字列（raw）、本文（core）、正規化済み本文（text）、実効の重み |
| `RiskFinding` | ルール識別子、分類、重大度（low/medium/high）、説明、根拠の一覧、対象タグの位置 |
| `SuggestedAdjustment` | 操作（remove_duplicate / remove_contradiction_term / clamp_weight / review_tags）、対象位置、確認が必要か、説明、置換後の文字列 |
| `PromptRiskReport` | 内容モード、全体リスク（low/medium/high/extreme）、タグ数、項目の一覧、調整提案の一覧 |

## タグ分解

- 括弧（`(` `[` `{`）の外側のカンマでタグへ分ける。空の要素は除く。
- 丸括弧は1段ごとに 1.1 倍、角括弧は1段ごとに 1/1.1 倍の重みとする。
- 末尾の `:数値`（例: `(smile:1.3)`）は明示的な重みとして優先する。
- 正規化は小文字化、アンダースコアの空白置換、連続空白の統一。

## 検出ルール

| rule_id | 分類 | 重大度 | 条件 | 提案 |
| --- | --- | --- | --- | --- |
| `duplicate_tag` | redundancy | low | 同じタグが2回以上 | 2回目以降を削除（確認不要） |
| `contradictory_tags` | conflict | high | 矛盾組（standing/sitting など）が同時に存在 | 後から出現した側を削除（確認必須） |
| `excessive_weight` | weight | medium | 重みが 1.5 を超える | 1.5 へ縮小（確認必須） |
| `too_many_characters` | composition | medium | 人物指定の合計が 3 を超える | 見直し（確認必須） |
| `detail_overload` | density | medium | 手・顔・全身・背景などの細部指定が 3 件以上 | 見直し（確認必須） |
| `composition_conflict` | composition | medium | 視点・構図の指定が 2 件以上 | 見直し（確認必須） |
| `tag_density` | density | low | タグ数が 40 を超える | 見直し（確認必須） |

- 全体リスクは、項目がなければ low、最大の重大度を採ります。high の項目が2件以上なら extreme とします。
- 1つのタグに複数の提案を重ねません。重複削除の対象は、重み縮小などの他の提案から外します。
- `review_tags` は文字列を変えません。確認用の提案です。

## 調整の適用

- `build_adjusted_prompt` は、採用された提案だけを適用します。
- 同じタグへの複数の調整、範囲外の位置、未知の操作、置換値の欠落は `ValueError` にします。
- 調整しないタグは元の文字列を保ちます。区切りは `", "` に統一します。

## 決定性と副作用

- 同じ入力には常に同じ結果を返します。乱数・時刻に依存しません。
- 入力を変更しません。外部I/Oもありません。

## テスト

- `tests/test_prompt_stability_guard.py`: タグ分解、重み、各検出ルール、根拠、全体リスク、提案の重複回避、採用済み提案の適用、入力エラー。

## 後続

- SFW / NSFW の内容モード別プロファイルと閾値、モデル族ごとの PromptPolicy（#348/#350）。
- LoRA 競合の #288 連携、生成後評価 #20、再試行・局所修復 #247/#24。
- 生成前プレビューと手動 override の UI、履歴（PromptFailureHistory）、計算予算。
