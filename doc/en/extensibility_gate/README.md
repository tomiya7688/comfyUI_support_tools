# Extensibility Quality Gate (Stage 1: Pure Check Logic)

[日本語](../../extensibility_gate/README.md) | [English](README.md)

## Summary

As **stage 1** of Issue #445 (Extensibility & Integration Quality Gate), this adds a pure check module that detects extensibility-breaking forbidden patterns **as data**.
The check lives in `tools/architecture/extensibility_check.py` and follows the same approach as the existing `app_boundary_check.py` (violation list, baseline, failure list).
Stage 1 does **not** connect to the completion gate or CI. It does not change existing code; existing violations are only recorded in a baseline with reasons. CI wiring is remaining work.

## Purpose

Beyond "does it run", the goal is a mechanical way to confirm that the next backend, model, action, evaluator, or parameter can be added without changing existing core code, or with only a minimal composition-root change.
The target forbidden patterns from Issue #445 are:

- Central fixed lists (a registry in name only, where each addition edits a central list/dict/tuple)
- Central string branching (each extension adds if/elif branches)
- Mixing external processing into the UI layer (subprocess, network, or file mutation directly in `scripts/tabs`)
- Oversized responsibilities (new responsibilities added to files or classes past the size trigger)

## Detection rules

| Rule ID | Content | Default threshold / scope |
| --- | --- | --- |
| XQG000 | Cannot be checked because of a syntax error | All `.py` files |
| XQG101 | String elements listed in a module-level fixed collection (dict, list, tuple, set, frozenset) | 6 or more strings |
| XQG102 | if/elif branches built from string equality (`==` and `in`) | 3 or more arms |
| XQG201 | Direct external calls in `scripts/tabs/` | `subprocess.*`, `requests.*`, `urllib.request.*`, `shutil.*`, `os.system/popen/remove/unlink/rename`, and `httpx` HTTP operations |
| XQG301 | File responsibility audit trigger | More than 1000 lines |
| XQG302 | Class responsibility audit trigger | More than 500 lines |

The thresholds are constants in `tools/architecture/extensibility_check.py`.
XQG301 and XQG302 are not immediate violations; they are triggers for split review, following the 1000-line audit policy in the coding standards.

## Report structure

- Each violation is a `Finding` (`path`, `line`, `rule`, `message`).
- `build_report` returns a dictionary with `ok`, `finding_count`, `counts_by_rule`, `findings`, and `errors`.
- Standard output uses the form `[rule] path:line: message`. With `--json`, the report above is printed as JSON.

## Baseline mechanism

The baseline is `tools/architecture/extensibility_baseline.json`. For each `(path, rule)` it records:

- `max_count`: the number of violations allowed (the current count)
- `reason`: the reason (an empty reason fails). It names the owner Issue for existing debt

The judgement is:

- Detected count above `max_count` → fail (new violation)
- Allowance with an empty reason → fail
- Detected count below `max_count` → fail (the baseline must be lowered)

The stage 1 baseline records the 47 existing findings in 32 groups. Existing violations are not fixed in bulk; only new violations and increases are blocked.
Items without an assigned owner are marked "unassigned (to be assigned in a later stage)". Assigning owner Issues to all existing debt, which Issue #445 asks for, is remaining work.

## How to run

```bash
/usr/bin/python3.12 tools/architecture/extensibility_check.py
/usr/bin/python3.12 tools/architecture/extensibility_check.py --json
```

The exit code is 0 on pass and 1 on failure (new violations or an inconsistent baseline).

## Stage 1 scope and remaining work

Implemented in stage 1:

- Pure check logic (`scan_source`, `compare_baseline`, `build_report`)
- The report structure and the baseline mechanism
- Unit tests (`tests/tools/architecture/test_extensibility_check.py`, using small fixtures in a temporary directory)
- Baseline records of existing violations, with reasons

Explicitly **not** done in stage 1 (remaining work):

- Connection to `completion_gate.py` and CI (the CI wiring of Issue #445; to be added the same way as `app_boundary_check.py`)
- Diff-based checks (judging, per changed line, new responsibilities added to a touched mega-module; currently only whole-file size is checked)
- A fake-extension test that shows extension without changing core code (an Acceptance item)
- Detection of EXT006 (domain constants mixed into core), EXT009 (settings schema connection), and EXT010 (re-implementation of shared runtime)
- Assigning owner Issues to unassigned existing violations

## Known limitations

- Detection is name-based. A call imported under an alias, such as `from subprocess import run`, is not detected by XQG201.
- XQG101 looks only at module level. Fixed collections inside classes are out of scope.
- XQG102 counts only string comparisons. `match` statements and numeric or enum branches are out of scope.
- The scan covers only `scripts/` (the same default scope as `app_boundary_check.py`).
- The size check looks only at overall size. Whether responsibilities are mixed is judged by human review.

## Stage 2: Diff evaluation (pure logic)

Stage 2 adds pure logic that applies the whole-tree findings to the **lines added in a diff**. The logic lives in `tools/architecture/extensibility_diff.py`. It does not run git, rewrite files, or connect to CI.

Implemented in stage 2:

- `parse_added_lines`: extracts, for each target path, the added line numbers (line numbers in the new file) from the full unified diff text. Deleted lines do not advance the line number, and content inside a hunk that looks like `+++` is not treated as a header.
- `evaluate_diff`: splits findings into two groups.
  - Blocking: XQG101, XQG102, and XQG201 are blocking only when detected on an added line. XQG000 is blocking when the file is touched.
  - Audit required: XQG301 is listed when at least one line is added to the file. It does not fail the check.
- `build_diff_report`: summarizes the blocking count, the counts per rule, and the audit-required items. `ok` is true only when nothing is blocking.
- Unit tests in `tests/tools/architecture/test_extensibility_diff.py` (the diff text is a string fixture).

Policy:

- A diff that does not change the line of an existing violation is not blocked. The check uses a match with added lines, not the baseline counts.
- Findings in files the diff does not touch are neither blocking nor audit items.

Out of scope for stage 2 (remaining work):

- Obtaining `git diff` and wiring it into the CLI, and connecting to `completion_gate.py` and CI.
- The diff check for XQG302 (class size). `Finding` has no class end line, so a check that carries end lines is needed.
- Detection of EXT006, EXT009, and EXT010, assigning owner Issues, and tests with a fake extension.

Known limitations (stage 2):

- A violation is reported at the start line of the detection. Adding one item to a multi-line fixed list does not make the start line an added line, so XQG101 does not block.
- XQG301 covers the whole file once any line in it is touched. The size of the addition is not considered.

## Related

- [Coding Standards](../../coding-standards.md) (the canonical source for extensibility rules EXT001–EXT010)
- [UPD + Part Swap Standard Architecture](../../architecture/upd_standard.en.md)
- [Architecture checks](../../../tools/architecture/README.md) (existing checks using the same approach)
- Issue #445 (Extensibility & Integration Quality Gate)
