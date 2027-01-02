# ドキュメント / Documentation

[日本語](#日本語) | [English](#english)

## 日本語

### 言語方針

プロジェクト所有の README と文書は、日本語・英語の両方を維持します。

- 新規文書は日英両方を同時に作成する。
- 既存文書を実質的に変更する場合は、対応する他言語版も同じPRで更新する。
- 片方だけ先に変更して長期間不一致の状態にしない。
- 日本語版と英語版で仕様上の意味を変えない。
- ファイルを分ける場合は、相互リンクを文書冒頭へ置く。
- 自動生成物、第三者が提供した原文、ライセンス原文など、翻訳によって正本性を損なうものは例外とする。その場合でも必要に応じて説明用の日英文書を別途用意する。

### 対応済み

| 日本語 | English |
| --- | --- |
| [共通設計（提案）](creative/foundation.md) | [foundation design (proposed)](en/creative/foundation.md) |
| [画像・絵コンテ（提案）](creative/visual.md) | [visual design (proposed)](en/creative/visual.md) |
| [小説（提案）](creative/novel.md) | [novel design (proposed)](en/creative/novel.md) |
| [音楽（提案）](creative/audio.md) | [audio design (proposed)](en/creative/audio.md) |
| [コーディング規約](コーディング規約.md) | [Coding Standards](coding-standards.md) |
| [JSON-like Comment Outs 適用範囲とcoverage検査](コメント適用範囲.md) | [JSON-like Comment Outs Scope and Coverage Check](en/comment_coverage_scope.md) |
| [UPD + パーツ組み換え標準設計](architecture/upd_standard.md) | [UPD + Part Swap Standard Architecture](architecture/upd_standard.en.md) |
| [成果物出力ポリシー](architecture/artifact_output.md) | [Artifact Output Policy](architecture/artifact_output.en.md) |
| [Run Manifest（再現可能な実行記録）](architecture/run_manifest.md) | [Run Manifest (Reproducible Execution Record)](architecture/run_manifest.en.md) |
| [ツール・設定レジストリ（#447 段階1）](architecture/tool_registry.md) | [Tool / Settings Registry (#447 Stage 1)](architecture/tool_registry.en.md) |
| [CLI Shell / Agent Harness（段階1）](architecture/cli_shell_harness.md) | [CLI Shell / Agent Harness (Stage 1)](architecture/cli_shell_harness.en.md) |
| [1回分の開発ワークフロー](ワークフロー/ワークフロー.md) | [One-cycle development workflow](ワークフロー/workflow.md) |
| [Context Optimizer 基盤](context_optimizer.md) | [Context Optimizer Foundation](en/context_optimizer.md) |
| [Character Registry タグ取り込み](character_registry/tag_intake.md) | [Character Registry Tag Intake](character_registry/tag-intake.en.md) |
| [Character Registry Profile schema](character_registry/profile_schema.md) | [Character Registry Profile Schema](character_registry/profile-schema.en.md) |
| [マスコット Asset（データモデルと保存）](mascot/README.md) | [Mascot Asset (data model and store)](en/mascot/README.md) |
| [Txt2GIF Anime（短尺ループアニメGIF）](txt2gif_anime/README.md) | [Txt2GIF Anime (short looping animated GIF)](en/txt2gif_anime/README.md) |
| [Txt2GIF Anime フレーム計画（純粋ロジック）](txt2gif_anime/frame_plan.md) | [Txt2GIF Anime frame plan (pure logic)](en/txt2gif_anime/frame_plan.md) |
| [キャラクターアニメーション（純粋ロジック）](character_animation/README.md) | [Character animation (pure logic)](en/character_animation/README.md) |
| [Music to MMD Dance（楽曲からMMD振付）](music_dance/README.md) | [Music to MMD Dance (music to MMD choreography)](en/music_dance/README.md) |
| [拍格子と振付セグメント列（純粋ロジック）](music_dance/timing_and_sequence.md) | [Beat grid and choreography segment sequence (pure logic)](en/music_dance/timing_and_sequence.md) |
| [Pixel Art Creator 共通コア（純粋ロジック）](pixel_art/README.md) | [Pixel Art Creator Shared Core (pure logic)](en/pixel_art/README.md) |
| [MMD Character Creator リグ・モーフ・物理仕様（純粋ロジック）](mmd_character/README.md) | [MMD Character Creator rig, morph and physics spec (pure logic)](en/mmd_character/README.md) |
| [処理設定契約（GUI状態との分離）](gui/settings_contract.md) | [Processing Settings Contract](en/settings_contract.md) |
| [Alt系アクセスキー（Mnemonic）設計](gui/access_keys.md) | [Alt Access Keys (Mnemonics) Design](en/gui/access_keys.md) |
| [漫画・連続画像からのストーリー生成](漫画ストーリー生成.md) | [Story generation from manga and sequential images](en/manga_story_generation.md) |
| [学習データのタグ選別](学習データのタグ選別.md) | [Training data tag selection](en/training_tag_selection.md) |
| [データセットのロゴ・文字除去](データセットのロゴ・文字除去.md) | [Dataset text and logo removal](en/dataset_text_logo_removal.md) |
| [データセットのロゴ・文字除去 詳細設計](データセットのロゴ・文字除去_詳細設計.md) | [Dataset text and logo removal (detailed design)](en/dataset_text_logo_removal_detailed.md) |
| [プロンプト指定のレタッチ](プロンプト指定のレタッチ.md) | [Prompt-based retouch](en/prompt_retouch.md) |
| [Stable Diffusion 向け構造化プロンプト生成（第1段階・純粋ロジック）](llm/structured_prompt.md) | [Structured Prompt Generator for Stable Diffusion (stage 1, pure logic)](en/llm/structured_prompt.md) |
| [NovelAI 参考機能の設計](NovelAI参考機能の設計.md) | [NovelAI reference features design](en/novelai_reference_features.md) |
| [Character Registry 取り込み画面](character_registry/ui.md) | [Character Registry intake screen](en/character_registry/ui.md) |
| [ComfyUI サポート層の強化設計（提案）](comfyui_support/overview.md) | [ComfyUI support layer design (proposal)](en/comfyui_support/overview.md) |
| [服装ワイルドカードの抽出](character_registry/outfit_wildcard.md) | [Outfit wildcard extraction](en/outfit_wildcard.md) |
| [モデル学習（LoRA）](モデル学習.md) | [Model training (LoRA)](en/model_training.md) |
| [東華の探索予算と評価履歴（段階1・純粋ロジック）](touka_search_budget.md) | [Touka search budget and evaluation history (stage 1, pure logic)](en/touka_search_budget.md) |
| [A1111 から Stable Diffusion WebUI Neo への移行可否と差分](a1111_neo_migration.md) | [Migration from A1111 to Stable Diffusion WebUI Neo: feasibility and differences](en/a1111_neo_migration.md) |
| [外部モデル取得（版固定・SHA-256・登録簿）](外部モデル取得.md) | [External model acquisition (pinned revision, SHA-256, registry)](en/external_model_hub.md) |
| [Post Process Pipeline の処理登録簿・プリセット・段階実行（純粋ロジック）](pipeline_preset/README.md) | [Post Process Pipeline processor registry, presets and staged execution (pure logic)](en/pipeline_preset/README.md) |

### 既存文書の移行

既存文書には片言語のみのものがあります。これらは削除や一括機械翻訳ではなく、内容を確認しながら順次ペア化します。
未対応文書を実質的に変更するPRでは、その文書の日英対応も同じPRの作業範囲に含めます。

---

## English

### Language policy

Project-owned README files and documentation are maintained in both Japanese and English.

- Create both Japanese and English versions for new documentation.
- When an existing document is substantively changed, update its paired language version in the same PR.
- Do not leave one language materially ahead of the other for an extended period.
- Japanese and English versions must express the same specification and requirements.
- When separate files are used, place reciprocal language links at the top of each document.
- Machine-generated artifacts, third-party original text, and canonical legal/license text are exceptions where translation could damage source fidelity. Provide bilingual explanatory documentation separately when useful.

### Paired documentation

| Japanese | English |
| --- | --- |
| [共通設計（提案）](creative/foundation.md) | [foundation design (proposed)](en/creative/foundation.md) |
| [画像・絵コンテ（提案）](creative/visual.md) | [visual design (proposed)](en/creative/visual.md) |
| [小説（提案）](creative/novel.md) | [novel design (proposed)](en/creative/novel.md) |
| [音楽（提案）](creative/audio.md) | [audio design (proposed)](en/creative/audio.md) |
| [コーディング規約](コーディング規約.md) | [Coding Standards](coding-standards.md) |
| [1回分の開発ワークフロー](ワークフロー/ワークフロー.md) | [One-cycle development workflow](ワークフロー/workflow.md) |
| [Character Registry タグ取り込み](character_registry/tag_intake.md) | [Character Registry Tag Intake](character_registry/tag-intake.en.md) |
| [Character Registry Profile schema](character_registry/profile_schema.md) | [Character Registry Profile Schema](character_registry/profile-schema.en.md) |
| [マスコット Asset（データモデルと保存）](mascot/README.md) | [Mascot Asset (data model and store)](en/mascot/README.md) |
| [Txt2GIF Anime（短尺ループアニメGIF）](txt2gif_anime/README.md) | [Txt2GIF Anime (short looping animated GIF)](en/txt2gif_anime/README.md) |
| [Txt2GIF Anime フレーム計画（純粋ロジック）](txt2gif_anime/frame_plan.md) | [Txt2GIF Anime frame plan (pure logic)](en/txt2gif_anime/frame_plan.md) |
| [キャラクターアニメーション（純粋ロジック）](character_animation/README.md) | [Character animation (pure logic)](en/character_animation/README.md) |
| [Music to MMD Dance（楽曲からMMD振付）](music_dance/README.md) | [Music to MMD Dance (music to MMD choreography)](en/music_dance/README.md) |
| [拍格子と振付セグメント列（純粋ロジック）](music_dance/timing_and_sequence.md) | [Beat grid and choreography segment sequence (pure logic)](en/music_dance/timing_and_sequence.md) |
| [Pixel Art Creator 共通コア（純粋ロジック）](pixel_art/README.md) | [Pixel Art Creator Shared Core (pure logic)](en/pixel_art/README.md) |
| [MMD Character Creator リグ・モーフ・物理仕様（純粋ロジック）](mmd_character/README.md) | [MMD Character Creator rig, morph and physics spec (pure logic)](en/mmd_character/README.md) |
| [漫画・連続画像からのストーリー生成](漫画ストーリー生成.md) | [Story generation from manga and sequential images](en/manga_story_generation.md) |
| [学習データのタグ選別](学習データのタグ選別.md) | [Training data tag selection](en/training_tag_selection.md) |
| [データセットのロゴ・文字除去](データセットのロゴ・文字除去.md) | [Dataset text and logo removal](en/dataset_text_logo_removal.md) |
| [データセットのロゴ・文字除去 詳細設計](データセットのロゴ・文字除去_詳細設計.md) | [Dataset text and logo removal (detailed design)](en/dataset_text_logo_removal_detailed.md) |
| [プロンプト指定のレタッチ](プロンプト指定のレタッチ.md) | [Prompt-based retouch](en/prompt_retouch.md) |
| [Stable Diffusion 向け構造化プロンプト生成（第1段階・純粋ロジック）](llm/structured_prompt.md) | [Structured Prompt Generator for Stable Diffusion (stage 1, pure logic)](en/llm/structured_prompt.md) |
| [NovelAI 参考機能の設計](NovelAI参考機能の設計.md) | [NovelAI reference features design](en/novelai_reference_features.md) |
| [Character Registry 取り込み画面](character_registry/ui.md) | [Character Registry intake screen](en/character_registry/ui.md) |
| [ComfyUI サポート層の強化設計（提案）](comfyui_support/overview.md) | [ComfyUI support layer design (proposal)](en/comfyui_support/overview.md) |
| [東華の探索予算と評価履歴（段階1・純粋ロジック）](touka_search_budget.md) | [Touka search budget and evaluation history (stage 1, pure logic)](en/touka_search_budget.md) |
| [外部モデル取得（版固定・SHA-256・登録簿）](外部モデル取得.md) | [External model acquisition (pinned revision, SHA-256, registry)](en/external_model_hub.md) |
| [A1111 から Stable Diffusion WebUI Neo への移行可否と差分](a1111_neo_migration.md) | [Migration from A1111 to Stable Diffusion WebUI Neo: feasibility and differences](en/a1111_neo_migration.md) |
| [Post Process Pipeline の処理登録簿・プリセット・段階実行（純粋ロジック）](pipeline_preset/README.md) | [Post Process Pipeline processor registry, presets and staged execution (pure logic)](en/pipeline_preset/README.md) |

### Legacy migration

Some existing documents currently exist in only one language. They will be paired progressively after content review rather than being replaced by unchecked bulk machine translation.
When a legacy unpaired document is substantively changed, adding/updating its Japanese-English pair is part of the same PR.
