# Prompt Stability Guard (risk detection for unstable prompts)

[日本語](../../prompt_stability_guard/README.md)

## Summary

As the first stage of Prompt Stability Guard (Issue #383), this provides pure functions that detect "failure-prone elements" in a prompt string, along with the data types for the results. Each detected item carries its evidence. The result also returns adjustment proposals derived from the findings: removing duplicates, reducing excessive weights, proposing removal of contradictory tags, and review suggestions. This stage does not cover model inference, GUI, I/O, or rejecting output. Rejection is handled by mods under the user's policy and is not built into the app.

## Scope

| Item | Handling in this stage |
| --- | --- |
| Tag splitting, weights, and normalization of prompts | Implemented (`shared/prompt_stability_guard.py`) |
| Detection of duplicates, contradictions, excessive weights, character count, detail overload, composition conflict, and tag density | Implemented (common rules) |
| Evidence-backed findings (`RiskFinding`) and overall risk | Implemented |
| Adjustment proposals (`SuggestedAdjustment`) and applying adopted proposals | Implemented (pure functions) |
| SFW / NSFW specific thresholds and profiles | Later. This stage only records the content mode |
| LoRA conflicts (#288), model-family rewrites (#348/#350) | Out of scope (later) |
| Post-generation evaluation (#20), retry and local repair (#247/#24) | Out of scope (later) |
| Pre-generation preview GUI and manual override UI | Out of scope (later) |
| History (PromptFailureHistory), Fast/Standard/Quality/Overnight budgets | Out of scope (later) |
| Output or operation rejection, simple forbidden-word filters | Not covered (mod policy) |

## Public API

- `analyze_prompt_risk(prompt, content_mode)`: Analyzes a prompt and returns a `PromptRiskReport`. `content_mode` is `sfw` or `nsfw`.
- `build_adjusted_prompt(prompt, adjustments)`: Applies only the `SuggestedAdjustment` items the caller adopted and returns the adjusted string.
- `parse_prompt(prompt)`: Splits the prompt into tokens (`PromptToken`).

Data types (all immutable):

| Type | Contents |
| --- | --- |
| `PromptToken` | Position, original string (raw), body (core), normalized body (text), effective weight |
| `RiskFinding` | Rule identifier, category, severity (low/medium/high), description, list of evidence, target token positions |
| `SuggestedAdjustment` | Action (remove_duplicate / remove_contradiction_term / clamp_weight / review_tags), target positions, whether confirmation is required, description, replacement string |
| `PromptRiskReport` | Content mode, overall risk (low/medium/high/extreme), token count, list of findings, list of adjustment proposals |

## Tag splitting

- Splits on commas outside brackets (`(`, `[`, `{`). Empty elements are dropped.
- Each level of parentheses multiplies the weight by 1.1, and each level of square brackets multiplies it by 1/1.1.
- A trailing `:number` (for example `(smile:1.3)`) is an explicit weight and takes precedence.
- Normalization lowercases the text, replaces underscores with spaces, and collapses consecutive spaces.

## Detection rules

| rule_id | Category | Severity | Condition | Proposal |
| --- | --- | --- | --- | --- |
| `duplicate_tag` | redundancy | low | The same tag appears two or more times | Remove the second and later occurrences (no confirmation needed) |
| `contradictory_tags` | conflict | high | Both tags of a contradiction pair (such as standing/sitting) are present | Remove the side that appears later (confirmation required) |
| `excessive_weight` | weight | medium | Weight exceeds 1.5 | Reduce to 1.5 (confirmation required) |
| `too_many_characters` | composition | medium | Total character count exceeds 3 | Review (confirmation required) |
| `detail_overload` | density | medium | Three or more detail tags such as hands, face, full body, or background | Review (confirmation required) |
| `composition_conflict` | composition | medium | Two or more viewpoint or composition tags | Review (confirmation required) |
| `tag_density` | density | low | Tag count exceeds 40 | Review (confirmation required) |

- The overall risk is low when there are no findings, and otherwise takes the highest severity. It is extreme when there are two or more high findings.
- One tag never receives more than one proposal. A tag selected for duplicate removal is excluded from other proposals such as weight reduction.
- `review_tags` does not change the text. It is a proposal for the user to confirm.

## Applying adjustments

- `build_adjusted_prompt` applies only the proposals the caller adopted.
- Multiple adjustments on the same tag, out-of-range positions, unknown actions, and a missing replacement value raise `ValueError`.
- Tags without adjustments keep their original text. Tags are joined with `", "`.

## Determinism and side effects

- The same input always produces the same result. The result does not depend on random numbers or time.
- The input is not modified. There is no external I/O.

## Tests

- `tests/test_prompt_stability_guard.py`: tag splitting, weights, each detection rule, evidence, overall risk, avoidance of overlapping proposals, applying adopted proposals, and input errors.

## Later work

- Per-mode profiles and thresholds for SFW / NSFW, and model-family PromptPolicy (#348/#350).
- LoRA conflict integration with #288, post-generation evaluation #20, retry and local repair #247/#24.
- Pre-generation preview and manual override UI, history (PromptFailureHistory), and compute budgets.
