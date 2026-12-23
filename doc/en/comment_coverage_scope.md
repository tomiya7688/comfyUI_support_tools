# JSON-like Comment Outs Scope and Coverage Check

[日本語](../コメント適用範囲.md) | [English](comment_coverage_scope.md)

## Summary

This document fixes the prerequisites for applying the JSON-like Comment Outs declaration-comment rule to all first-party code. It defines the target languages, paths, declaration kinds, and exclusions, and it counts compliance mechanically with `tools/quality/comment_coverage.py`. For now the check is report-only. Connecting it to the completion gate waits until the unapplied count reaches zero under the parent Issue (#323).

- Target: tracked Python files (`git ls-files '*.py'`), including tests.
- Target declarations: class, function, and method (including `async def`, nested functions, and `__init__`).
- Judgment: a `# {` ... `# }` block directly above the declaration (above any decorator) that contains the required items (責務, 処理, 引数, 戻り値; for classes 責務 and フィールド). The judgment is the same as QUA200 (`tools/quality/quality_gate.py`).
- Run: `python -m tools.quality.comment_coverage`. Later migration Issues can use `--path-prefix <dir>/ --list` to get counts and unapplied locations.

## 1. Target languages and paths

Tracked files were recounted on 2026-12-21.

| Language | Files | Handling |
| --- | --- | --- |
| Python (`.py`) | 581 | Target |
| Batch (`.bat`) | 4 | Out of scope (no declaration syntax) |

Python files by top-level directory:

| Directory | Files |
| --- | --- |
| `src/` | 227 |
| `scripts/` | 137 |
| `tests/` | 173 |
| `tools/` | 29 |
| `nuno/` | 10 |
| `.claude/` | 3 |
| root | 2 |

Note: the parent Issue recorded 277 files when it was written. The count has grown to 581 since then. The table above is the authoritative count at the start of work.

## 2. Exclusions

Paths matching these prefixes are out of scope. They are defined in `EXCLUDED_PREFIXES`.

| Prefix | Reason |
| --- | --- |
| `external/` | External checkouts. The project does not maintain comments there |
| `licenses/` | License original text |
| `doc/generated/` | Generated output |
| `vendor/`, `third_party/` | Third-party code. Not tracked today; reserved to keep future additions out of scope |
| `build/`, `dist/` | Build output. Ignored by `.gitignore`; reserved |

Paths that are not tracked by Git, such as `.venv/`, `ComfyUI/`, models and data (for example `*.safetensors`), `output/`, and `user_data/`, never appear in `git ls-files`, so they are excluded before the check runs.

## 3. Declaration kinds and judgment

| Kind | What is counted | Required items |
| --- | --- | --- |
| class | Every `class` statement | 責務, フィールド |
| method | `def` / `async def` directly in a class body | 責務, 処理, 引数, 戻り値 |
| function | All other `def` / `async def` (module level and nested) | 責務, 処理, 引数, 戻り値 |

`処理` is not required for classes (the standard says "when the class has main behavior"). The checker does not judge the content or order of `処理`.

## 4. Exceptions and edge cases

| Case | Decision | Reason |
| --- | --- | --- |
| No arguments | Write `引数: []` explicitly. Omitting the key is unapplied | Lets the checker confirm the required item mechanically |
| No return value | Write `戻り値: []` explicitly. Omitting the key is unapplied | Same reason (the standard allows `戻り値: []` to be written explicitly) |
| Constructor (`__init__`) | Judged as a method like any other | Special-casing would add exceptions |
| Abstract / interface-like (`@abstractmethod`, Protocol methods) | Judged as methods like any other | Keeps the contract responsibility visible |
| Decorator / attribute | The comment goes above the first decorator. A comment placed between a decorator and `def` is unapplied | Same position rule as QUA200. Matches the standard's TypeScript example (comment, attribute, declaration) |
| Nested functions and closures | Counted as functions | QUA200 walks all declarations with `ast.walk`, so the judgment stays aligned |
| `lambda` | Out of scope | It is an expression, not a declaration (class, function, or method) |
| Module docstring | Out of scope | Not a declaration. A docstring may be used alongside the rule |
| `def` inside a class body wrapped by `if` and similar | Counted as a function, not a method | A simple rule (direct class-body members only) is preferred. The effect on the counts is expected to be small |
| `@overload` and property getter / setter | Each `def` is judged separately | Each declaration can have a different responsibility |
| Syntax errors or files not readable as UTF-8 | Indeterminate. Counted separately and never treated as applied | Avoids silently passing unknown files (`--fail-on-unapplied` fails on them) |

## 5. Need for specification changes

The current JSON-like Comment Outs specification (the Japanese canonical version) and the repository standard are enough to settle every decision above. No change to the external specification is proposed. So no specification change needs to be synchronized between the Japanese canonical text and the English translation. The repository-specific decisions (above) are recorded in this document and in the Japanese version.

## 6. Coverage check

`tools/quality/comment_coverage.py` does the following:

- Lists the target files and collects declarations with the AST (files that cannot be judged are counted separately).
- Judges each declaration as applied or unapplied and shows the missing items.
- Prints counts per directory (declarations / applied / unapplied) and the following SUMMARY line.

```text
SUMMARY: files=<target files> declarations=<total declarations> applied=<applied> unapplied=<unapplied> indeterminate=<indeterminate files>
```

Main options:

- `--path-prefix PREFIX` (repeatable): narrows the target for each migration Issue.
- `--list`: prints each unapplied declaration.
- `--fail-on-unapplied`: exits with code 1 if there is at least one unapplied or indeterminate item.

Unit tests live in `tests/tools/quality/test_comment_coverage.py`. They check basic false-positive and false-negative cases (no comment, missing items, decorator position, classification as class / method / nested function, and syntax errors), and they confirm agreement with the QUA200 judgment.

### Counts (baseline on 2026-12-21)

| Item | Count |
| --- | --- |
| Target files | 581 |
| Total declarations | 4286 |
| Applied | 2449 |
| Unapplied | 1837 |
| Indeterminate files | 0 |

## 7. Enforcement plan and connection to the completion gate

1. This Issue: add the check as report-only. It is not connected to the completion gate. The existing QUA200 continues to apply to new and changed code as before.
2. Migration Issues (per package): run `python -m tools.quality.comment_coverage --path-prefix <dir>/ --list` to get the counts, and clear the unapplied items in that package.
3. Parent Issue (#323) completion: bring the total unapplied and indeterminate counts to zero.
4. Enable: add a `comment coverage` step (`python -m tools.quality.comment_coverage --fail-on-unapplied`) to `checks` in `tools/completion/completion_gate.py`, and add the same step to the required CI checks. Enable only after step 3. Enabling while unapplied items remain would fail every PR.

## 8. Open points

- The baseline counts are as of the execution date. They change as migration proceeds, so treat the numbers in this document as reference values.
- The method / function classification of `def` inside an `if`-wrapped class body affects only the counts. Revisit the rule if needed.
