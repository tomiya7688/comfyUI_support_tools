# EU AI Act Transparency Assist: 開示用 sidecar（第1段階）

[English](../en/ai_disclosure/README.md)

## 要約

Issue #386 の第1段階として、AI生成の記録（生成ツール名、モデル名、生成日時、opt-in状態）から、開示用 sidecar JSON の内容を決定的に作る純粋関数とデータ型を提供します。opt-in が無効なら sidecar は作りません。C2PA の署名・画像への埋め込み・ファイル書き出しは後続段階で扱います。この機能は EU 法への準拠を保証するものではなく、技術的な開示メタデータの作成を補助するものです。

第2段階では、既存の sidecar が生成情報と整合するかを判定する純粋関数を追加しました（後述の「第2段階」）。

## 対象と範囲

| 項目 | 本段階の扱い |
| --- | --- |
| 生成情報の入力型（`AiGenerationInfo`） | 実装済み（`shared/ai_disclosure_sidecar.py`） |
| sidecar の内容の決定（`build_disclosure_sidecar`） | 実装済み |
| sidecar の JSON 文字列化（`serialize_disclosure_sidecar`） | 実装済み（ファイルへは書かない） |
| opt-out 時に sidecar を作らない | 実装済み（`None` を返す） |
| C2PA の署名・manifest 埋め込み | 範囲外（後続段階） |
| 画像・動画への metadata 埋め込み（XMP/EXIF 等） | 範囲外（後続段階） |
| sidecar ファイルの書き出し・既存 provenance の引き継ぎ | 範囲外（後続段階） |
| UI・既定値の変更・既存の生成/export フローの変更 | 範囲外（通常利用の挙動は変えない） |

## 入力と出力

- 入力 `AiGenerationInfo`（不変）:
  - `tool_name`: 生成ツール名（空不可、128文字以内）。
  - `model_name`: モデル名（任意。`None` は未指定）。空不可、128文字以内。
  - `generated_at`: タイムゾーン付きの `datetime`。
  - `opt_in`: 開示補助の opt-in 状態（真偽値）。
- 出力 `DisclosureSidecar`（不変）:
  - `schema` は `comfyui-support-tools.ai-disclosure-sidecar`、`schema_version` は `1`。
  - `ai_generated` は常に `true`。
  - `generator_tool`、`model_name`、`generated_at_utc`（UTC の秒単位、例 `2026-01-02T03:04:05Z`）。

## 規則

- **opt-out**: `opt_in` が `False` なら `None` を返し、他の入力は検証しません。通常の生成・export は変わりません。
- **個人情報**: 出力の項目は上記に固定され、自由形式のフィールドを持ちません。`tool_name` と `model_name` は `\`、`/`、`:`、`~` を含む値（パス・ドライブ文字・ホーム記号らしい値）を拒否します。呼び出し側は名称だけを渡します。
- **決定性**: 同じ入力には常に同じ結果を返します。時刻・環境変数・ファイルシステムは読みません。JSON はキー順を固定し、末尾に改行を付けます。
- **副作用なし**: import 時の処理やファイル入出力はありません。

## テスト

- `tests/test_ai_disclosure_check.py`（第2段階）: opt-out/opt-in の判定、JSON 形状の不整合、フィールドの過不足・型を含む値の不一致、報告の固定順、同じ入力で同じ結果、不正な生成情報の拒否。
- `tests/test_ai_disclosure_sidecar.py`: opt-out で出力なし（検証も行わない）、opt-in の各フィールド、JST から UTC への変換、モデル名の省略、不正な型・空値・タイムゾーン無しの拒否、パスらしい値の拒否、個人情報語・余分なキーが無いこと、同じ入力で同じ結果。

## 第2段階: sidecar の整合検証（純粋関数）

第2段階では、既に作られた sidecar の JSON 文字列が、生成情報から決まる期待値と整合するかを判定する純粋関数 `verify_disclosure_sidecar`（`shared/ai_disclosure_check.py`）を追加します。ファイル・ネットワーク・署名は扱わず、同じ入力には常に同じ結果を返します。判定結果は技術的な整合の結果であり、法令への準拠を意味しません。

| 項目 | 本段階の扱い |
| --- | --- |
| opt-out 時の判定 | 実装済み。sidecar が無いことを正しい状態とし、あれば不整合 |
| opt-in 時の判定 | 実装済み。sidecar が無ければ不整合 |
| JSON 形状の判定 | 実装済み。JSON 解析失敗・オブジェクト以外・キーの重複を不整合 |
| フィールドの過不足・値の一致 | 実装済み。不足・余分なキー、型も含む値の不一致を報告 |
| 署名・manifest の検証、ファイル読込 | 範囲外（後続段階） |

- 入力: `AiGenerationInfo` と、検証する sidecar の JSON 文字列（無い場合は `None`）。
- 出力 `SidecarCheckResult`（不変）: `ok`（不整合が無いか）と `issues`（`SidecarCheckIssue` の列、検証順で固定）。
- `SidecarCheckIssue` は `code`（固定コード）と `field`（フィールド名。対象が無い場合は空文字）だけを持ちます。期待値や実値は報告に含めないため、個人情報や長い値が出力されません。
- 型の扱い: JSON の `true` と整数の `1` は一致しないものとして扱います（`schema_version` などの型を厳密に比べる）。
- 生成情報が `build_disclosure_sidecar` の規則に反する場合は、判定の前に `ValueError` を伝えます。

| 不整合のコード | 意味 |
| --- | --- |
| `unexpected_sidecar` | opt-out なのに sidecar がある |
| `missing_sidecar` | opt-in なのに sidecar が無い |
| `invalid_json` | JSON として読めない |
| `duplicate_key` | 同じキーが複数ある |
| `not_object` | JSON がオブジェクトではない |
| `missing_field` | 必須フィールドが無い |
| `extra_field` | 期待しないフィールドがある |
| `mismatch` | フィールドの値（型を含む）が生成情報と一致しない |

## 後続段階

- C2PA Content Credentials の manifest 作成と署名、画像への埋め込み、manifest の検証。
- sidecar のファイル書き出しと、既存 provenance の入力からの引き継ぎ。
- 法改正や標準更新に合わせた値の vocabulary は adapter 側で管理する（本段階では固定埋め込みしない）。
- 既存 provenance を入力とした整合判定（既存項目との照合）。
