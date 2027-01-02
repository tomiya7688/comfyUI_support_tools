# Stable Diffusion 向け構造化プロンプト生成

[日本語](#日本語) | [English](../en/llm/structured_prompt.md)

## 日本語

### 要約

Stable Diffusion系の生成に使う構造化プロンプト（肯定・除外のプロンプト文字列と、品質・人物・構図・画風のタグ）を、決定的に組み立てて検証する。本ページは Issue #239 の**第1段階**（純粋ロジックと単体テスト）を扱う。LLM呼び出し・通信・GPUは含まない。

### 第1段階の範囲（実装済み）

- 対象モジュール: `src/comfyui_support_tools/shared/structured_prompt_builder.py`（処理）と `src/comfyui_support_tools/shared/contracts/structured_prompt.py`（データ契約）。
- タグ列の正規化: 前後の空白除去、空要素の除去、大文字小文字を無視した重複除去（初出の表記を残す）。
- 肯定プロンプトの組み立て: カテゴリを固定順（品質、人物、構図、画風）で連結し、「, 」で区切る。カテゴリをまたいで重複を除く。同じ入力は常に同じ出力になる。
- 除外プロンプトの組み立て: 除外タグを正規化して連結する。
- 出力の検証: LLMなどが返した構造化出力（object）について、必須項目・型・タグ数の上限（1カテゴリ64）・タグ文字数の上限（100文字）を検査する。肯定プロンプトの空は不可。未知のキーは警告のみ。検証結果は既存の `PromptValidationResult` を再利用する。
- 変換: 検証済みの出力を `StructuredPrompt` に変換する。無効なら理由つきで `ValueError` を送出する。

### 後続（本ページでは扱わない）

- 共通LLM Capability経由の呼び出しと、用途別model profileの利用（Built-in / Ollama の切替）。
- LLM無効設定の尊重、invalid output時のretry/fallback。
- 自然文からの生成、プロンプトの修正・拡張（いずれもLLMを使う）。
- wildcard情報の利用。
- Random Image Generator / Img2img Creator / Character Generator / Landscape Generator / LoRA Generator への接続。

### 設計上の注意

- 人物向けの語の除外など用途固有の処理は、後続の Prompt 用途 Processing 側で扱う。第1段階のビルダーは入力タグを変形せず、正規化のみ行う。
- Generator 側は LLM backend を直接意識しない。構造化出力の検証と変換を経由して `StructuredPrompt` を受け取る設計とする。
