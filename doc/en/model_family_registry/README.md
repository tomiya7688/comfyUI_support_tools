# Model Family Signature Rules and Registry (pure logic)

[日本語](../../model_family_registry/README.md)

## Summary

As the first stage of Issue #443 (Model Family Evidence Registry), this provides pure logic that represents tensor-name and shape signatures as registered, versioned data, and determines a family only from a given `tensor name -> shape` mapping. It does not read files, safetensors, or torch, and it does not change the existing judgement function (`shared/tensor_model_signals.py`). Migrating existing call sites is left to later stages.

## Background

`shared/tensor_model_signals.py` writes the tensor names and shapes of SD1.5 / SDXL / FLUX / Anima directly into judgement functions. Each new family or variant requires editing conditional branches and fixed values in the shared function. This stage separates the judgement material into versioned declarative data, and builds a base where a family can be added just by registering it.

## Relation to existing related implementation

- `shared/model_family_registry.py` (introduced in #522) provides the detector contract (`ModelFamilyDetector`), strength, provenance, and conflict resolution. Its input is `ModelEvidenceInput`, which includes the model kind, path, metadata, and tensor shapes.
- This stage's `shared/family_signature_rules.py` is a pure data layer below it, responsible only for matching tensor names and shapes. In a later stage, `SignatureRuleRegistry` is expected to be wrapped as one detector and registered in `model_family_registry`'s `ModelFamilyDetectorRegistry`.
- Neither changes the entry point or the result of the existing `classify_model`.

## Structure

| Element | Role |
| --- | --- |
| `SignatureClause` | A pair of a tensor-name regex (full match) and an expected shape (each dimension is a positive int or `ANY_DIM`) |
| `SignatureRule` | Immutable data with `rule_id`, `family`, `version`, clauses, applicable kinds (`kinds`), and a description |
| `match_rule(rule, shapes)` | Finds tensor names matching every clause and returns a `RuleMatch` (provenance) |
| `resolve_rule_matches(matches)` | Resolves the match list into one family result (`FamilyRuleResult`) |
| `SignatureRuleRegistry` | Keeps rules in registration order, and matches and resolves them per kind |

## Judgement rules

1. A rule matches only when all of its clauses hold. A clause holds when some tensor name satisfies both the regex and the shape.
2. If several tensor names match, the smallest name in ascending order is recorded, so the result is decided by the input alone.
3. A shape value that is not a list/tuple, is empty, contains a bool, or contains a dimension of 0 or less is not a match candidate.
4. Rules whose applicable kinds (`kinds`) do not include the kind are not matched. `kinds=None` applies to all kinds.
5. Resolution proceeds as follows.
   - No match gives `unknown`, a safe fallback for unregistered, converted, or quantized variants.
   - Two or more families give `unknown` as a conflict. The reason lists the conflicting rules.
   - A rule whose family is only `unknown` is a "recognized but unsupported" marker and gives `unknown`.
   - A single family is returned with the matched `rule_id`s and versions in the reason.

## Invariants and validation

- `SignatureClause` validates the regex and shape form at construction and raises `ValueError` if invalid.
- `SignatureRule` requires a non-empty `rule_id` and `family`, a `version` that is an int of 1 or more, and non-empty clauses. A rule with no clauses would match anything, so it is rejected.
- `SignatureRuleRegistry.register` rejects duplicate `rule_id`s.
- The input mapping is not modified. The same input always gives the same result.

## Extension (adding a new family)

A new family is added by creating a `SignatureRule` and calling `register`. No judgement function needs editing. The tests register a fixture family without editing the module and confirm that it judges independently of, and without conflicting with, the existing families.

## Not included in this stage

- Standard rules (SD1.5 / SDXL / FLUX / Anima signatures) are not registered. Defining standard rules that reproduce the existing judgement is done in a later stage, together with regression tests against the existing judgement.
- No real model files are read, and no safetensors parsing or torch use is included.
- No GPU or real-model verification was performed (not confirmed).

## Stage 2 (standard signature rules and regression against the existing judgement)

Stage 2 places the standard signature rules for SD1.5 / SDXL / FLUX / Anima as declarative data in `shared/family_standard_rules.py` (`build_standard_registry`). Regression tests use fixtures for positive, near-match negative, conflict, and unsupported variants, and check that the same family as `tensor_model_signals.tensor_family_signals` is returned. The existing judgement functions and call sites are not changed.

- SD family: the output dimensions 320 / 640 / 1280 of cross-attention (`attn2.to_k` / `to_v`) are split into one rule per dimension and paired with the input convolution (320 output channels). Context dimension 768 is SD1.5, and 2048 is SDXL.
- FLUX: the shape set of the image/text projections and the double-stream QKV. The Chroma-specific `distilled_guidance_layer` is registered as an `unknown` rule and conflicts with FLUX, so the result is `unknown`.
- Anima: the fixed backbone shapes paired with the LLM adapter shape. Without the LLM adapter nothing matches, so the result is `unknown`.

Judgement rule (complete prefix check):

- Standard rules are matched per key prefix (`model.diffusion_model.`, `diffusion_model.`, `unet.`, `net.`, `transformer.`, or empty): all clauses must be aligned to the same prefix. If clauses were matched independently regardless of prefix, a layout that mixes prefixes (for example, img_in and txt_in with different prefixes) would match. This rule applies to the SD family (input convolution and cross-attention), FLUX, Chroma, and Anima.
- The prefix candidates are the same set used by the existing judgement (`tensor_model_signals`). A rule matches only if all clauses are satisfied under one prefix.
- The rule_id does not change with the prefix, so the number of standard rules stays at 9. Prefixes are expanded at match time.
- An Anima backbone without the LLM adapter (its backbone shapes match under the same prefix, and no adapter shape exists) is added to the matches as evidence of `unsupported-anima-backbone-without-adapter` (family `unknown`). When it coexists with a complete FLUX signature, it conflicts and the result is `unknown`. This matches the existing judgement, which emits `unknown` for a backbone under the same prefix.
- Unsupported SD cross-attention evidence (`unet-cross-attn-unsupported`) also matches only when it aligns with an input convolution under the same prefix.
- When a registered `SignatureRule` matches and one of its clauses (a tensor-name regex plus expected shape) accepts an unsupported tensor, that tensor is removed from the unsupported evidence. This lets a new family (for example, SD2 with a 1024 context dimension) be supported by registered data alone. Anima backbone evidence follows the same rule. Unsupported evidence that no registered rule covers remains, so the mixed supported/unsupported conflict (768 supported with 1024 unsupported) still resolves to `unknown`.

Differences from the existing judgement that one clause cannot express in this stage are as follows.

- The input convolution channel count is matched as any value, not the existing set {4, 8, 9}, because one clause cannot express a set. So a near-match that differs only in channel count may still be `sd1.5` / `sdxl` with the standard rules alone (not yet migrated).
- The Chroma distilled guidance check is limited to a 2-D `.weight`. The existing judgement checks any key with that prefix.
- The LoRA pair judgement (`lora_down` / `lora_A`) is not migrated. The reason text also differs from the existing text.

## Remaining work (migration steps)

1. The standard rules were created in stage 2. Narrow the differences above (the channel set and the LoRA pair judgement) with standard data, and then move the call sites of the existing judgement.
2. Wrap `SignatureRuleRegistry` as a detector of `model_family_registry`, register it from `classify_model` in `model_identity.py`, and use it. Keep the judgement wording and resolution order as they are.
3. Remove the fixed values and conditional branches in `tensor_model_signals.py` step by step, once all call sites have moved.
4. Add quantized or converted variants, architecture versions, adapter target modules, and text-encoder compatibility in order, as new `SignatureRule` data.
5. Require fixtures for each family: positive, near-match negative, ambiguous, and conflict.

## Tests

- `tests/test_family_signature_rules.py`: validation at construction of clauses and rules, positive, near-match negative, and ambiguous matching, unsupported-variant to unknown, conflict to unknown, kind applicability, rejection of duplicate `rule_id`s, and registering a new fixture family.
- `tests/test_family_standard_rules.py` (stage 2): regression against the existing judgement (`tensor_family_signals`) for positive, near-match, conflict, and unsupported cases of SD1.5 / SDXL / FLUX / Chroma / Anima, plus mixed prefixes and an unsupported Anima backbone coexisting with a complete FLUX signature; uniqueness of the standard rules; adding a new fixture family.
