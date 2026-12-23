# Prompt syntax parser and expansion (pure logic)

[日本語](../../prompt_syntax/parser.md)

## Summary

This is pure logic that parses a Prompt string into internal nodes and expands it into a string, taking a choice function for randomness and a wildcard resolution function. It has no dependency on external files, default randomness, UI, or generation. The implementation is in `shared/prompt_syntax/` (`nodes.py`, `parser.py`, `expander.py`). The parent page is [Prompt syntax parser migration](README.md).

## Internal nodes (nodes.py)

| Node | Meaning | Example |
| --- | --- | --- |
| `Literal` | A string output as is | `1girl, smile` |
| `Choice` | A list of alternatives (each alternative is a node sequence) | `{red\|blue}`, `{a\|}` (includes an empty alternative) |
| `WildcardReference` | A wildcard reference (name) | `__pose__` |
| `LoraTag` | A LoRA tag enclosed in angle brackets (contents are a node sequence) | `<lora:detail:0.7>` |
| `ParsedPrompt` | The root node sequence of a parse result | Return value of the parse function |

All are `frozen` dataclasses and cannot be modified.

## Parsing rules (parser.py)

1. From `{` to the matching `}` is one choice, split by `|`. Nested choices are parsed up to their inner `}`.
2. `__name__` is a reference. After trimming surrounding whitespace, the name is not a reference if it is empty or contains `{ } | < >` or a newline.
3. A tag starting with `<lora:` and closed by `>` is a LoRA tag. Inside it, `__` is not a reference. Inner `{}` is parsed as a choice.
4. An unclosed `__` or `<lora:` is kept as ordinary text (the same handling as the legacy replacement).
5. A top-level `}` without an opener, an unclosed `{`, and an empty `{}` are `PromptSyntaxError`.

## Syntax errors (nodes.py)

`PromptSyntaxError` inherits from `ValueError` and has:

| Field | Meaning |
| --- | --- |
| `position` | Character position of the error (0-based) |
| `line` | Line of the error (1-based) |
| `column` | Column of the error (1-based) |

Example message: `閉じ } がありません（2行1列）` (`Closing } is missing (line 2, column 1)`). Only the first error is reported.

## Expansion rules (expander.py)

Expansion proceeds once from left to right.

1. For each choice in order of appearance, `choose_index(count)` picks one; only the picked alternative is expanded. The outer choice is decided first.
2. A wildcard reference parses the text returned by `resolve_wildcard(name)` and expands it in place. References in that text follow the same rules, and nesting is limited to depth 50.
3. A LoRA tag keeps its `<` and `>`, and only the choices inside it are expanded. Wildcards inside are not expanded.
4. If `choose_index` returns something other than an integer from 0 up to (not including) the count, a `ValueError` is raised.
5. The default choice function is `random.randrange`. Tests pass a first-choice, last-choice, or seeded random function.

## Differences from the legacy replacement

- The legacy `expand_prompt_text` (`applications/wildcard_prompt_resolution`) is not changed.
- Nested choices differ from the legacy method, which expands the inner choice first and splits the outer one by `|`. Here the outer choice is decided first: `{x|{a|b}}` gives `x` with probability 1/2 and `a` and `b` with 1/4 each. In the legacy method, inner `|` characters mix into the outer candidates, so this difference is an intended change.
- The legacy code kept `{}` and a stray `}` as text. This parser reports them as syntax errors.
- Wildcards inside a LoRA tag are not expanded (the legacy code also protected them).
- The legacy caller `wildcard_data_messenger` handled recursive expansion and the depth limit of 50. This parser has the same limit on the expansion side.

## Tests

`tests/test_prompt_syntax.py` checks the following.

- An input with plain tags, choices, wildcards, and LoRA expands to the same string as the legacy code when the first choice is picked.
- Error positions (position, line, column) are detected, including an unclosed `{`, a stray `}`, and an empty `{}`.
- Nested choices, choices inside LoRA, recursive wildcards, the nesting limit, and out-of-range choices are checked.
- A seeded random function gives the same result, and a parsed input and a string input give the same result.

## Related

- Parent page: [Prompt syntax parser migration](README.md)
- Implementation: `src/comfyui_support_tools/shared/prompt_syntax/`
- Tests: `tests/test_prompt_syntax.py`
