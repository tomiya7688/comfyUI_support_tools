# Ollama External LLM Adapter (Stage 1: pure logic)

[日本語](../../llm/ollama_external_adapter.md)

## Summary

This is stage 1 of organizing Ollama integration as an External LLM Adapter. It implements, as pure logic separated from the transport, the assembly of requests (method, URL, body), parsing of JSON responses, and classification of failures. It performs no real network calls and does not start Ollama. The implementation is `shared/llm/ollama_protocol.py`. The parent Issue is #234 (LLM Capability foundation), and this stage's Issue is #236.

## Stage scope

| Scope | Stage |
| --- | --- |
| Validation of the base URL for the server (`normalize_base_url`) | Stage 1 (implemented) |
| Request assembly (tags, version, generate, chat) | Stage 1 (implemented) |
| Response parsing (model list, version, generated text, chat text, one NDJSON line) | Stage 1 (implemented) |
| Classification of HTTP status and transport failures | Stage 1 (implemented) |
| LLMBackend interface and switching with Built-in llama.cpp | Follow-up |
| Migration of the existing Ollama Prompt feature (`OllamaPromptCommand`, etc.) | Follow-up |
| Real HTTP calls, timeouts, and running streaming | Follow-up |
| Removing the fixed-URL dependency (moving it to settings and saved values) | Follow-up |
| Confirming that the GUI starts when Ollama is not running | Follow-up |
| Capability and version detection (features depending on server version) | Follow-up |

## Input and output

### Request: LLMRequest

| Field | Meaning |
| --- | --- |
| `method` | `GET` or `POST` |
| `url` | Normalized base URL plus the API path (`/api/tags`, `/api/version`, `/api/generate`, `/api/chat`) |
| `body` | JSON body to send. `None` for `GET` |

The generation request body defaults to `stream: false`. `options` (for example `temperature`) is added only when given.

### Server URL: normalize_base_url

- Only `http` and `https` are allowed.
- A value containing credentials, a query, or a fragment, or a path other than `/`, raises `ValueError`.
- The return value has the form `scheme://netloc`. The default is `http://127.0.0.1:11434`.

### Response parsing

| Function | Value taken |
| --- | --- |
| `parse_model_names` | Non-empty `models[].name` values, in order |
| `parse_version` | `version` (non-empty string) |
| `parse_generate_text` | `response` (non-empty string, surrounding whitespace removed) |
| `parse_chat_text` | `message.content` (non-empty string, surrounding whitespace removed) |
| `parse_stream_line` | Incremental text and the `done` flag from one NDJSON line |

A malformed response raises `LLMAdapterError` (kind `invalid_response`).

When a streaming line contains `{"error": "..."}` (Ollama reports a mid-generation failure this way without changing the HTTP status), `parse_stream_line` does not return a normal increment. It raises `LLMAdapterError` (kind `server_error`, with the failure reason in the message). The failure is never swallowed as an empty increment.

### Failure classification: LLMErrorKind

| Kind | Source |
| --- | --- |
| `unavailable` | Connection refused or timeout (`classify_transport_failure`) |
| `model_not_found` | HTTP 404 (`classify_status`) |
| `bad_request` | HTTP 4xx other than 404 |
| `server_error` | HTTP 5xx |
| `invalid_response` | The response JSON has an invalid shape |
| `unknown` | Any other status |

## Tests

`tests/test_llm_ollama_protocol.py` verifies the functions above without network access.

## Summary (restated)

Pure logic without network access fixes the request, response, and failure-classification contract first. Later stages use this contract to add the LLMBackend and migrate the existing feature.
