# Structured Prompt Generator for Stable Diffusion

[日本語](../../llm/structured_prompt.md) | [English](#english)

## English

### Summary

Deterministically assembles and validates the structured prompt used by Stable Diffusion-style generation (positive and negative prompt strings, plus quality, character, composition, and style tags). This page covers **stage 1** of Issue #239: pure logic and unit tests. It does not include LLM calls, network access, or GPU use. The Japanese page is canonical.

### Stage 1 scope (implemented)

- Modules: `src/comfyui_support_tools/shared/structured_prompt_builder.py` (processing) and `src/comfyui_support_tools/shared/contracts/structured_prompt.py` (data contract).
- Tag normalization: trims whitespace, drops empty items, and removes case-insensitive duplicates while keeping the first spelling.
- Positive prompt assembly: joins categories in a fixed order (quality, character, composition, style) with ", ", and removes duplicates across categories. The same input always gives the same output.
- Negative prompt assembly: normalizes and joins negative tags.
- Output validation: checks required keys, types, tag count (up to 64 per category), and tag length (up to 100 characters) of structured output returned by an LLM or other source. An empty positive prompt is rejected. Unknown keys produce warnings only. The existing `PromptValidationResult` is reused.
- Conversion: turns validated output into a `StructuredPrompt`. Invalid output raises `ValueError` with the reason.

### Later stages (not covered here)

- Calls through the shared LLM Capability and use of per-purpose model profiles (switching between Built-in and Ollama).
- Respecting the LLM-disabled setting, and retry/fallback on invalid output.
- Generation from natural language, and prompt correction or expansion (all of which use an LLM).
- Use of wildcard information.
- Connection to Random Image Generator, Img2img Creator, Character Generator, Landscape Generator, and LoRA Generator.

### Design notes

- Purpose-specific processing, such as excluding person-related terms, belongs to the later prompt-purpose processing layer. The stage 1 builder only normalizes input tags and does not transform them.
- Generators do not depend on the LLM backend directly. They receive a `StructuredPrompt` through structured output validation and conversion.
