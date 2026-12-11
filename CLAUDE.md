@AGENTS.md

For repository development, use `/development-workflow`. The shared skill lives at `.agents/skills/development-workflow/SKILL.md`; the Claude adapter only points to it. `AGENTS.md` and the linked bilingual workflow are the common rules, not a second Claude-specific policy.

<!-- tomiya-common-rules (cloud) -->
## 共通ルール（クラウド環境用の抜粋。ローカル専用の項目は除く）

- **署名**: アプリ完成までの作者表記は「Tomiya」。既存表記の一括置換はしない。
- **応答言語**: ユーザーが日本語で話しかけたら、報告・質問・状況説明はすべて日本語で書く。コード・コマンド・ログ・PRタイトルなど英語のままが正しいものは除く。英語で書く必要がある場合は、その理由を日本語で一言添える。自動通知（GitHub通知・バックグラウンド完了通知）の処理後の報告も同じく日本語。送信前に、報告文が日本語になっているかを必ず確認する。英語で書いてしまったら、次の返答の冒頭で日本語の要点を1行添えて訂正する。
- **無限応答の禁止**: 直前と実質同じ返答、判断待ちだけの返答、同じ通知への3回目以降の個別応答をしない。迷う時は既存の指示・設計書・安全側の既定値で進める。破壊的操作・課金・秘密/権限の変更・必須CIやレビューの迂回だけは確認する。
- **「次」**: 単独の「次」は、現在の目標に沿う設計または実装を、キリのいい所（関連テスト通過・設計書更新済み・コミット可能な単位）まで確認なしで進める指示として扱う。
- **まとめて進める**: 1回の指示は、キリのいい所まで止まらず進める。往復が増えるほどキャッシュ読み取りの使用量が増える。
- **作業単位（固定ルール・忘れない）**: 1つのPRの目安は約5000行の更新。細かい単位（数十行・数百行）で往復しない。PRを作る前に、差分行数（`git diff --stat origin/main...HEAD`）が約5000行に届いているか確認し、届いていなければ関連する作業を同じPRに足してから作る。「次」「まとめて」と言われた時も同じ。5000行に届かない理由（外部依存で進まない等）は、PR作成時に1行で報告する。
- **決定の自己責任（再発防止）**: 可逆な実装・設計・命名・Issueの扱いの選択は、ユーザーに聞かず自分で決めて、最終報告に理由を1行で書く。Issue・PRの完了判断は、本文の完了条件を1つずつ確認してから行い、未達なら未達と書く。「決めて」「自分で判断しろ」と言われた事項を再度質問しない。ユーザーに聞いてよいのは、外部への公開・削除・課金・権限変更に限る。
- **skills活用**: コンテキスト削減と品質向上に使えるskill（`/development-workflow`、`/simplify`、`/code-review`、token-shield系など）は積極的に使う。
- **JSON comment**: 宣言コメントは `doc/コーディング規約.md` の「JSON-like Comment Outs」に従う。正本は `tomiya7688/Json-like-comment-outs`（テンプレート: `docs/jp/TEMPLATE.md`、日本語版が正本）。必要になった時点で `add_repo` で読み取り用に追加して参照する。
- **待機で使用量を使わない**: 5秒超の前景sleepと確認だけの繰り返しをしない。長い処理は `run_in_background` で実行し、終了通知を待つ。ログは行数を絞って読む。
- **他ブランチ・他セッションを理由に止まらない**: 衝突しうる変更は確認なしで読み、自分のブランチで統合する。他者の未コミット変更を捨てる操作・強制push・ブランチ削除は確認する。
- **コメント**: 新規・変更したクラス・関数・メソッドの宣言直前に、日本語キー（責務・処理・引数・戻り値・フィールド）の宣言コメントを書く。このリポジトリのPythonはCI（QUA200）が判定する `# {` / `責務: [ … ]` 形式（`.claude/cloud-rules/COMMENT_RULES.md` 末尾参照）。内部の通常コメントも日本語。既存コードの一括書換えはしない。
- **設計書**: 入口は `doc/README.md`（目次。本リポジトリの設計書は `doc/`、英語版は `doc/en/` も同じPRで更新）。機能ごとに親ページを持ち、日本語（です・ます調）を正本とし、冒頭に要約を書く。設計変更と同じ作業で更新する。
- **自動化・テンプレ化**: 繰り返す作業はスクリプト/CIにし、AGENTS.md は必要資料へのリンクだけにする。
- **個人情報**: メールアドレス・氏名・認証情報を、URL・コミット・PR・Issue・外部サービスへ含めない。
- **使用量**: 検索対象と出力を絞り、同じファイルの再読込・巨大出力の貼り込みをしない。文脈が約150kを超えたら、目的・現状・証拠・未完了を短くまとめて新セッションへ引き継ぐ。
- **学習・重い推論（GPU優先）**: 学習・ファインチューニング・重い推論は、GPUを最大限使う設定を既定にする。CPUは、GPU非対応のライブラリ等で使えないと確認できた場合だけのフォールバックにし、理由を完了報告に書く。メモリ不足はCPUへ切り替えず、まずオフロードで解く（勾配チェックポイント、勾配累積で実効バッチ維持、8bitオプティマイザ、CPUオフロードの順）。精度は fp16 を使う（GTX 1080 は bf16 不可）。品質・必須テストは下げない。クラウド環境からはローカルPC専用の共有キューは使えないため、実際の学習・重い推論はクラウドで実行せずローカルで予約キュー経由に行う。完了報告に使用デバイス・メモリ・採用したオフロード手法を残す（未確認なら未確認と書く）。
- **除外（クラウドでは適用しない）**: Eドライブのworktree規則、共通キュー、学習キュー、Codex経由のWeb調査、複数AIレビューの起動手順（これらはローカルの `E:/projects` 環境の仕組み）。
- **実装はサブエージェント**: ソースコードの作成・変更は1行でも、`implementer`（haiku、基本）、`implementer-sonnet`（複数ファイル・込み入った不具合）、`implementer-opus`（設計をまたぐ難所。指定を許可済み）に、対象ファイル・変更内容・検証コマンドを渡して行う。主担当は調査・設計・依頼文・結果の確認・commit/PR を受け持ち、文書・データは直接編集してよい。汎用エージェントは `model` を指定する（基本 haiku）。`.claude/hooks/delegate_impl.py` が違反を拒否する。シェル等でソースを書いて回り込まない。
<!-- /tomiya-common-rules -->

