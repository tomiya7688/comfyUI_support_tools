# ComfyUI JSON Workflow Preset Library（用途別プリセット）

[English](../../en/comfyui_support/workflow_preset_library.md) | [実用 workflow プリセット設計](presets.md) | [設計書の目次](../README.md)

## 要約

- 目的: 用途（例: キャラクター制作）から、必要なComfyUIノードと必須パラメータが分かる標準プリセットを、JSONで定義・検証・検索できるようにする。
- 状態: 第1段階（データ型・JSON読込と検証・用途検索）を実装済み。ComfyUIの実行・GUIは未実装。
- 最終確認日: 2026-12-21
- 親ページ: [実用 workflow プリセット設計](presets.md)
- 関連: Issue #267
- 実装: `src/comfyui_support_tools/shared/workflow_preset_library.py`、同梱データ `presets/workflow_presets/standard_presets.json`

## 背景と範囲

- 解決する問題: 利用者が「どのworkflowを使えばよいか」「何を指定すればよいか」を毎回調べる必要がある。プリセットの定義を機械的に検証できれば、欠落や重複を早く見つけられる。
- 第1段階の対象:
  - プリセットのデータ型（id、用途、必要ノード、必須パラメータ）
  - JSONからの読込と検証（必須項目の欠落、重複idの検出）
  - 用途による検索
  - 同梱する標準プリセット（最小1件）
- 対象外:
  - ComfyUIへの接続、workflowの実行、結果の取得
  - GUIでの表示・選択
  - 標準プリセットの追加（採用基準は[実用 workflow プリセット設計](presets.md)に従い、個別に決める）

## データ形式

JSONの最上位は `presets` 配列を持つオブジェクトです。各要素は次の項目を持ちます。

| 項目 | 型 | 必須 | 内容 |
| --- | --- | --- | --- |
| `id` | 文字列 | はい | プリセット内で一意の識別子。空文字は不可 |
| `purpose` | 文字列 | はい | 用途の説明。検索の対象。空文字は不可 |
| `required_nodes` | 文字列の配列 | はい | 必要なComfyUIノード種別の一覧 |
| `required_parameters` | 文字列の配列 | はい | 利用者が指定すべき必須パラメータ名の一覧 |

例（同梱の標準プリセット）:

```json
{
  "presets": [
    {
      "id": "character-txt2img-basic",
      "purpose": "キャラクター制作",
      "required_nodes": ["CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"],
      "required_parameters": ["checkpoint", "positive_prompt", "seed"]
    }
  ]
}
```

## 検証規則

| 違反 | 結果 |
| --- | --- |
| 最上位が `presets` 配列を持つオブジェクトでない | `WorkflowPresetError` |
| 要素が必須項目を欠く | `WorkflowPresetError`（欠落した項目名を含む） |
| `id` が重複する | `WorkflowPresetError`（重複したidを含む） |
| `id` / `purpose` が空、または文字列でない | `WorkflowPresetError` |
| `required_nodes` / `required_parameters` が配列でない、または空文字を含む | `WorkflowPresetError` |
| JSONとして読めない、ファイルがない | `WorkflowPresetError` |

`presets` が空配列の場合は有効とし、空の一覧を返します。

## 公開API

- `WorkflowPreset`: 1件のプリセット定義（不変）。生成時に項目を検証する。
- `WorkflowPresetError`: 読込・検証の失敗を表す例外（`ValueError` の派生）。
- `parse_workflow_presets(data)`: 読み込み済みの辞書を検証し、プリセット一覧にする。
- `load_workflow_presets(path)`: JSONファイルを読み、検証済みの一覧を返す。
- `find_presets_by_purpose(presets, purpose)`: 用途の部分一致（大文字小文字を区別しない）で検索する。検索語が空なら全件を返す。
- `BUNDLED_PRESET_PATH`: 同梱の標準プリセットJSONのパス。

## テスト

`tests/test_workflow_preset_library.py` で次を確認します。

- 正常な一覧の変換、空一覧の受理
- 必須項目の欠落、重複id、空の項目、配列でない項目、不正な最上位構造の検出
- 不正なJSON、存在しないファイルの検出
- 同梱の標準プリセットの読込
- 用途検索（部分一致、大文字小文字、該当なし、空検索語）

## 将来の段階（未実装）

- 必要ノードと実際のworkflow JSONを照合する検証
- ComfyUIへの実行と結果の取得
- 標準プリセットの追加（個別のIssueで採用基準を満たすものだけ）
