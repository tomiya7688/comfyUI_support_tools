# ComfyUI JSON Workflow Preset Library

[日本語](../../comfyui_support/workflow_preset_library.md) | [Practical Workflow Preset Design](presets.md) | [Documentation index](../../README.md)

The Japanese version is canonical. If the two differ, the Japanese version takes precedence.

## Summary

- Purpose: Let users define, validate, and search standard presets in JSON, so that from a purpose (for example, character production) they can see which ComfyUI nodes and required parameters are needed.
- Status: Stage 1 (data types, JSON loading and validation, purpose search) is implemented. ComfyUI execution and GUI are not implemented.
- Last reviewed: 2026-12-21
- Parent page: [Practical Workflow Preset Design](presets.md)
- Related: Issue #267
- Implementation: `src/comfyui_support_tools/shared/workflow_preset_library.py`, bundled data `presets/workflow_presets/standard_presets.json`

## Background and scope

- Problem: Users must look up which workflow to use and what to specify each time. If preset definitions can be checked mechanically, missing fields and duplicate ids are found early.
- Stage 1 scope:
  - Preset data type (id, purpose, required nodes, required parameters)
  - Loading and validation from JSON (missing required fields, duplicate ids)
  - Search by purpose
  - One bundled standard preset (minimum)
- Out of scope:
  - Connecting to ComfyUI, running workflows, fetching results
  - Display or selection in the GUI
  - Adding more standard presets (decided case by case under [Practical Workflow Preset Design](presets.md))

## Data format

The top level of the JSON is an object with a `presets` array. Each entry has the following fields.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | string | yes | Identifier unique within the presets. Empty string is not allowed |
| `purpose` | string | yes | Description of the purpose. Used for search. Empty string is not allowed |
| `required_nodes` | array of strings | yes | List of ComfyUI node types needed |
| `required_parameters` | array of strings | yes | List of parameter names the user must specify |

Example (the bundled standard preset):

```json
{
  "presets": [
    {
      "id": "character-txt2img-basic",
      "purpose": "キャラクター制作",
      "required_nodes": ["CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"],
      "required_parameters": ["checkpoint", "positive_prompt", "seed"]
    }
  ]
}
```

## Validation rules

| Violation | Result |
| --- | --- |
| Top level is not an object with a `presets` array | `WorkflowPresetError` |
| An entry lacks a required field | `WorkflowPresetError` (includes the missing field name) |
| `id` is duplicated | `WorkflowPresetError` (includes the duplicated id) |
| `id` / `purpose` is empty or not a string | `WorkflowPresetError` |
| `required_nodes` / `required_parameters` is not an array, or contains an empty string | `WorkflowPresetError` |
| Not readable as JSON, or the file does not exist | `WorkflowPresetError` |

An empty `presets` array is valid and returns an empty list.

## Public API

- `WorkflowPreset`: One preset definition (immutable). Validates its fields on creation.
- `WorkflowPresetError`: Exception for loading and validation failures (derives from `ValueError`).
- `parse_workflow_presets(data)`: Validates loaded data and returns a list of presets.
- `load_workflow_presets(path)`: Reads a JSON file and returns the validated list.
- `find_presets_by_purpose(presets, purpose)`: Partial match on purpose (case-insensitive). An empty keyword returns all presets.
- `BUNDLED_PRESET_PATH`: Path to the bundled standard preset JSON.

## Tests

`tests/test_workflow_preset_library.py` checks the following.

- Conversion of a valid list, acceptance of an empty list
- Detection of missing required fields, duplicate ids, empty fields, non-array fields, and an invalid top-level structure
- Detection of invalid JSON and a missing file
- Loading of the bundled standard preset
- Purpose search (partial match, case-insensitive, no match, empty keyword)

## Future stages (not implemented)

- Checking required nodes against an actual workflow JSON
- Running on ComfyUI and fetching results
- Adding standard presets (individually, only those meeting the adoption criteria)