## Repository-specific rules — English

- **Comments**: Put a declaration comment directly above each new or changed class, function, or method, with Japanese keys (responsibility, processing, arguments, return value, fields). The repository's Python uses the `# {` / `責務: [ … ]` format that CI (QUA200) checks; see the end of `.claude/cloud-rules/COMMENT_RULES.md`. Ordinary comments inside the implementation are also in Japanese. Do not bulk-rewrite existing code.
- **Design docs**: The entry point is `doc/README.md` (table of contents). Design docs live under `doc/`, and the English versions under `doc/en/` are updated in the same PR. Each feature has a parent page. Japanese (polite form) is canonical, and each page starts with a summary. Update docs in the same work as the design change.
- **Training and heavy inference (GPU first)**: Training, fine-tuning, and heavy inference default to using the GPU at maximum. Use the CPU only as a fallback when you have confirmed that the GPU cannot be used (for example, a library without GPU support), and record the reason in the completion report. Do not switch to the CPU when memory runs short; first try offloading in this order: gradient checkpointing, gradient accumulation to keep the effective batch size, an 8-bit optimizer, then CPU offload. Use fp16 for precision (bf16 is not available on GTX 1080). Do not lower quality or the required tests. The shared local queue is not available from the cloud environment, so do not run actual training or heavy inference in the cloud; run it locally through the reserved queue. Record the device used, the memory, and the offload methods adopted in the completion report, and write "not confirmed" when something was not verified.

## PRの作成・承認・マージ（ユーザーが事前に許可済み・確認不要）

このリポジトリ（`tomiya7688/comfyUI_support_tools`）では、ユーザーが次を事前に許可しています。許可を求めず実行します。

