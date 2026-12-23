# LLM モデルプロファイルと用途別有効/無効

[English](../en/llm/README.md)

## 要約

複数の LLM モデルを登録し、用途（Chat・Prompt生成・Prompt補正・LoRA Caption など）ごとに「使う / 使わない / どのモデルを使うか」を決める設定の親ページです。第1段階として実装済みなのは、モデルプロファイルのデータ型、用途別の有効/無効とモデル割当の判定、設定値の検証だけです。実装は外部依存のない純粋ロジックで、LLM の実行、ネットワーク、UI、Ollama / llama.cpp 連携は含みません。

- 親Issue: [#234 LLM Capability共通基盤](https://github.com/tomiya7688/comfyUI_support_tools/issues/234)
- 関連Issue: [#237](https://github.com/tomiya7688/comfyUI_support_tools/issues/237)
- モデルプロファイルと判定の詳細: [モデルプロファイルと用途別判定（純粋ロジック）](model_profile.md)

## 段階と範囲

| 段階 | 内容 | 状態 |
| --- | --- | --- |
| 1 | モデルプロファイルの型、用途別の有効/無効とモデル割当の判定、検証（純粋ロジック） | 本PR |
| 2 | 登録モデルのファイル存在確認（model missing の実判定）、backend / model metadata の表示 | 後続 |
| 3 | Global Settings からの変更、設定 schema の永続化と GUI 変数からの分離 | 後続 |
| 4 | LLM Capability（#234）への接続、backend 解決、LLM 実行 | 後続（#234 側） |

## 設計方針

- 設定 schema は GUI 変数から分離した immutable dataclass で表す。
- 割当が無い用途、割当が無効な用途は、安全側に倒して LLM を使わない（disabled）。
- 登録されていないモデルを指す割当は model_missing として返す。別のモデルへ自動で切り替えない（フォールバックは後続で決める）。
- LLM が無効でも、LLM を使わない機能は設定が空のまま正常に判定できる。
- backend は #234 の Capability 型を再定義せず、識別子の文字列として保持する。

## 関連

- 実装: `src/comfyui_support_tools/shared/llm_profile/`（`model_profile.py`、`use_case_policy.py`）
- テスト: `tests/test_llm_model_profile.py`
