# One-cycle development workflow

[日本語](ワークフロー.md) | [Documentation index](../README.md)

One work cycle covers one Issue or an existing related PR. Design, implementation, and review are distinct responsibilities even when one person performs multiple roles. The sources of truth are the Issue requirements, source code, [coding standards](../coding-standards.md), and this workflow; scratch notes and AI summaries are not authoritative.

## Shared start (every cycle)

1. Check `git remote -v` and `git status --short --branch`. Identify the repository and preserve user changes, including untracked data.
2. **Run `git fetch origin` before deciding the next action, every time.** If it fails, record remote freshness as unverified and do not make a selection or merge decision that relies on fresh remote state. Fetching and integrating are separate operations.
3. After fetching, inspect `git log --oneline --left-right HEAD...origin/main` and only relevant diffs. Do not blindly `git pull origin main` on a task branch. Update the base deliberately, on the appropriate branch, after inspecting changes and conflicts.
4. Inspect open PRs first. If one relates to the task, check its latest head, diff, CI, review comments, and conflicts. Prefer updating or reviewing that PR over creating a duplicate. Do not read every unrelated PR in full.
5. Otherwise, select one Issue. Respect a supplied number, or use `python tools/context/select_task.py`. Read its body, relevant comments, priority, dependencies, and acceptance criteria. Use `python tools/context/task_packet.py <issue-number>` when useful.

Repeat these steps on a new work cycle, resumption, PR review, and merge decision. A fetch from a previous cycle is not a substitute. If fetching is unavailable, distinguish locally verified work from remote-dependent decisions in the handoff.

## One-cycle procedure (design → implementation → evaluation)

Every task passes through these five stages in order. At the end of each stage, record whether its exit condition was met. If it was not met, return to the previous stage.

| Stage | Entry condition | Exit condition and where it is recorded |
| --- | --- | --- |
| 1. Start | The "Shared start" steps above are complete | A working note listing the Issue/PR, acceptance criteria, and exclusions, one per line |
| 2. Design | Acceptance criteria are settled | The design is written in the matching feature design doc under `doc/` (purpose, scope, structure, processing flow, tests, open questions). Decisions with lasting rationale go in an ADR |
| 3. Implementation | The design doc matches the intended change | Target code and matching tests are changed; formatting, static checks, and targeted tests pass. Japanese and English docs are updated in the same PR |
| 4. Evaluation | Implementation is done and self-review is complete | Follow the evaluation steps below, gather evidence for each acceptance criterion, and record the result in `doc/評価/` |
| 5. Completion | Evaluation shows every acceptance criterion is met | Do "Commit and PR (required every time)" below, then the review and merge steps ("Review and completion"), then update the Issue and follow-ups |

### Evaluation steps

1. **Check each acceptance criterion.** For each one, write "met", "not met", or "unverified", with evidence such as command results, output values, screens, or logs. Do not write "met" without evidence.
2. **Run the automated checks.** Pass `python tools/completion/completion_gate.py` and run the targeted tests. Judge success by exit code, not by matching output text.
3. **Separate what needs real execution.** When GUI, external API, GPU, or a real backend is involved, run it for real. Record anything that could not be run as "unverified" with the reason; do not call it complete.
4. **Record the evaluation.** Write one evaluation per file at `doc/評価/<YYYY-MM-DD>-<target>.md`. Include when and what was checked, the data and procedure used, the result, the judgment (pass or return), and the unverified items.
5. **Returning on failure.** If the same failure occurs twice, identify the root cause once before further fixes. If the error is in the spec, return to design; if in the code, return to implementation; then rerun evaluation from the start.

### Commit and PR (required every time)

When every acceptance criterion is met in evaluation and the completion gate exits with 0, do the following every time, without waiting for the user's instruction.

1. Run `git add` naming each changed file. Do not include untracked user data, unrelated diffs, or changes the user has kept pending.
2. Commit on the task branch. End the commit message with the author line that the repository's rules require. Never commit directly to `main`/`master`.
3. Push the task branch. Create a PR if none exists; otherwise update the existing PR. Write the PR body in Japanese, with the Issue, the changes, links to the evaluation record in `doc/評価/`, and any unverified items.
4. On the latest PR head, wait for required CI to finish and confirm its result. Do not merge yet.
5. **Merge every time, after review.** Once the review in "Review and completion" below has cleared every finding on the latest head, run `python tools/completion/pr_safety.py <PR number>`. When all three hold — required CI succeeded, `pr_safety` reports no stop items, and the diff has no unintended changes — merge that PR. If any one fails, do not merge; list the failed item and the reason in the completion report. Wait for CI to finish and check its result before deciding; do not start other work in the meantime.
6. The completion report includes the commit hash, the PR number and URL, the CI result, and the `pr_safety` result.

Prohibited: force pushes, deleting branches, and writing directly to `main`/`master`. If one of these is needed, do not run it; report the reason and the operation required. If pushing or PR creation is impossible for lack of authentication or permission, record the reason in the completion report and treat the step as not done.

## Shared and individual responsibilities

Every contributor must confirm the Issue scope and primary sources, protect user data, avoid unrelated changes, distinguish verified from unverified results, keep Japanese and English docs in sync, and leave a handoff. These duties remain even when working alone.