- **PR作成**: キリのいい単位の変更で完了ゲートが通ったら、作業ブランチからPRを作る。PRテンプレートがあれば見出しに従う。
- **承認とマージ**: 次をすべて満たした時だけ、承認してマージする。
  1. `python tools/completion/completion_gate.py` が通っている。
  2. 必須CIがすべて成功している。
  3. `python tools/completion/pr_safety.py <番号>` に stop 項目が無い。
     - このクラウド環境で `pr_safety.py` がGitHub APIに接続できない時は、MCPで取得したPR・ステータス・チェックランのJSONを `python tools/completion/pr_safety_offline.py --pr-json … --status-json … --checks-json … --allow-prefix …` に渡す。判定規則は同じ（`evaluate` を共用）。
  4. 差分に意図しない変更が無い。
- **購読**: PR作成後は確認せずPR活動を購読する。

次の場合は承認・マージせず、理由をユーザーへ報告します。ゲート失敗、CI失敗、pr_safety の stop、競合、想定外の差分。テストの無効化やチェックの迂回はしません。

**対象外（確認が必要）**: `main`/`master` への直接書込み、強制push、ブランチの削除。

## Response language — English

- **Response language**: When the user writes to you in Japanese, write all reports, questions, and status updates in Japanese. Keep code, commands, logs, and PR titles in English where English is correct. If you must write in English, add a one-line reason in Japanese. Reports after automatic notifications (GitHub notifications and background-task completion notices) are also in Japanese. Before sending, check that the report is in Japanese. If you wrote in English by mistake, open your next reply with a one-line Japanese summary and a correction.

## Decision ownership (recurrence prevention) — English

- **Decide reversible choices yourself**: for implementation, design, naming, and how to handle an Issue, make the call without asking the user, and state the reason in one line in the final report. Before declaring an Issue or PR complete, check each completion criterion in its body; if any is unmet, say so.
- Do not ask again about a matter the user has already told you to decide.
- Ask the user only before outward-facing or hard-to-reverse actions: publishing, deleting, billing, or permission changes.

## Creating, approving, and merging PRs (pre-authorized by the user; no confirmation needed) — English

In this repository (`tomiya7688/comfyUI_support_tools`), the user has pre-authorized the following. Do them without asking for permission.

- **Create a PR**: when a sensible unit of work passes the completion gate, open a PR from the working branch. If a PR template exists, follow its headings.
- **Approve and merge**: approve and merge only when all of these hold:
  1. `python tools/completion/completion_gate.py` passes.
  2. All required CI checks succeed.
  3. `python tools/completion/pr_safety.py <number>` reports no stop items.
     - When `pr_safety.py` cannot reach the GitHub API from this cloud environment, pass the PR, status, and check-run JSON fetched through MCP to `python tools/completion/pr_safety_offline.py --pr-json … --status-json … --checks-json … --allow-prefix …`. The rules are the same (it shares `evaluate`).
  4. The diff has no unintended changes.
- **Subscription**: after creating a PR, subscribe to its activity without asking.

If any condition fails (gate failure, CI failure, a pr_safety stop, a conflict, or an unexpected diff), do not approve or merge. Report the reason to the user. Never disable tests or bypass checks.

**Excluded (needs confirmation):** writing directly to `main`/`master`, force pushes, and deleting branches.

## サブエージェントのモデル配分
<!-- model-tier -->

- この節は、担当の使い分けに関する他の記述より優先する。
- haiku（`implementer`、基本）: 通常の実装・レビュー・調査。ファイル数が多いだけの作業も haiku。
- sonnet（`implementer-sonnet`）: 複雑な設計や判断。haiku が同じ作業で2回失敗した場合。
- opus（`implementer-opus`）: 特に専門的な作業や特に複雑な設計。
- 使用量を抑える: 実装以外は直接の1〜2回の操作で済むならサブエージェントを起動しない。同じ調査を重ねて頼まない。依頼文は対象と返答の上限を絞る。
- このプロジェクトの基準: 標準。呼び出し回数の目安 haiku 80 / sonnet 18 / opus 2。通常の実装・レビュー・調査は haiku、複雑な設計や判断は sonnet、特に専門的な作業や特に複雑な設計だけ opus。
