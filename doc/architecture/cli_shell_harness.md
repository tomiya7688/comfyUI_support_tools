# CLI Shell / Agent Harness（段階1: 純粋部分）

> 英語版: [cli_shell_harness.en.md](cli_shell_harness.en.md)

## 要約

Issue #317 の CLI-Anything 互換 Agent Harness のうち、外部プロセス・GUI・ComfyUI に依存しない純粋部分を
`comfyui_support_tools.shared.cli_shell` に実装した。含むのは、コマンド定義と登録、引数検証、
機械可読な成功・失敗 envelope、終了コードの決定、capabilities 用の説明生成である。
実コマンドの配線、REPL、console entrypoint、PyInstaller 配布、SKILL.md は後続段階とする。

## 段階1の範囲

| 範囲 | 状態 |
| --- | --- |
| コマンド定義（`CommandSpec` / `ArgumentSpec`）と登録（`CommandRegistry`） | 実装済み |
| 引数検証（未知の引数、必須不足、型、選択肢、既定値） | 実装済み |
| 結果 envelope（`build_success` / `build_failure`）と JSON 文字列化 | 実装済み |
| エラーコードと終了コード（0/1/2）の対応 | 実装済み |
| capabilities 用のコマンド説明（`describe_commands`） | 実装済み |
| 実 Application API への接続、ComfyUI 起動、外部 CLI 実行、GUI | 未実施（段階2以降） |
| entrypoint `cli-anything-kadoka-tools`、REPL、`--json` の配線 | 未実施（段階2以降） |
| session / state 永続化、job 連携、SKILL.md、PyInstaller 配布 | 未実施（後続） |

## 責務と配置

- `command_registry.py`: コマンドの定義・登録・引数検証。実処理を持たない。
- `result_envelope.py`: 結果の構造とエラーコード。stdout へ出す JSON 文字列を作る。
- 依存は標準ライブラリのみ。CLI は後続段階で Application API を呼ぶ薄い層とし、処理ロジックを複製しない。

## envelope の契約

成功:

```json
{"ok": true, "command": "workflow.list", "data": [], "warnings": [], "artifacts": []}
```

失敗（`command` は追加項目。`data` と `artifacts` は含めない）:

```json
{"ok": false, "command": "workflow.run", "error": {"code": "BACKEND_UNAVAILABLE", "message": "ComfyUI is not available"}, "warnings": []}
```

- 終了コード: 成功は 0、`INVALID_ARGUMENT` / `UNKNOWN_COMMAND` は 2、その他の失敗は 1。
- JSON は `ensure_ascii=False` かつキー順を安定させた1行とする。

## 検証

- `tests/test_cli_shell_contract.py`（unittest）で登録、引数検証、envelope、終了コードを確認する。
- 未確認: 実際の `--json` 出力、subprocess による CLI 起動、packaged exe での動作。段階2以降で行う。

## 参照

- Issue #317（CLI-Anything 互換 Agent Harness / Shell）
- 上流: https://github.com/HKUDS/CLI-Anything （Apache-2.0。本段階はコードを流用していない。protocol/UX の互換のみを対象とする）
