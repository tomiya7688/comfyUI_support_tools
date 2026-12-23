# Context Optimizer Foundation

## Summary
- Purpose: Give Codex a minimal, task-specific context built from Issues, diffs, search results, and related files, instead of reading the whole repository every time.
- Status: Foundation (Issue #43) is implemented. As stage 1, pure context-budget and reduction-plan logic is added. Repository Map, Task Router, Symbol Slice, and Telemetry are left to later Issues (#44, #46, #34, #49, #53).
- Last checked: 2026-12-23
- Related: [Workflow](../ワークフロー/workflow.md), Issue #43, `tools/context/`, `tools/context/context_config.py`

Note: the Japanese page [context_optimizer.md](../context_optimizer.md) is canonical. If the two disagree, Japanese wins.

## Components
| Element | File | Role |
| --- | --- | --- |
| Config | `tools/context/context_config.py` | Reads per-optimization ON/OFF flags and limits. |
| Task packet | `tools/context/task_packet.py` | Writes a compact Issue summary to `.codex/tasks/<number>/task.json`. |
| Repository map | `tools/context/repo_map.py` | Writes Python imports and symbols to `.codex/repo_map.json`. |
| Diff context | `tools/context/diff_context.py` | Summarizes changed files, symbols, and a short patch excerpt. |
| Issue selection | `tools/context/select_task.py` | Picks one Issue by priority. |
| Context budget and reduction plan | `tools/context/context_budget.py` | Pure logic that validates item-count and size limits and decides which candidates to keep or drop when over budget (stage 1). |

## Stage 1: Context budget and reduction plan
- Purpose: Put limits on the item count and estimated size of the initial context, and make the reduction policy fixed when the limits are exceeded.
- Types: `ContextItem` (key, units, priority, required), `ContextBudget` (max_items, max_units), `ReductionPlan` (keep, drop, kept_units, over_budget).
- `validate_budget` rejects limits that are not integers of at least 1. `validate_items` rejects empty or duplicate keys, negative units, and wrong types (ValueError).
- Policy of `plan_reduction`:
  1. Required candidates (`required: true`) are always kept, even when they exceed the budget. In that case it returns `over_budget: true`.
  2. Optional candidates are ordered by priority, highest first (ties keep input order). Only candidates that fit both the item count and the total size are kept. A candidate that does not fit is skipped, and the next one is tried.
  3. `keep` and `drop` are returned in input order. When every candidate fits, `drop` is empty.
- The input is not modified. The logic reads no files, starts no external tools, and performs no I/O.
- Out of scope (later stages): real file scanning, connection to the Repository Map, log compression (#49), Telemetry (#53), loading the budget from the config file, and wiring into each tool.
- Test: `PYTHONPATH=src python -m unittest tests.tools.context.test_context_budget -q`.

## Flow
1. `context_config.load_config` reads `.codex/context_config.json`. If it is missing, all defaults apply (every optimization ON).
2. `resolve_output_path` keeps outputs under `.codex/`. Absolute paths, `..`, and drive letters are rejected.
3. Tools read only local files and Git diffs and write under `.codex/`. Nothing is sent externally; the only network call is the existing GitHub Issue fetch in `select_task.py` and `task_packet.py`.

## Config example
Optional `.codex/context_config.json` (values shown are the defaults):

```json
{
  "task_packet": true,
  "repo_map": true,
  "diff_context": true,
  "select_task": true,
  "max_patch_lines": 80
}
```

- Unknown keys, wrong types, and `max_patch_lines` below 1 are configuration errors (exit code 1).
- Check: `python tools/context/context_config.py` prints the effective config as JSON.

## Git
- The whole `.codex/` directory is in `.gitignore`; generated files and config are never committed.

## Tests
- `python -m unittest discover -s tests/tools/context -t . -p "test_*.py"`
- Covers defaults, partial overrides, invalid input, and output-path escape prevention (`tests/tools/context/test_context_config.py`).

## Limits and open items
- The initial-context item limit, Task Router, and Telemetry are not implemented yet (later Issues).
- Tools do not yet read the ON/OFF flags; wiring them into each tool is a later step.
