# Ollama External LLM Adapter（第1段階：純粋ロジック）

[English](../en/llm/ollama_external_adapter.md)

## 要約

Ollama 連携を External LLM Adapter として整理するための第1段階です。要求（メソッド・URL・本文）の組み立て、応答 JSON の解析、失敗の分類を、通信部分と分離した純粋ロジックとして実装します。実通信や Ollama の起動は行いません。実装は `shared/llm/ollama_protocol.py` です。親Issueは #234（LLM Capability 共通基盤）、本段階のIssueは #236 です。

## 段階の範囲

| 範囲 | 段階 |
| --- | --- |
| 接続先ベースURLの検証（`normalize_base_url`） | 第1段階（実装済み） |
| 要求の組み立て（tags・version・generate・chat） | 第1段階（実装済み） |
| 応答解析（モデル一覧・版数・生成文・会話文・NDJSON 1行） | 第1段階（実装済み） |
| HTTPステータス・通信失敗の分類 | 第1段階（実装済み） |
| LLMBackend interface と Built-in llama.cpp との切替 | 後続 |
| 既存 Ollama Prompt 機能（`OllamaPromptCommand` 等）の移行 | 後続 |
| 実通信（HTTP 呼び出し）、タイムアウト、ストリーミングの実行 | 後続 |
| 設定の固定URL依存の解消（設定画面・保存値への移動） | 後続 |
| Ollama 未起動時に GUI 本体が起動することの確認 | 後続 |
| capability / version の判定（版数に応じた機能の有無） | 後続 |

## 入出力

### 要求: LLMRequest

| フィールド | 意味 |
| --- | --- |
| `method` | `GET` または `POST` |
| `url` | 正規化済みベースURL＋APIパス（`/api/tags`、`/api/version`、`/api/generate`、`/api/chat`） |
| `body` | 送信する JSON 本文。`GET` は `None` |

生成要求の本文は既定で `stream: false` です。`options`（例: `temperature`）は指定された場合だけ加えます。

### 接続先: normalize_base_url

- `http` または `https` のみ許可します。
- 認証情報・クエリ・フラグメントを含む値、パスが `/` 以外の値は `ValueError` にします。
- 戻り値は `scheme://netloc` 形式です。既定値は `http://127.0.0.1:11434` です。

### 応答の解析

| 関数 | 取り出す値 |
| --- | --- |
| `parse_model_names` | `models[].name` のうち空でないもの（出現順） |
| `parse_version` | `version`（空でない文字列） |
| `parse_generate_text` | `response`（空でない文字列、前後の空白を除く） |
| `parse_chat_text` | `message.content`（空でない文字列、前後の空白を除く） |
| `parse_stream_line` | NDJSON 1行の増分文字列と `done` フラグ |

形が不正な応答は `LLMAdapterError`（分類 `invalid_response`）にします。

ストリーミング中に `{"error": "..."}` を含む行が届いた場合（Ollama は生成途中の失敗を HTTP ステータスを変えずに送ります）、`parse_stream_line` は正常な増分を返さず `LLMAdapterError`（分類 `server_error`、説明に失敗理由を含む）を送出します。失敗を空の増分として握りつぶしません。

### 失敗の分類: LLMErrorKind

| 分類 | 由来 |
| --- | --- |
| `unavailable` | 接続不可・タイムアウト（`classify_transport_failure`） |
| `model_not_found` | HTTP 404（`classify_status`） |
| `bad_request` | HTTP 4xx（404 を除く） |
| `server_error` | HTTP 5xx |
| `invalid_response` | 応答 JSON の形が不正 |
| `unknown` | 上記以外のステータス |

## テスト

`tests/test_llm_ollama_protocol.py` が上記の関数を通信なしで検証します。

## 要約（再掲）

通信を行わない純粋ロジックにより、要求・応答・失敗分類を先に固定します。後続段階は、この契約を使って LLMBackend と既存機能の移行を行います。
