# Code quality gate / コード品質ゲート

[日本語](#日本語) | [English](#english)

## 日本語

このディレクトリは、既存legacyコードを一括で失格にせず、**新規・変更コードの品質悪化を止める**ための品質ゲートを管理します。

### 実行

~~~bash
python -m pip install -r requirements-dev.txt
python tools/quality/quality_gate.py
~~~

PRではbase branchとの差分Pythonファイルを検査します。

主な検査:

- Ruffによる高信頼なPython不具合検査
- 新規Pythonファイルへのより厳しいRuff検査とformat check
- 新規class / function / methodのJSON-like Comment Outs
- bare except / 例外握り潰し
- 新規 shell=True
- 1000行超ファイルの責務監査通知
- 巨大function / classの監査通知

1000行超や120行超functionは自動禁止ではありません。責務境界を確認する監査トリガーです。

### JSON-like Comment Outs coverage検査（報告のみ）

`python -m tools.quality.comment_coverage` は、tracked Pythonの宣言コメント適用状況を集計します（対象・除外・判定基準は [コメント適用範囲](../../doc/コメント適用範囲.md) を参照）。`--path-prefix` で対象を絞り、`--list` で未適用宣言を表示し、`--fail-on-unapplied` で未適用・判定不能を失敗にします。完了ゲートへの接続は親Issue完了後です。

### QUA300: UI層への外部処理追加の検出（EXT003）

`scripts/tabs/` 配下の `.py`（パスは区切り（`\` と `/`）と大文字小文字を正規化して判定）で、今回追加された行に外部処理の呼出し（`subprocess.run` / `Popen` / `call` / `check_call` / `check_output`、`os.system`、`requests.get/post/put/delete`、`urllib.request.urlopen`、`httpx.get/post/put/patch/delete/request/stream/send`（`httpx.URL` など通信しない呼出しは対象外）、`os.remove` / `unlink`、`shutil.rmtree` / `move`、`os.rename`）を追加すると、重大度 E で検出します。UI層にはこれらを書かず、Processing層またはAdapter層へ移してください。既存の違反は追加行ではないため検出しません。`from subprocess import run` のような別名の取り込みは検出できません。

## English

This directory contains the incremental quality gate used to **stop new or modified code from making quality worse without declaring all legacy code invalid at once**.

### Run

~~~bash
python -m pip install -r requirements-dev.txt
python tools/quality/quality_gate.py
~~~

On pull requests, the gate inspects Python files changed from the base branch.

Main checks:

- high-confidence Python defect checks with Ruff
- stricter Ruff checks and formatting for newly added Python files
- JSON-like Comment Outs on newly added classes, functions, and methods
- bare except and silently swallowed broad exceptions
- new shell=True usage
- responsibility-audit notices for files over 1000 lines
- audit notices for very large functions and classes

Files over 1000 lines and functions over 120 lines are not automatically forbidden. They trigger an explicit responsibility-boundary review.

### JSON-like Comment Outs coverage check (report-only)

`python -m tools.quality.comment_coverage` counts declaration-comment coverage across tracked Python files. See [Comment coverage scope](../../doc/en/comment_coverage_scope.md) for targets, exclusions, and judgment. Use `--path-prefix` to narrow the target, `--list` to print unapplied declarations, and `--fail-on-unapplied` to fail on unapplied or indeterminate items. Completion gate connection waits until the parent Issue is complete.

QUA300 (EXT003): adding an external call (subprocess, shell, HTTP, or file removal/move) on an added line of a `scripts/tabs/*.py` file is an error. Move such work to the Processing or Adapter layer. Existing lines are not checked, and aliased imports such as `from subprocess import run` are not detected.
