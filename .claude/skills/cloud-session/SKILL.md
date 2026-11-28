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
