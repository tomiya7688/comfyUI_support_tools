# ツール・設定レジストリ（Issue #447 段階1）

## 要約
ツールの安定ID・表示名キー・有効状態・settingsキーを、1か所（`ToolEntry`）に一度だけ書く純粋なデータモデルを定義します。実装は `src/comfyui_support_tools/shared/tool_registry.py` にあり、GUI・app.py・settings には依存しません。重複と参照切れは例外ではなく `RegistryIssue` のデータとして返します。段階1は純粋ロジックとテストだけで、GUIへの接続と app.py の変更は後続の作業です。

## 関係する既存の変更
- PR #524（部分 #447）は、`scripts/tab_catalog.py` の `ToolDescriptor` / `TOOL_DESCRIPTORS` を旧タブの正本にし、`TAB_CATALOG` と settings ID を導出しました。
- 本段階の `ToolEntry` / `ToolRegistry` は #524 とは別の、GUI非依存の共有層です。#524 の `ToolDescriptor` は置き換えず、重複させません。両者の統合（旧タブ側の導出元を `ToolRegistry` へ移すこと）は後続の作業です。

## データモデル
- `ToolEntry`（不変）: `id`（安定ID。class名やファイル名を識別子にしない）、`label_key`（表示名を引くキー。表示文字列を直接持たない）、`enabled`（bool）、`settings_keys`（settingsキーの列。登録順を保持）。
- 生成時の検証: `id`・`label_key` は空でない文字列、`enabled` は bool、`settings_keys` は文字列の列（文字列単体は拒否）。違反は `ValueError`。
- `ToolRegistry`（不変）: `entries` を登録順に保持します。ID重複・settingsキー重複がある場合は構築を拒否します（`ValueError`）。
- 検索: `find`（無ければ None）、`get`（無ければ `ValueError`）、`ids`、`enabled_ids`、`owner_of_settings_key`。UIの順序は `entries` の登録順で決まります。
- 有効状態の変更: `with_enabled` は元の登録簿を変えず、新しい登録簿を返します。

## 整合性検査
- `check_consistency(entries, *, known_label_keys=None, known_settings_keys=None)` は問題の一覧（`RegistryIssue`: kind・subject・detail）を返します。例外は投げません。
- 検出する種類: `duplicate_id`（ID重複）、`duplicate_settings_key`（settingsキー重複。同じツール内の重複も含む）、`missing_label_key` と `missing_settings_key`（既知の集合にない参照）。
- 既知の集合を `None` にすると、その参照検査は省かれます。GUIや翻訳カタログを接続する段階で、既知の集合を渡して検査します。

## 拡張の基準
- 偽ツールを追加するには `ToolEntry` を1件足すだけで、検索と検査に載ります（テストで確認）。
- IDを改名しても、settingsキーは同じキーのまま持ち主だけが新しいIDになります。settingsの保存キーは `settings_keys` が正本です。

## 未実装（残作業）
- GUI（legacy UI / 新GUI）の接続: 旧タブ一覧と順序を `ToolRegistry` から引くこと。
- `scripts/app.py` の登録は手で並べたままです。legacy registration adapter を後続で作ります。
- `scripts/tab_catalog.py`（#524 の `ToolDescriptor`）と `STABLE_SETTINGS_IDS` の統合、または縮小。
- category・media_kinds・action_id・migration_state の項目は、段階1では持ちません。
- 既知の表示名キー・settingsキーの一覧（カタログ）は、まだ用意していません。
- Issue #447 の完了条件（rename regression の実機確認、legacy order 互換の総合確認）は未達です。

## テスト
- `tests/test_tool_registry.py`: 生成時の検証、登録順の検索、settingsキーの持ち主、有効状態の変更、重複の拒否、整合性検査の問題のデータ化、偽ツール追加、改名時の持ち主。
