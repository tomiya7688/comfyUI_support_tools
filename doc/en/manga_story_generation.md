# Story generation from manga and sequential images

[日本語](../漫画ストーリー生成.md) | [English](#english)

## 日本語

The Japanese version is at [漫画ストーリー生成.md](../漫画ストーリー生成.md).

---

## English

### Summary

This design takes an ordered set of images (manga panels, consecutive still frames, or a series of related scenes) and produces a short story as JSON and Markdown. It runs as a new `image_story` step in the existing sequence foundation (`sequence_cli`), reusing the WD tagger for tags and the existing Ollama integration for text. It stays local and does not connect to paid external APIs. The output separates what can be read directly from the images from what is inferred. Anything that cannot be inferred is recorded as unresolved rather than asserted.

### Goals

- Read consecutive images in order and produce a short story with a beginning, development, and ending.
- Save a per-panel description, inferred characters, and scene changes in a form that is easy to edit later.
- Fit into existing sequence definitions so it runs without launching the GUI.

### Non-goals

- Generating or editing images (this belongs to the existing generation steps).
- Inventing missing panels or asserting content that is not visible.
- Reading speech bubbles (OCR) and automatic panel detection in the first stage; these are covered in stage 3.
- Identifying real people or asserting that two appearances are the same person.

### Inputs and outputs

Input is either a folder whose image order is used, or an explicit list of images in the sequence definition. An explicit order always wins. Without one, images are ordered by natural filename order (for example `001.png`, `002.png`).

| Field | Meaning |
| --- | --- |
| `images` | Array of image paths. Order is preserved. |
| `language` | Output language. Default `ja`. |
| `vision_model` | Ollama multimodal model for reading images. Chosen from the installed list. No default; required input. If not installed, the user downloads it explicitly (see below). |
| `text_model` | Ollama model used for story generation. Chosen from the list. May equal `vision_model`. |
| `api_url` | Ollama URL. Default `http://127.0.0.1:11434`. |
| `tags` | Optional. Enables WD tagger output. |
| `style` | Optional. Tone or length guidance (for example, short story, four panels, a beginning-development-turn-conclusion structure). |

The output is a JSON structure, also saved as a Markdown file:

```json
{
  "panels": [
    {
      "index": 1,
      "source": "001.png",
      "observed": ["outdoors", "two people"],
      "description": "Two people talk on a park bench.",
      "confidence": "high"
    }
  ],
  "characters": [
    {"label": "Person A", "appearance": "...", "appears_in": [1, 2], "identity": "unknown"}
  ],
  "story": "...",
  "unresolved": ["The relationship between the people in panel 3 cannot be determined from the image"],
  "model": {"vision": "...", "text": "..."}
}
```

- `observed` contains only elements read directly from the image.
- `description` and `story` may include inference, so `confidence` and `unresolved` show uncertainty.
- `identity` defaults to `unknown`. Real-person identification is not performed.

### Model selection and download

The user chooses and downloads models. The app never downloads a model on its own.

- List: `GET {api_url}/api/tags` lists installed models.
- Vision check: `POST {api_url}/api/show` checks capabilities. A model known not to accept images is not offered as `vision_model`. If the check cannot be made, a warning is shown, and a failure at run time is returned as an error.
- Download: only when the user presses "Download" in the list, or runs `models pull <name>` in the CLI, call `POST {api_url}/api/pull` with `stream: true`. Show progress, and allow cancelling by closing the connection.
- A model that is already installed is selected without downloading.
- If the size is not known before download, say so.
- Model names allow only letters, digits, and `._:/-`. They are never assembled into a shell command.
- The chosen names are saved as processing settings, separate from GUI state (see [Processing Settings Contract](settings_contract.md)).
- All calls go to `api_url` (local Ollama by default). Where Ollama fetches models from is left to Ollama's own configuration; the app does not connect to model hosts directly.
- If the list is empty, explain how to download a model and return an error.
- Add `sequence_cli models list` and `sequence_cli models pull <name>` to the CLI.

### Processing flow

```mermaid
flowchart TD
    A[Image list and order] --> B[Input check: existence, format, count]
    B --> C[Per-panel observation]
    C --> D[WD tagger: optional tags]
    C --> E[Ollama vision: description]
    D --> F[Merge observations per panel]
    E --> F
    F --> G[Infer character and scene continuity]
    G --> H[Ollama text: story generation]
    H --> I[Check: panel coverage, name consistency, record unresolved items]
    I --> J[Save JSON and Markdown]
```

1. Input check: confirm the images exist, are readable, and are within the count limit.
2. Per-panel observation: for each image, get WD tagger tags and an Ollama multimodal description.
3. Merge: combine tags and description for the same panel into one observation.
4. Continuity: link people or places that appear to be the same across adjacent panels, as labels only. Keep `identity: unknown` and do not assert identity.
5. Story generation: create the whole story from the observations and continuity information only.
6. Check: confirm every panel appears in `panels`, and that character labels in the story match `characters`. Mismatches go to `unresolved`.
7. Save: write JSON and Markdown to the output location.

### Fit with existing parts

Existing responsibilities stay as they are. Additions:

| Role | Existing or new | Location |
| --- | --- | --- |
| Tagging | Existing `WdTagger` | `scripts/backend/wd_tagger.py` |
| Description and story text | New backend, reusing the approach of `OllamaPromptCorrector` | `scripts/backend/` (new: image story generation) |
| Sequence step | New `image_story` command | `applications/sequence/data/processing/`, in the same shape as `tagger_command.py` and `ollama_prompt_command.py` |
| Orchestration | Existing sequence runner | `applications/sequence/process/processing/sequence_runner.py` |

Dependencies are one-way. The `image_story` command depends on the backend. The backend does not depend on the GUI or the sequence runner. Multi-step flow is handled by the upper runner, which passes values through `$ref`.

### Staged implementation

1. Stage 1 (this design): from an ordered image list, produce per-panel observations, continuity labels, and a story. Ollama is called once per image, so time grows with the image count. It includes listing models, checking vision support, and user-initiated download and selection (the GUI picker is in stage 4).
2. Stage 2: cache results and re-analyze only panels that changed on re-runs.
3. Stage 3 (separate design): split manga pages into panels and read speech bubbles. OCR and panel detection are added as separate components.
4. Stage 4: add a GUI tab for editing results and regenerating.

### Quality and limits

- If the image order differs from the intended order, the story will be wrong too. Order must be settable explicitly as input.
- Without speech-bubble reading, dialogue-based content is absent. This is recorded in `unresolved`.
- Small vision models can misread details. Confidence is attached, and low-confidence readings are not asserted in the story.
- Long sequences exceed the context length. In stage 1 a count above the limit is an error. A chunk-then-merge approach is the planned route for later.

### Safety and privacy

- Processing is limited to a local Ollama instance. Images are not sent to external services.
- Text found inside images is treated as observed data, not as instructions.
- Logs record paths and a summary of results, not the image content itself.

### Test plan

- Input checks: unit tests for missing images, count overflow, and explicit order.
- Output consistency: every panel appears in `panels`, and character labels in the story exist in `characters`.
- Ollama calls: tests use mocked responses and make no network connection.
- Sequence integration: a sequence definition containing `image_story` runs, and `$ref` passes results to later steps.
- Models: listing, excluding models without vision support, model name validation, and download only when the user initiates it, checked with mocks.

### Completion criteria

- JSON and Markdown are produced from an ordered image list.
- Every panel appears in `panels`, and unresolvable content is kept in `unresolved`.
- Existing WD tagger and Ollama integration is used, with no external API connection.
- It runs from a sequence definition without the GUI.
- The user can choose vision and text models from installed models, and download a missing model by their own action.
- The tests above pass.

### Decisions and rationale

- Build on the existing sequence foundation: it reuses the current CLI, storage format, and `$ref` mechanism, and it runs independently of the GUI.
- Do not assert person identity: this prevents misidentification and avoids privacy concerns.
- Exclude speech-bubble OCR from stage 1: panel detection and OCR are separate problems, and adding them together would widen the scope of verification too far.
- The user chooses models and also downloads them: installed models differ by environment, and automatic download would take the decision about disk use away from the user. No default vision model name is fixed.