| Role | Role-specific result and decision | Handoff |
| --- | --- | --- |
| Coordinator | Check PRs first, arrange Issue priority/dependencies and assignments, prevent duplicate work. Do not impersonate authority to message or merge. | Issue/PR, owner, base/head, next owner |
| Designer | Define goal, exclusions, boundaries, alternatives, acceptance criteria, and verification. Do not claim implementation or review approval. | Design choices, sources, open questions, smallest implementable unit |
| Implementer | Change code, tests, and docs on a task branch; self-review and prepare the PR. Do not call self-review independent review. | Scope, validation results, unverified items, risks, PR URL |
| Reviewer | Independently assess the latest-head diff with evidence and locations; recheck the new head after fixes. | Findings and resolution state, remaining verification, reviewed head |
| Merger | Confirm required CI, reviews, conflicts, base/head, and `pr_safety` at the end. Do not merge on failure or unknown status. | Merge result, Issue state, follow-up work |

People may hold multiple roles, but record who held each and whether independent review occurred in the Issue/PR. If no independent reviewer is available, say "self-review only." Hand off any action outside the assignee's authority as a request; do not claim it was done.

Each handoff includes Issue/PR, current and next role/owner, branch/base/head, scope, evidence links, executed checks and results, unverified items, unresolved findings, and next action. Persist decisions in the Issue/PR or canonical docs, not only local notes.

## Design

Extract Goal / Required / Acceptance and exclusions from the Issue. Search for relevant design, source, and matching tests, then read only needed portions. Decide responsibility, API/dependency boundaries, third-party licensing, and the need for real GUI/API/GPU checks. Split large work into small dependency-ordered units, not one mixed PR. Stop exploring once the evidence needed to implement and verify safely is available.

## Implementation

Use an Issue-specific branch, never edit `main`/`master` directly. Read the [coding standards](../coding-standards.md) before code changes. Edit target code and tests and update Japanese/English docs in the same PR. Never stage unrelated untracked user data. Run focused tests, static checks, and `git diff --check`; report actual GUI, external API, GPU, real-backend, and CI evidence separately.

Before PR, self-review acceptance coverage, diff scope, JSON-like declaration comments, error handling, dependencies/licenses, meaningful tests, bilingual docs, secrets, and user-data inclusion. Do not commit or open a PR if `python tools/completion/completion_gate.py` fails. Stage explicit target files only. Write the PR body in Japanese with its Issue, changes, validation results, and unverified/deferred items.

### Pre-checks to run locally before CI fails (new files and new settings)

1. **New files are linted with strict Ruff rules.** Run `python -m ruff check --config ruff.toml --select "E4,E7,E9,F,I,B,UP" <new files>` and `python -m ruff format --check --config ruff.toml <new files>` (rules live in `STRICT_NEW_RULES` in `tools/quality/quality_gate.py`). Modified existing files are not held to the strict rule set.
2. **Preset key sets of settings dataclasses are locked.** `tests/test_tab_settings_contracts.py` asserts the key set of `to_preset()`. When adding a field, do not add a saved key: keep run-time-only values by preserving the current value in `from_preset()`. If a saved key must change, update the contract test in the same PR.
3. **Regenerate derived docs after class changes.** Run `python tools/docs/generate_docs.py` and commit the diff under `doc/generated/`.

### Subagent-driven implementation (standing policy)

Implementation is split across subagents by the lead agent (user instruction, 2026-12-11). For read-only investigation, follow the "Using subagents" section in [AGENTS.md](../../AGENTS.md).

1. Split work into small changes that can be verified independently: one feature, or a group of files that do not depend on each other. Never let two subagents edit the same file at once.
2. The default model is `haiku`. Use `sonnet` only for a task that is very complex in this project; most work does not need it. Do not use `opus` in this project.
3. Make each request self-contained: target files, acceptance criteria, the verification commands to run, and the required output format and size limit.
4. The lead agent checks each returned result against the diff and the verification output before accepting it. Do not skip this check because the subagent reported success.
5. A subagent must not start another subagent (no nesting). Review-only AIs must not edit code.
6. A small task that takes only a few tool calls may be done directly by the lead agent. Do not split work when the cost of starting a subagent exceeds the work itself.

## Review and completion

The reviewer first fetches current remote and latest PR head, then compares the Issue acceptance criteria to the diff. Check omissions, unexpected files, standard violations, regressions, security/secrets, third-party licenses, bilingual docs, and insufficient tests. Findings cite file/location, impact, and evidence or reproduction. After fixes, review the same PR at its new head; do not reuse CI success from an older head.

Merge only after this review, never before it: once every finding on the latest head is resolved, confirm required CI and unresolved reviews on that head and run `python tools/completion/pr_safety.py <pr-number>`. Stop for conflict, unknown mergeability, failed required checks, unexpected diff, or repo/base/head mismatch. Merge only a safe completed PR, then update Issue and follow-ups. Begin the next cycle with another fetch.

## Context reduction

Follow [AI Context Reducer](https://github.com/tomiya7688/ai-context-reducer): manifest → task packet → relevant source only → stop condition. Entry docs map locations/responsibilities instead of duplicating specifications. Narrow with `rg --files` and `rg -n`, then consult primary Issue, code, tests, and diffs. A task packet is a temporary compact goal/scope/constraints/acceptance/source-link note, not a replacement for source of truth. Expand research only when new dependencies, contradictions, or test failures require it.
