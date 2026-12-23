# モデルプロファイルと用途別判定（純粋ロジック）

[English](../en/llm/model_profile.md)

## 要約

登録する LLM モデルの設定（`LlmModelProfile`）と、用途ごとの有効/無効・割当（`UseCaseAssignment`）を、immutable なデータとして表し、`resolve_use_case` で用途ごとに「使える / 無効 / 未割当 / モデル欠落」を判定する純粋ロジックです。ファイルの存在確認、backend 呼び出し、GUI は扱いません。実装は `shared/llm_profile/` です。

## モデルプロファイル: LlmModelProfile

| フィールド | 型 | 既定値 | 意味 |
| --- | --- | --- | --- |
| `profile_id` | str | なし | プロファイルを一意に指す識別子。空不可 |
| `display_name` | str | なし | 表示名。空不可 |
| `backend` | str | なし | backend の識別子（例: `llama_cpp`、`ollama`）。空不可。実体は #234 側で解決する |
| `model_path` | str | なし | モデルのパスまたはモデル名。空不可。存在確認はしない |
| `enabled` | bool | `True` | このモデル自体を使ってよいか |
| `default_parameters` | 組の tuple | `()` | 既定の生成パラメータ。`dict` で渡すと名前順の組に正規化する |

`default_parameters` の値は bool・int・有限の float・str だけを許可します。名前は空不可で、重複は `ValueError` にします。

## 用途別の割当: UseCaseAssignment と LlmUsageSettings

用途の識別子は `USE_CASES` に定義します（`chat`、`prompt_generation`、`prompt_correction`、`lora_caption`）。

- `UseCaseAssignment(use_case, enabled, profile_id)`: 用途ごとの有効フラグと、使うプロファイルの識別子（未設定は `None`）。
- `LlmUsageSettings(profiles, assignments)`: 登録プロファイルと用途ごとの割当の集合。プロファイルの識別子の重複、割当の用途の重複は `ValueError` にします。割当が参照するプロファイルが無いことは生成時には拒否せず、判定時に `model_missing` として返します。

## 判定規則: resolve_use_case

判定は次の順で行い、最初に当てはまった状態を返します。

1. 用途が `USE_CASES` に無ければ `ValueError` にする。
2. 用途の割当が無ければ `disabled` にする（安全側の既定値）。
3. 割当の `enabled` が偽なら `disabled` にする。
4. 割当の `profile_id` が `None` なら `unassigned` にする。
5. `profile_id` に対応するプロファイルが登録されていなければ `model_missing` にする。
6. プロファイルの `enabled` が偽なら `disabled` にする。
7. 上記以外は `ready` にし、そのプロファイルを返す。

判定結果は `UseCaseResolution(use_case, status, profile)` です。`profile` は `ready` のときだけ設定され、それ以外は `None` です。`resolve_all_use_cases` は全用途を名前順に判定します。

## 例

- Chat に `qwen-7b` を有効で割当、Prompt生成を無効にする: Chat は `ready`（`qwen-7b`）、Prompt生成は `disabled`。
- Chat に `qwen-7b`、Prompt生成に `llama-8b` を割当: 用途ごとに別のモデルを返す。
- 設定が空: 全用途が `disabled` になり、例外は出ない。

## 範囲外

- 登録モデルのファイル存在確認による model missing の実判定（ファイル I/O を伴うため後続）。
- backend / model metadata の表示（UI と合わせて後続）。
- フォールバック方針（別のモデルへの自動切替）。第1段階では自動切替をせず、判定結果だけを返す。
- Global Settings からの変更、設定の保存と読込、GUI 変数との接続（後続）。
- LLM Capability（#234）の backend 型・Capability 型の定義。本段階は `backend` を識別子の文字列として保持するだけで、型を再定義しない。
- LLM の実行、ネットワーク通信、Ollama / llama.cpp 連携。

## 関連

- 親ページ: [LLM モデルプロファイルと用途別有効/無効](README.md)
- 実装: `src/comfyui_support_tools/shared/llm_profile/model_profile.py`、`src/comfyui_support_tools/shared/llm_profile/use_case_policy.py`
- テスト: `tests/test_llm_model_profile.py`
