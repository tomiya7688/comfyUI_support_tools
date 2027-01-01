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

## 「次」の作業ループ（正本）
「次」1回ごとに、次の7種類から作業を選ぶ。作業が無くなるまで続ける。
1. PRの処理: 開いているPRを確認。CI成功はpr_safety・AIレビュー確認後にマージ。失敗は原因を直してpush。
2. PRの作成: 完了した単位はコミット・push・PR作成まで行う（依頼は不要）。
3. 設計を深める: 候補案を比べ、最も良い案を1つ採用する。
4. 実装: 依存元になっているものを優先する。
5. 評価・分析: 結果を分析し、設計書（doc/ と doc/en/）を更新し、必要ならIssueを立てる。
6. Issueの確認: 本文の完了条件を1つずつ確認する。
7. 学習テスト: GPUで学習を回す。並列作業と取り合わないよう、CPU側のワーカー数（データ読込など）だけ1に指定する。

並列: 上記から必ず8〜12件を選び、1つのメッセージで同時に implementer（haiku）を起動する。3件などの少数で止めない。完了通知ごとに1件補充し、8〜12件を常に保つ。学習テストも、この並列作業の1件として組み込む。sonnet は3%以下。同じ共有ファイルを触る作業だけ直列にする。サブエージェントの結果は、worktree の head・git status・trailer・gate を主担当が原典で確認してから push と PR にする。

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

## The "次" work loop (canonical)
Each "次" picks work from these seven kinds and continues until none is left.
1. PR handling: check open PRs. If CI passes, merge after pr_safety and AI-review checks. If it fails, fix the cause and push.
2. PR creation: a finished unit gets commit, push, and PR creation (no request needed).
3. Deepen the design: compare candidates and adopt the best one.
4. Implementation: prioritize work that other work depends on.
5. Evaluate and analyze: analyze results, update the design docs (doc/ and doc/en/), and open an Issue if needed.
6. Issue review: check each completion criterion in the Issue body.
7. Training test: run training on the GPU. To avoid competing with parallel work for CPU, set only the CPU-side worker count (for example, data loading) to 1.

Parallel: always pick 8 to 12 units from the above and start the implementers (haiku) in one message. Never stop at a smaller number such as 3. Refill one slot per completion notice so 8 to 12 stay running. The training test is one of the units in this parallel work. Sonnet stays at 3% or less. Serialize only units that touch the same shared file. Verify each subagent result (worktree head, git status, trailer, gates) before push and PR.

## Habits that reduce usage
- Search with Grep/Glob first. Read only the target source and its matching tests. Do not reread the same file.
- Trim test and gate output with `| tail -20`. Run long jobs with `run_in_background`.
- Hand broad research to the Explore agent and take only its conclusion.
- Do not stop partway through a single instruction: carry it to a sensible unit. Each round trip adds cache-read usage, so avoid replies that only wait for a decision or report in small steps.
- "次" = proceed without confirmation to a sensible unit (tests pass, design doc updated, commit-ready).
- When the context passes about 150k, summarise the goal, current state, evidence, and open items briefly, and move to a new session.
- Before finishing, run `python tools/completion/completion_gate.py`.
