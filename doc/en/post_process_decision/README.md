# Post-process next-step decision (#247, pure logic)

[日本語](../../post_process_decision/README.md)

## Summary

This is the design for pure logic that decides the next step (`PostProcessDecision`) from verdicts (accept, local repair, parameter adjustment, backend switch, regeneration, and so on), the search budget, and the candidate history. It covers the Decide stage of Evaluate → Decide → Repair/Retry/Fallback → Re-evaluate. The implementation is `src/comfyui_support_tools/shared/post_process_decision.py` (next-step decision), `compute_budget.py` (search budget), and `candidate_history.py` (candidate lineage). It does not run generation, evaluation, or backend operations; it returns the intended action as a payload. The generation side (Commander / Processing) executes it. If an acceptable candidate (keep / warn) exists, the highest score is selected. Otherwise the next step is decided from the highest-scoring candidate that requests an action. The logic stops when the budget is exceeded, the score stalls, or the same failure repeats.

## Scope

| Scope | Content |
| --- | --- |
| Implemented (stage 2, pure logic) | `decide_next_step`, `CandidateFinding`, `StopPolicy`, `PostProcessDecision`, `ComputeBudget`, `BudgetUsage`, `budget_for_mode`, `exhausted_limit`, `CandidateRecord`, `CandidateHistory` (append, outcome update, lineage, JSON conversion) |
| Not implemented / not reached | See "Open items and pending decisions" below |

## Relation to existing parts

| Item | Owner |
| --- | --- |
| Candidate scoring (score) | Existing evaluation. This feature receives the score and does not score candidates |
| Decision constants (`ACCEPTABLE_DECISIONS` = keep / warn, `REGENERATE_DECISIONS` = reject / retry / reroll) and `CandidateVerdict` | Reused from the existing definitions in `regen_decision.py` |
| Next-step decision, stop check, budget check | This feature (`post_process_decision.py`, `compute_budget.py`) |
| Candidate lineage and JSON storage format | This feature (`candidate_history.py`). Reading and writing files is the Application's responsibility |

## Order of decisions

`decide_next_step` decides in this order.

1. Input validation: an empty `findings`, duplicate candidate IDs, or an invalid type raises `ValueError`.
2. Accept: if a keep / warn candidate exists, the highest score is chosen (ties go to the earlier input). Returns `action = keep`.
3. Primary candidate: among the verdicts that request an action (regeneration, local repair, parameter adjustment, backend switch, budget escalation, human review), take the highest score. If none, stop (`none`).
4. Human review: if the primary candidate is `manual_review`, return `manual_review`. This is checked before the stall, repeat, and budget checks.
5. Stall check: if the score stalls, stop (`none`).
6. Repeat check: if the same failure repeats, stop (`none`).
7. Action choice (table below).
8. Budget escalation (`escalate_budget`) skips the budget-exhaustion check and returns the next mode's budget as `next_budget`.
9. Budget-exhaustion check: if an action that generates candidates has hit its limit, stop (`none`).
10. Otherwise return the action with its payload (`target_region`, `parameter_delta`, or `preferred_backend`).

The action chosen from the primary candidate's verdict:

| Primary verdict | Action | When the payload is missing |
| --- | --- | --- |
| `local_repair` | `local_repair` (`target_region`) | Switch to `reroll` |
| `parameter_adjust` | `parameter_adjust` (`parameter_delta`) | Switch to `reroll` |
| `switch_backend` | `switch_backend` (`preferred_backend`) | Switch to `reroll` |
| `escalate_budget` | `escalate_budget` (budget of the next mode) | `none` if already at the largest mode (overnight) |
| `reject` / `retry` / `reroll` | `reroll` | - |
| Other (no action requested) | `none` | - |

## Stop conditions

The default `StopPolicy` is `min_improvement` = 0.01, `stall_window` = 3, and `repeat_window` = 3.

| Condition | How it is checked | Result |
| --- | --- | --- |
| Score stall | Using the best score per attempt, the gap between the maximum of the last `stall_window` values and the value just before that window is below `min_improvement`. Not checked when the history has fewer than `stall_window + 1` entries | `none` |
| Same failure repeated | The failure reasons in the last `repeat_window` attempts are all identical. Not checked when the history has fewer than `repeat_window` entries | `none` |
| Budget exceeded | Elapsed time or cost has reached its limit, or for an action that generates candidates, the candidate count or the action-specific limit (regeneration, repair, backend switch) has been reached | `none` (the reason names the limit that was reached) |
| No action requested | No verdict requests an action | `none` |
| Largest mode reached | No mode above overnight | `none` |

## Search budget

### Default values per mode

| Mode | Candidates | Retries | Repairs | Backend switches |
| --- | --- | --- | --- | --- |
| fast | 1 | 0 | 0 | 0 |
| standard | 4 | 1 | 1 | 0 |
| quality | 8 | 2 | 3 | 1 |
| overnight | 32 | 8 | 12 | 3 |

- Elapsed time (`max_wall_time_seconds`) and cost (`max_cost`) default to unlimited (`None`).
- The escalation order is fast → standard → quality → overnight.
- Action-to-limit mapping: `reroll` and `parameter_adjust` use the retry limit, `local_repair` uses the repair limit, and `switch_backend` uses the backend-switch limit. Every action that generates candidates also checks the candidate-count limit.
- fast has a retry limit of 0, so when the primary candidate requests regeneration, the logic stops.
- The values above are reversible defaults and are not based on measurements in a real environment. Review them after real-environment checks.

### Usage

`BudgetUsage` holds the number of candidates, retries, repairs, and backend switches used, plus elapsed seconds and cost. All values are validated as non-negative.

## Candidate lineage and JSON storage

| Item | Content |
| --- | --- |
| `CandidateRecord` | Candidate ID, parent ID (None for a root), backend, seed, params (a copy), score (None if not yet evaluated), action, outcome (pending / selected / rejected), reason |
| `CandidateHistory` | Keeps records in registration order. Appending returns a new history and never rewrites existing records |
| Registration rules | Candidate IDs must be unique. A parent must already be registered |
| Outcome update | `mark` returns a new history with only the outcome and reason replaced |
| Lineage | `lineage` follows the parents and returns the candidate IDs from the root to the target |
| Storage format | `to_dict` returns a JSON-convertible dict `{"records": [...]}`. `from_dict` restores it through the same validation as normal registration |

## Verification

The existing tests are `tests/test_post_process_decision.py`, `tests/test_compute_budget.py`, and `tests/test_candidate_history.py`. This design document was written without running these tests or any real-environment check.

## Open items and pending decisions

1. Application-side integration of local repair: not reached. Connecting the Commander / Processing side that executes the `local_repair` payload is not implemented.
2. Destination of the existing failure filter: pending decision. It is not yet decided whether the existing failure filter moves into this decision or stays where it is.
3. Top-K: not implemented. Top-K candidate selection is outside this stage.
4. Real-environment check: not performed. Operation checks in environments such as ComfyUI and A1111 await a real environment. Review the budget defaults and stall threshold after real-environment measurements.

## Reasons for the design

- Decision, budget, and lineage are separated into pure functions and immutable value objects so they do not couple to generation or evaluation and can be tested without a real environment.
- The budget defaults and stop thresholds are set as reversible defaults.
