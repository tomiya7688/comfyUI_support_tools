# NovelAI reference features design (for local generation)

[日本語](../NovelAI参考機能の設計.md) | [English](#english)

## English

### Summary

This design takes NovelAI's image generation features (reference-based style transfer, character reference, reference inpainting, and director tools) as a reference and adds equivalent operations to this project's ComfyUI and A1111 backends. It does not connect to the NovelAI service or API, and it incurs no Anlas cost. Each feature uses the existing backend abstraction (`generation_backend_*`) and the generation parameter resolver (`generation_parameter_resolver`), and the UI follows the GUI settings contract.

Reference sources (official docs, checked 2026):
- Image generation overview: https://docs.novelai.net/en/image
- Vibe Transfer: https://docs.novelai.net/en/image/vibetransfer
- Character Reference: https://docs.novelai.net/en/image/characterreference
- Inpainting: https://docs.novelai.net/en/image/inpaint
- Director Tools: https://docs.novelai.net/en/image/directortools

Details such as compatibility and limits may change, so recheck the sources above before implementation.

### Scope

- In scope: illustrations and AI-generated images.
- Out of scope:
  - Identity matching or recreation of real people from photographs.
  - Sexualized body edits. Their handling follows the policy in the prompt-based retouch design.
  - NovelAI API calls, account linking, and billing.

### Architecture policy

- Responsibility placement and dependency flow are decided with UPD (`doc/architecture/upd_standard.md`). Simple flows do not add Commander or Messenger layers that only relay.
- Dynamic processing such as reference preprocessing, candidate iteration, and retries belongs in the Process Orchestrator (Workflow Processing). A Commander only dispatches requests and results.
- Each feature is split into independent parts: reference preparation, generation, and post-processing. Callers depend only on the input and output contract of each part. The difference between ComfyUI and A1111 is handled by swapping in alternate implementations that satisfy the same contract, and a contract test confirms the swap.
- The compatibility check (5) and the estimate (6) are pure judgments kept outside the generation process. They do not read generation state directly.

### Feature list

| Feature | NovelAI counterpart | Purpose | Priority |
| --- | --- | --- | --- |
| Reference style transfer | Vibe Transfer | Apply the mood and style of reference images weakly | High |
| Character reference | Character Reference | Generate the same character from one image with fewer tags | High |
| Reference inpainting | Inpainting (Reference Inpainting) | Regenerate a masked area with reference images | Medium |
| Post-processing tools | Director Tools | Pass generated images to other tools such as background removal | Medium |
| Compatibility check | Limits of each feature | Stop combinations that cannot be used together before generation | High |

### 1. Reference style transfer (equivalent to Vibe Transfer)

**Purpose**: Take the style, colors, and mood from reference images, and keep the prompt as the main instruction.

**Inputs**
- Reference images (1 to 4).
- Strength (0.0 to 1.0).
- Information extraction amount (0.0 to 1.0), which controls how much detail is taken.

**Output**: The generated image. Metadata records the reference image hashes, strength, and extraction amount.

**Backend mapping**
- ComfyUI: Use a style adapter (IP-Adapter-type nodes) and map strength to its weight.
- A1111: Enable only when a matching extension exists. Otherwise, show "unavailable" in the UI.

**Limits and notes**
- Unwanted elements such as a white background can carry over. Background removal is recommended as preprocessing (feature 4).
- Use together with character reference is handled by the compatibility check in feature 5.

### 2. Character reference (equivalent to Character Reference)

**Purpose**: From one character sheet or standing image, generate the same character in new poses and scenes while keeping the hair, clothing, and traits, so that fewer tags are needed.

**Inputs**
- A character image (one). Limited to illustrations.
- Strength (0.0 to 1.0).
- A normal prompt (pose and scene).

**Output**: The generated image. If the character has an ID in `character_registry`, the reference image is saved for that character.

**Backend mapping**
- ComfyUI: Use an adapter that preserves appearance. Images from `character_registry` can be used as the reference source.
- A1111: If no equivalent extension is available, substitute registered tags (`wildcard`) and show that substitution in the UI.

**Limits and notes**
- Do not run when the input is a photograph of a real person. If a face is detected in a photograph, warn and stop before generation (the same policy as the prompt-based retouch design).
- Similarity is shown as an indication only and is not guaranteed.

### 3. Reference inpainting (equivalent to Reference Inpainting)

**Purpose**: When regenerating a masked part of an image, place reference images separately and bring in their elements.

**Inputs**
- The source image and a mask.
- Reference images (optional, zero or more). References are handled separately from the source image.
- A prompt for the masked area.

**Output**: The image with only the masked area replaced. Pixels outside the mask must match the source image.

**Backend mapping**: Add reference image input to a ComfyUI inpainting workflow.

**Limits and notes**
- Character reference images are not used for inpainting, which matches NovelAI. Inpainting accepts only ordinary reference images.
- After generation, verify by pixel comparison that the area outside the mask is unchanged.

### 4. Post-processing tools (equivalent to Director Tools)

**Purpose**: Pass a generated image directly to the next step. Run background removal, line art extraction, and upscaling from the same screen.

**Initial candidates**
- Background removal (transparent PNG).
- Line art extraction.
- Upscaling (integrated with the existing image processing).

**Design policy**
- Each tool is an independent process with only an input-to-output mapping. It does not read another tool's internal state directly (module independence).
- Tools hand images to each other through a selection action on the destination tool. Images are saved as temporary files.
- Confirm the exact feature list against the official docs at implementation time.

### 5. Compatibility check

**Purpose**: Show combinations that cannot be used together before generation starts, and stop them.

**Initial rules (proposal)**
- Reference style transfer and character reference are not used together, matching NovelAI's limit. If local hardware later makes simultaneous use feasible, a setting may lift this restriction.
- Reference inpainting does not accept character reference images.

**Design**
- Define the combinations as a single rule table. Both the UI and the backend read this table.
- On violation, state in Japanese which combination is the problem, and do not run.

### 6. Pre-generation estimate

NovelAI charges Anlas. Local generation has no charge, so instead estimate:

- Required VRAM, using the same approach as `model_training_memory` with the adapter cost of the references added.
- Estimated time, from resolution, step count, and the number of references.

If the estimate exceeds the available memory, warn before running.

### Implementation order (proposal)

1. Compatibility check (a prerequisite for the other features).
2. Reference style transfer (ComfyUI only).
3. Character reference (ComfyUI, linked to registered characters).
4. Post-processing tools (starting with background removal).
5. Reference inpainting.

### Acceptance criteria (proposal)

- The compatibility check always stops a forbidden combination before generation.
- For reference style transfer and character reference, the reference image hashes and strength are kept in the metadata.
- Character reference does not run when the input is a photograph of a real person.
- For reference inpainting, pixels outside the mask match the source image.
- The Japanese and English specifications agree.

### Open questions

- Which features reach equivalent behavior on A1111 extensions (must be checked per environment).
- How to show reference strength in the UI (a 0–1 number or steps).
- Whether users may lift the compatibility restriction.
