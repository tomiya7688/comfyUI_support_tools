---
name: cloud-session
description: クラウド環境(claude.ai/code)でcomfyUI_support_toolsを作業する時の開始手順と環境メモ。セッション開始、「次」、使用量削減の判断時に使う。
---

# クラウドセッション手順(使用量削減)

正本ルールは `AGENTS.md` / `CLAUDE.md` / `/development-workflow`。ここは環境固有の近道だけを置く。

## 開始(1回で済ませる)
1. `git fetch origin` → `git status -sb`(作業ブランチはシステム指定の `ccr-*`)。
2. オープンPRは GitHub MCP の `list_pull_requests`(perPage 10, state open)。PR本文は長いので件名・head・draftだけ読む。
3. Issue選定はMCPの `list_issues` を使う。`tools/context/select_task.py` は **クラウドでTLS検証に失敗する**(certifi固定のため。`SSL_CERT_FILE`では直らない)ので使わない。
4. Issue本文は番号指定で1件だけ `issue_read`。他のIssue・docs全体は読まない。

## 環境メモ
- Python 3.13、pytest、certifi は入っている。ruff は未導入(必要なら `pip install ruff` を使い、ローカル専用の固定版指定は無理に合わせない)。
- `gh` は検索以外使わない。GitHub操作はMCP。`pr_safety.py` はクラウドでGitHub API接続できない場合がある→MCPでmergeability・checksを確認し、PR本文に未実行と書く。
- 実GUI / Windows UI Automation / ComfyUI実生成はクラウドで確認不可。未確認事項として書く。
- JSON comment規約の正本: `tomiya7688/Json-like-comment-outs`(`docs/jp/TEMPLATE.md`)。実例が必要な時だけ `add_repo` する。通常は `doc/コーディング規約.md` の節で足りる。

## 使用量を減らす習慣
- 検索は Grep/Glob を先に。対象ソース+対応テストだけ読む。同じファイルを再読込しない。
- テスト・gate出力は `| tail -20` で絞る。長い処理は `run_in_background`。
- 広い調査は Explore agent に任せ、結論だけ受け取る。
- 1回の指示では途中で止まらず、キリのいい所まで進める。往復が増えるほどキャッシュ読み取りの使用量が増えるため、判断待ちだけの返答や小刻みな報告をしない。
- 「次」= キリのいい所(テスト通過・設計書更新・コミット可能)まで確認なしで進める。
- コンテキストが約150kを超えたら、目的・現状・証拠・未完了を短く要約して新セッションへ。
- 完了前は `python tools/completion/completion_gate.py`。

---

# Cloud session procedure (reduce token usage) — English

Canonical rules live in `AGENTS.md` / `CLAUDE.md` / `/development-workflow`. This page only lists environment-specific shortcuts. (日本語版は上の節。)

## Start (do it once)
1. `git fetch origin` → `git status -sb` (the working branch is the `ccr-*` branch given by the system).
2. Open PRs: GitHub MCP `list_pull_requests` (perPage 10, state open). Read only the title, head, and draft flag; PR bodies are long.
3. Pick an Issue with the MCP `list_issues`. `tools/context/select_task.py` **fails TLS verification in the cloud** (it trusts only certifi; `SSL_CERT_FILE` does not fix it), so do not use it.
4. Read one Issue by number with `issue_read`. Do not read other Issues or all of `docs/`.

## Environment notes
- Python 3.13, pytest, and certifi are installed. ruff is not installed by default (use `pip install ruff` if needed; do not force a local pinned version).
- Use `gh` only for search. Do other GitHub work through MCP. `pr_safety.py` may fail in the cloud because GitHub API access is restricted: check mergeability and checks through MCP, and state in the PR body that `pr_safety.py` was not run.
- Real GUI, Windows UI Automation, and real ComfyUI generation cannot be checked in the cloud. Record them as unverified items.
- The canonical JSON-comment convention is `tomiya7688/Json-like-comment-outs` (`docs/jp/TEMPLATE.md`). Use `add_repo` only when an example is needed; `doc/コーディング規約.md` is usually enough.

## Habits that reduce usage
- Search with Grep/Glob first. Read only the target source and its matching tests. Do not reread the same file.
- Trim test and gate output with `| tail -20`. Run long jobs with `run_in_background`.
- Hand broad research to the Explore agent and take only its conclusion.
- Do not stop partway through a single instruction: carry it to a sensible unit. Each round trip adds cache-read usage, so avoid replies that only wait for a decision or report in small steps.
- "次" = proceed without confirmation to a sensible unit (tests pass, design doc updated, commit-ready).
- When the context passes about 150k, summarise the goal, current state, evidence, and open items briefly, and move to a new session.
- Before finishing, run `python tools/completion/completion_gate.py`.

## Issue をクローズする規則（必須）

- Issue は、受け入れ条件（`- [ ]`）を1つずつ確認し、すべて満たしてからクローズする。第1段階だけ終えて開いたままにする運用は禁止。
- 段階は、受け入れ条件が満たされるまで続けて実装する（「次」で段階を重ねる）。
- 満たせない項目は、理由タグを付けて未達と明記する: `[blocked:GPU]`（GPU 実学習）、`[blocked:REAL_ENV]`（ComfyUI・A1111 等の実環境）、`[blocked:DECISION]`（ユーザーの判断）。理由タグ付きが残る時はクローズせず、PARTIAL と報告する。
- 判定は `python tools/completion/issue_close_check.py <番号>` で行う。CLOSE_OK のときだけクローズする。
- 作業対象は「受け入れ条件を満たしていない Issue」とする。着手中（PR・ブランチあり）を含み、未着手に限らない。既に PR がある Issue は、そのブランチに続きを積む。
