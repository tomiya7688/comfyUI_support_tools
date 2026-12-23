# Prompt syntax parser migration (parent page)

[日本語](../../prompt_syntax/README.md)

## Summary

This is the parent page for the plan to move Prompt processing from chained regex string replacement to an analyzable internal representation (a parser and internal nodes), in stages. The target is Issue [#4](https://github.com/tomiya7688/comfyUI_support_tools/issues/4). Stage 1 implements only pure logic with no external dependencies: internal nodes, the parser, expansion, and syntax error detection with positions. Existing callers (Random Image, Prompt generation, Brace/Wildcard Check, UI) are not replaced, and the legacy path remains.

- Details of the parser and expansion: [Prompt syntax parser and expansion (pure logic)](parser.md)

## Stages and scope

| Stage | Content | Status |
| --- | --- | --- |
| 1 | Internal nodes, parser (plain tags, `{a\|b}`, `__name__`, `<lora:...>`), expansion, and syntax errors with positions | This PR |
| 2 | Connect existing callers (Random Image / Prompt generation / Brace and Wildcard Check) to the new parser and compare in a compatibility mode | Later |
| 3 | Put the evaluation order of Negative Prompt, Additional wildcard, and Action wildcard into the internal representation | Later |
| 4 | Add future command, variable, and function syntax | Later |
| 5 | UI (showing error positions, integration with tag editing) | Later |

## Design policy

- Before replacing the legacy string replacement, confirm with pure-logic tests that the same input gives the same expansion result.
- Separate parsing (string to nodes) from expansion (nodes to string), and make parse results immutable (frozen).
- Keep randomness inside a choice function so that the same sequence of choices always gives the same result.
- Report syntax errors with line and column. An unclosed `__` or `<lora:` is kept as ordinary text, as in the legacy replacement.

## Out of scope (not done in stage 1)

- Replacing the existing `expand_prompt_text` (`applications/wildcard_prompt_resolution`) or its callers.
- UI, Job Queue, and changes to the settings storage format.
- Generation models, GPU, and processing that uses real models.
- Implementing command, variable, and function syntax (only node types are added later).

## Related

- Source Issue: [#4](https://github.com/tomiya7688/comfyUI_support_tools/issues/4)
- Tests: `tests/test_prompt_syntax.py`
