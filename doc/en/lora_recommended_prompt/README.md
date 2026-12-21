# LoRA Recommended Prompt Append (pure logic, phase 1)

[日本語](../../lora_recommended_prompt/README.md)

## Summary

This provides a deterministic pure function that appends the recommended trigger words of a LoRA, called through a wildcard, to an existing prompt without duplicates (Issue #240, phase 1). The input is the existing prompt string and immutable recommendation data; the output is the appended prompt and the terms actually added. GUI, file I/O, and changes to the existing wildcard parser are out of scope.

## Scope

| Item | Handling in this phase |
| --- | --- |
| Immutable recommended trigger data type (`LoraRecommendedPrompt`) | Implemented (`shared/lora_recommended_prompt.py`) |
| Duplicate-free append (`append_recommended_prompt`) | Implemented |
| Tag normalization (`normalize_tag`) | Implemented |
| Existing wildcard parser code | Not changed |
| Connecting the source of trigger words (LoRA-side data) | Later phase |
| GUI, Application wiring, I/O | Later phase (out of scope here) |

## Types

- `LoraRecommendedPrompt`: immutable data with `lora_name` (identifier) and `trigger_words` (tuple in listed order).
- `PromptAppendResult`: immutable data with `prompt` (full prompt after append) and `added_terms` (ordered tuple of terms actually added).

## Append rules

1. Split the existing prompt by commas and normalize each tag to build a set of comparison keys.
2. Process the recommended words in listed order. Strip surrounding whitespace and ignore empty words.
3. Do not add a word whose normalized key matches an existing tag or an earlier word in the same recommendation.
4. Normalization lowercases, treats `_` and spaces as equal, and removes surrounding wrap characters (`()[]{}`) and a trailing weight suffix (such as `:1.2`).
5. A recommended word containing a comma raises `ValueError`, so that tag separators are not broken.
6. When nothing is added, the input prompt is returned unchanged.
7. When terms are added, trailing whitespace and commas of the existing prompt are removed and the terms are joined with `, `. If the existing prompt is empty, only the recommended terms are joined.

## Determinism and side effects

- The same input always returns the same result. No random numbers, clocks, or external state are used.
- Arguments are not modified. Invalid types raise `TypeError`.

## Tests

`tests/test_lora_recommended_prompt.py` verifies:

- Words duplicating existing tags are not added (including weighted tags and notation variants).
- An empty or blank recommendation leaves the input unchanged.
- Duplicates within the recommendation are added once.
- Handling of an empty existing prompt and trailing separators.
- The same input gives the same result.
- Comma-containing words, invalid types, and assignment to immutable data are rejected.

## Later phases

- Retrieving LoRA-side recommended trigger data and connecting it to wildcard resolution results.
- A UI to review resolution results and Application wiring.
