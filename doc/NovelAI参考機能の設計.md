# NovelAI 参考機能の設計（ローカル生成向け）

[日本語](#日本語) | [English](en/novelai_reference_features.md)

## 日本語

### 要約

NovelAI の画像生成機能（参照画像によるスタイル転写、キャラクター参照、参照インペイント、ディレクターツール）を参考に、このプロジェクトの ComfyUI / A1111 バックエンドで同等の操作を行う機能を設計する。NovelAI のサービス・API には接続せず、利用料（Anlas）も発生しない。各機能は既存のバックエンド抽象（`generation_backend_*`）と生成パラメータ解決（`generation_parameter_resolver`）に乗せ、UI 側は GUI の設定契約に従う。

参照元（2026年時点の公式ドキュメント）：
- 画像生成の概要：https://docs.novelai.net/en/image
- Vibe Transfer：https://docs.novelai.net/en/image/vibetransfer
- Character Reference：https://docs.novelai.net/en/image/characterreference
- Inpainting：https://docs.novelai.net/en/image/inpaint
- Director Tools：https://docs.novelai.net/en/image/directortools

仕様の細部（対応関係・制限）は変わりうるため、実装前に上記を再確認する。

### 対象と対象外

- 対象：イラスト・AI 生成画像。
- 対象外：
  - 実在の人物の写真を元にした顔の同一性照合・再現。
  - 性的な身体改変を目的とした機能。改変の可否は `プロンプト指定のレタッチ` の方針に従う。
  - NovelAI の API 呼び出し、アカウント連携、課金。

### アーキテクチャ方針

- 責務の配置と依存の流れは UPD（`doc/architecture/upd_standard.md`）で決める。単純な流れに Commander・Messenger の中継だけの層は足さない。
- 参照画像の前処理、候補の反復、再試行などの動的な処理は Process Orchestrator（Workflow Processing）に置く。Commander は要求と結果を振り分けるだけにする。
- 機能は「参照の準備」「生成」「後処理」を独立した部品にし、呼び出し側は各部品の入出力契約だけに依存する。ComfyUI と A1111 の差は、同じ契約を満たす別実装として入れ替える（契約テストで差し替えを確認する）。
- 併用可否チェック（5）と見積もり（6）は、生成処理の外側の純粋な判定として持つ。生成の状態を直接読まない。

### 機能一覧

| 機能 | NovelAI の対応 | 目的 | 優先度 |
| --- | --- | --- | --- |
| 参照スタイル転写 | Vibe Transfer | 参照画像の雰囲気・画風を弱く反映する | 高 |
| キャラクター参照 | Character Reference | 1枚の立ち絵からタグを減らして同じキャラを生成する | 高 |
| 参照インペイント | Inpainting（Reference Inpainting） | マスク領域を参照画像つきで再生成する | 中 |
| 後処理ツール群 | Director Tools | 背景除去などを生成後に別ツールへ渡す | 中 |
| 併用可否チェック | 各機能の制限事項 | 同時指定できない組み合わせを生成前に止める | 高 |

### 1. 参照スタイル転写（Vibe Transfer 相当）

**目的**：参照画像から画風・色味・雰囲気を取り込み、プロンプトの指定を優先したまま生成する。

**入力**
- 参照画像（1〜4枚）。
- 反映の強さ（0.0〜1.0）。
- 情報の抽出量（0.0〜1.0）。どこまで細部を取り込むかを決める。

**出力**：生成画像。メタデータに参照画像のハッシュ・強さ・抽出量を記録する。

**バックエンド対応**
- ComfyUI：スタイル系のアダプタ（IP-Adapter 系ノード）を使い、強さを重みに対応させる。
- A1111：対応する拡張がある場合のみ有効にし、無い場合は UI で「利用不可」と表示する。

**制限と注意**
- 白背景など、参照画像の不要な要素がそのまま出ることがある。前処理として背景除去を推奨する（機能 4 を使う）。
- キャラクター参照と同時指定は、後述の併用チェックで扱う。

### 2. キャラクター参照（Character Reference 相当）

**目的**：立ち絵や設定画 1 枚から、髪型・服・特徴を保ったまま別のポーズ・場面で生成する。タグを細かく書かなくてよいようにする。

**入力**
- キャラクター画像（1枚）。イラストに限る。
- 参照の強さ（0.0〜1.0）。
- 通常のプロンプト（ポーズ・場面）。

**出力**：生成画像。キャラクターの登録 ID（`character_registry`）があれば、同じキャラの参照画像として保存する。

**バックエンド対応**
- ComfyUI：顔・外見を保つアダプタを使う。キャラクター登録（`character_registry`）の画像を参照元にできる。
- A1111：同等の拡張が無い場合は、登録済みのタグ（`wildcard`）で代替し、その旨を表示する。

**制限と注意**
- 実在の人物の写真を入力とした場合は実行しない。顔が検出された写真は、生成前に警告して止める（`プロンプト指定のレタッチ` の方針と同じ）。
- 参照画像と生成結果の類似度は目安で示し、保証はしない。

### 3. 参照インペイント（Reference Inpainting 相当）

**目的**：画像の一部をマスクして再生成するとき、参照画像を別に置いて、その要素を取り込む。

**入力**
- 元画像とマスク。
- 参照画像（任意、0〜数枚）。参照は元画像とは別に扱う。
- プロンプト（マスク部分に対する指示）。

**出力**：マスク部分だけを差し替えた画像。マスク外の画素は元画像と一致させる。

**バックエンド対応**：ComfyUI のインペイント用ワークフローに、参照画像の入力を追加する。

**制限と注意**
- キャラクター参照の画像は、インペイントには使わない（NovelAI と同じ扱い）。インペイントでの参照は、通常の参照画像のみ。
- マスク外が変わっていないことを、生成後に画素比較で検証する。

### 4. 後処理ツール群（Director Tools 相当）

**目的**：生成画像をそのまま次の処理に渡す。背景除去、線画化、アップスケールなどを同じ画面から実行する。

**初期の対象（案）**
- 背景除去（透過 PNG 化）。
- 線画化。
- アップスケール（既存の画像処理と統合）。

**設計方針**
- 各ツールは入力画像と出力画像の対応だけを持つ独立した処理にする。他ツールの内部状態を直接読まない（モジュール独立の原則）。
- ツール間の受け渡しは、アップ先のツールを選ぶ操作で行い、画像は一時ファイルとして保存する。
- 正確な機能の一覧は、実装時に公式ドキュメントで再確認する。

### 5. 併用可否チェック

**目的**：同時に指定できない組み合わせを、生成前に明示して止める。

**初期ルール（案）**
- 参照スタイル転写とキャラクター参照は、同時に使わない（NovelAI の制限に合わせる。ローカルで同時利用が技術的に可能になった場合は、設定で解除できるようにする）。
- 参照インペイントでは、キャラクター参照の画像を受け付けない。

**設計**
- 組み合わせは「ルール表」として 1 箇所に定義し、UI とバックエンドの両方がこの表を参照する。
- 違反時は、どの組み合わせが問題かを日本語で示し、実行しない。

### 6. 生成前の見積もり

NovelAI は Anlas で課金されるが、ローカル生成では課金は無い。代わりに次を見積もる。

- 必要な VRAM（既存の `model_training_memory` と同じ考え方で、参照画像のアダプタ分を加える）。
- 推定時間（解像度・ステップ数・参照の数から算出）。

見積もりが空きメモリを超える場合は、実行前に警告する。

### 実装の順序（案）

1. 併用可否チェック（他機能の前提になる）。
2. 参照スタイル転写（ComfyUI 版のみ）。
3. キャラクター参照（ComfyUI 版、登録キャラクターとの連携）。
4. 後処理ツール群（背景除去から）。
5. 参照インペイント。

### 受け入れ条件（案）

- 併用可否チェックが、禁止された組み合わせを生成前に必ず止める。
- 参照スタイル転写・キャラクター参照で、参照画像のハッシュと強さがメタデータに残る。
- 実在人物の写真を入力したとき、キャラクター参照は実行されない。
- 参照インペイントで、マスク外の画素が元画像と一致する。
- 日本語版と英語版の仕様が一致する。

### 未決事項

- A1111 の拡張で、どの機能まで同等に動くか（環境ごとに確認が必要）。
- 参照強さの UI 表現（0〜1 の数値か、段階表示か）。
- 併用チェックの解除を、ユーザーに許可するかどうか。

---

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
