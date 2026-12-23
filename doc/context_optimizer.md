# Context Optimizer 基盤

## 要約
- 目的: Codexへリポジトリ全体を毎回読ませず、Issue・差分・検索結果から必要最小限のcontextを作る。
- 状態: 基盤（Issue #43）を実装済み。段階1としてcontext予算と縮約計画の純粋ロジックを追加。Repository Map・Task Router・Symbol Slice・Telemetry は後続Issue（#44, #46, #34, #49, #53）。
- 最終確認日: 2026-12-23
- 関連: [ワークフロー](ワークフロー/workflow.md)、Issue #43、`tools/context/`、`tools/context/context_config.py`

## 構成
| 要素 | ファイル | 役割 |
| --- | --- | --- |
| 設定 | `tools/context/context_config.py` | 各最適化のON/OFFと上限値を読む。 |
| 作業パケット | `tools/context/task_packet.py` | Issueから目的・完了条件などを圧縮して `.codex/tasks/<番号>/task.json` へ書く。 |
| Repository Map | `tools/context/repo_map.py` | Pythonの構造（import・symbol）を `.codex/repo_map.json` へ書く。 |
| Diff Context | `tools/context/diff_context.py` | 差分のファイル・シンボル・短い抜粋を作る。 |
| Issue選択 | `tools/context/select_task.py` | 優先度順に1件のIssueを選ぶ。 |
| context予算・縮約計画 | `tools/context/context_budget.py` | 候補の件数・見積もりサイズ上限を検証し、超過時に残す候補・落とす候補を決める純粋ロジック（段階1）。 |

## 段階1: context予算と縮約計画
- 目的: 初期contextの件数と見積もりサイズに上限を置き、超過時の縮約方針を一定にする。
- 型: `ContextItem`（key・units・priority・required）、`ContextBudget`（max_items・max_units）、`ReductionPlan`（keep・drop・kept_units・over_budget）。
- `validate_budget` は上限が1以上の整数か、`validate_items` は key の空・重複、units の負値、型の誤りを拒否する（ValueError）。
- `plan_reduction` の方針:
  1. 必須候補（`required: true`）は予算を超えても必ず残す。超過した場合は `over_budget: true` を返す。
  2. 任意候補は優先度の高い順（同点は入力順）に並べ、件数と合計サイズの両方が収まる候補だけを残す。収まらない候補は飛ばして次を試す。
  3. `keep` と `drop` は入力順で返す。全候補が収まる場合は `drop` が空になる。
- 入力は変更しない。ファイル読込・外部ツール起動・I/Oは行わない。
- 範囲外（後続段階で扱う）: 実際のファイル走査、Repository Map との接続、ログ圧縮（#49）、Telemetry（#53）、設定ファイルからの予算読込、各ツールへの接続。
- テスト: `python -m unittest tests.tools.context.test_context_budget -q`（`PYTHONPATH=src` を付ける）。

## 処理の流れ
1. `context_config.load_config` が `.codex/context_config.json` を読む（無ければ既定値: すべてON）。
2. 生成物の出力先は `resolve_output_path` で `.codex/` 配下に限定する。絶対パス・`..`・ドライブ指定は拒否する。
3. 各ツールはローカルのファイルとGitの差分だけを読み、`.codex/` 配下へ書く。外部へ送信しない（Issue取得のGitHub API呼出しは既存の `select_task.py` と `task_packet.py` のみ）。

## 設定例
`.codex/context_config.json`（省略可。値は既定値）:

```json
{
  "task_packet": true,
  "repo_map": true,
  "diff_context": true,
  "select_task": true,
  "max_patch_lines": 80
}
```

- 未知のキー、型の違い、`max_patch_lines` の0以下は設定エラーになる（終了コード1）。
- 確認: `python tools/context/context_config.py` で有効な設定をJSONで表示する。

## Git管理
- `.codex/` 全体を `.gitignore` に入れ、生成物と設定をコミットしない。

## テスト
- `python -m unittest discover -s tests/tools/context -t . -p "test_*.py"`
- 設定の既定値・部分上書き・不正入力・出力先の逸脱防止を検査する（`tests/tools/context/test_context_config.py`）。

## 制約・未決事項
- 初期contextの件数上限、Task Router、Telemetry は未実装（後続Issue）。
- 各ツールは現時点では設定を読まない。ON/OFFによる動作切替は後続で各ツールへ接続する。
