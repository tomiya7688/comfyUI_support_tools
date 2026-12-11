---
name: development-workflow
description: Drive one comfyUI_support_tools task from start to finish — design, implementation, evaluation, review, and merge safety — using the repository's one-cycle workflow. Use for any Issue, PR, or development request in this repository.
---

# Development workflow (design → implementation → evaluation)

This skill is the entry point. The canonical rules are in [the Japanese workflow](../../../doc/ワークフロー/ワークフロー.md) and [the English workflow](../../../doc/ワークフロー/workflow.md); this file only sets the order. Read the canonical file for each stage before doing that stage.

## Procedure

1. **Start.** Run `git fetch origin` before any decision. If it fails, report remote freshness as unverified. Check `git worktree list` and `git status`, preserve user changes, and inspect open PRs. Then pick one Issue (or the existing related PR). Read [AGENTS.md](../../../AGENTS.md) for routing. Record the acceptance criteria and exclusions.
2. **Design.** Write or update the feature design doc under `doc/` in the same change as the implementation. Include purpose, scope, structure, processing flow, tests, and open questions. Record lasting decisions in an ADR. Stop exploring once the evidence is enough to implement safely.
3. **Implement (subagent-driven).** Split the work into independently verifiable pieces and give each to a subagent: default model `haiku`; `sonnet` for design decisions, hard bugs, and cross-cutting checks; `opus` only for advanced judgment. Give each one a self-contained brief (files, acceptance criteria, verification commands, output limit). Never let two subagents edit the same file at once, and never nest subagents. The lead agent checks every result against the diff and verification output before accepting it. A few-tool-call task may be done directly. Work on a task branch, never on `main`/`master`. Read [the coding standards](../../../doc/コーディング規約.md) first. Change target code and matching tests, update Japanese and English docs together, and run the formatter for the changed files. Run `python tools/completion/completion_gate.py` before commit or PR. Stage explicit files only.
4. **Evaluate.** For each acceptance criterion, mark it met / not met / unverified with evidence. Run targeted tests and the gate, and judge by exit code. Run GUI, external API, GPU, or real-backend checks when they apply; list what could not run as unverified. Record the result as one file in `doc/評価/<YYYY-MM-DD>-<target>.md`. If the same failure repeats twice, find the root cause once, then return to design or implementation and evaluate again from the start.
5. **Commit and PR (every time, no waiting for instructions).** When evaluation passes and the gate exits 0: `git add` the named files only, commit on the task branch, push it, create or update the PR (Japanese body with Issue, changes, evaluation record link, unverified items). Report the commit hash, PR URL, CI result, and `pr_safety` result. Do not merge yet: step 6 (review) comes first.
6. **Review, then merge (every time).** Review the latest PR head against the acceptance criteria. After fixes, re-review the new head; do not reuse older CI. Once the review raises no open findings, confirm required CI and unresolved reviews on that head, and run `python tools/completion/pr_safety.py <pr-number>`. Then merge every time when required CI succeeded, `pr_safety` reports no stop items, and the diff has no unintended changes; otherwise report the failed item. Never force-push, delete branches, or write to `main`/`master`. After the merge, update the Issue and follow-ups.

## Rules that do not bend

- Never write implementation directly to `main`/`master`.
- Never report "complete" for an item marked unverified; list it.
- Keep Japanese and English docs in the same PR.
- Do not merge on failed checks, unknown mergeability, conflicts, or unexpected diffs.
- Do not force-push or delete branches without the user's confirmation.
