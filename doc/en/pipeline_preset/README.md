# Post Process Pipeline processor registry, presets and staged execution (pure logic)

[日本語](../../pipeline_preset/README.md) | [English](#english)

## 日本語

The Japanese version is at [pipeline_preset/README.md](../../pipeline_preset/README.md).

---

## English

## Summary

As the second stage of Post Process Pipeline (Issue #245), this design defines pure logic that mixes standard and user-defined processors in one registry, saves and restores stage lists as JSON presets, selects a preset by generation, by function, or by default, and runs stages conditionally. The implementation is in `src/comfyui_support_tools/shared/post_process_pipeline_preset.py` (registry, presets and selection) and `src/comfyui_support_tools/shared/post_process_pipeline_run.py` (condition evaluation and stage execution). Validation of stage lists is done by the existing `post_process_pipeline_model.py`. File I/O, GUI and external execution are out of scope. The caller-supplied executor performs the actual processing; this feature takes its results and returns the stop reason and a per-stage report.

## Scope

| Scope | Status | Content |
| --- | --- | --- |
| Mixed processors | Implemented | Registry of standard and user-defined processors via `ProcessorEntry` and `build_registry` |
| Stage list validation | Implemented (existing model) | Rejects duplicate, unknown, unknown-reference and cyclic stages via `validate_pipeline` |
| Preset JSON save and restore | Implemented | `preset_to_json` and `preset_from_json` (format version 1) |
| Preset selection | Implemented | `resolve_preset` (generation > function > default) |
| Condition expressions and stage execution | Implemented | `parse_condition`, `evaluate_condition`, `run_pipeline` and the stop report |
| Preset storage location | Not done (awaiting decision) | The file location and storage unit are undecided. This feature has no file I/O |
| GUI selection and result display | Not done (awaiting real environment) | To be designed after checking in real environments such as ComfyUI and A1111 |
| Integration with #243 | Not done (later) | Connection to the #243 outputs will be done later |

## Mixed processors

Standard and user-defined processors are registered as the same `ProcessorEntry` and differ only in their origin (`origin`).

| Element | Responsibility |
| --- | --- |
| `ProcessorEntry(name, origin)` | Represents a processor name and origin (`standard` or `user`) as an immutable value. Rejects an empty name and an unsupported origin |
| `build_registry(entries)` | Builds a dictionary from processor name to `ProcessorEntry`. A name shared by a standard and a user processor is rejected as a duplicate name |

If two processors had the same name, it would be impossible to decide which one to run, so duplicates are rejected regardless of origin. The origin is not saved; it is determined from the registry at restore time.

## Preset JSON save and restore

`Preset(name, stages)` is the save unit: a validated stage list with a name. `make_preset(name, stages, registry)` validates the stage list with `validate_pipeline` before creating it.

The save format is as follows.

| Key | Content |
| --- | --- |
| `version` | Format version (currently 1). Any other value is rejected |
| `name` | Preset name |
| `stages` | Array of stages. Each item has `name`, `condition` and `depends_on` (array of stage names) |

- `preset_to_json` outputs with `ensure_ascii=False`, keys sorted, and indent 2, so the same preset always yields the same string.
- `preset_from_json` checks that the text is valid JSON, that the top level is an object, that the version matches, and that `stages` is an array. It then validates the stage list against the registry. A stage whose `depends_on` is not an array is rejected.
- On restore, a preset containing a processor name that is not in the registry is rejected by `validate_pipeline` as an unknown stage name.

## Selection order

`resolve_preset(bindings, presets, generation_id, function_name, default_name)` decides one preset name in this order.

1. If a `generation:<id>` binding exists, use it (per generation)
2. Otherwise use the `function:<name>` binding (per function)
3. If neither exists, use the default preset name (default)

Keys carry a prefix, so a generation identifier and a function name never collide. If the chosen name is not in the presets, the call raises `PipelineValidationError` instead of silently falling back to the default.

## Condition expressions

The `condition` of a stage is one of the following. `parse_condition` interprets it and rejects unknown forms.

| Condition | Form | Satisfied when |
| --- | --- | --- |
| Always | `always` | Always runs |
| Score | `score>=number`, `score<=number`, `score>number`, `score<number` | The current score compares true to the threshold. The number must be finite (nan and inf are rejected) |
| Tag present | `tag:NAME` | NAME is in the current tag set |
| Tag absent | `tag:!NAME` | NAME is not in the current tag set |
| Referenced stage | `ran:STAGE` | STAGE has run (`ran`) |

- When the score is not yet set, a score condition is treated as not satisfied.
- The target of `ran:STAGE` must be included in that stage's `depends_on`. Otherwise it is rejected before execution.
- A condition with an empty tag name or an empty stage name is rejected.

## Stage execution and stop report

`run_pipeline(stages, registry, executor, payload, initial_score, initial_tags)` runs the validated stage list in order. `executor(stage name, input)` is a callable that returns a `StageResult`; the actual processing happens inside it.

| Stage outcome | Meaning | Next |
| --- | --- | --- |
| `ran` | Ran successfully. The output becomes the next input, and the score and tags are reflected in the state | Continue |
| `skipped` | Condition not met, so the stage was skipped | Continue |
| `rejected` | `StageResult.rejected` is true. The rejected output is not passed on | Stop |
| `failed` | The executor raised an exception, or returned something other than `StageResult`. The exception is reported, not re-raised to the caller | Stop |
| `not_run` | Not run because execution stopped | - |

- All stage conditions are validated before execution, and a processor name missing from the registry is rejected.
- The report `PipelineRunReport` has `status` (`completed` or `stopped`), `stopped_by` (the stage that stopped the run; None when completed), `stop_reason` (a string containing the stage name and reason), `records` (per-stage origin, outcome and reason; stages after a stop are `not_run`) and `output` (the output of the last executed stage, or the output just before the stop).

## Verification

- `tests/test_post_process_pipeline_model.py`: stage list validation (duplicate, unknown, unknown reference, cycle)
- `tests/test_post_process_pipeline_run.py`: registry, preset save and restore, selection order, condition expressions, stage execution and stop report

These are unit tests of pure logic. Behavior in real environments such as ComfyUI and A1111 is not confirmed.

## Open items and pending decisions

| Item | Status | Reason |
| --- | --- | --- |
| Preset storage location | Awaiting decision | The file location and storage unit are undecided. This feature has no storage location |
| GUI selection and result display | Awaiting real environment | The screen behavior will be decided after checking in real environments such as ComfyUI and A1111. Not confirmed |
| Integration with #243 | Later | Connection with #243 will be a separate later task |
