# Post Processor 共通実行基盤

[English](../../en/post_processor_runtime/README.md)

## 要約

Post Processor の標準 Processor（Python 関数）と外部 Processor（exe・HTTP）を、同じ契約（describe・health・process・cancel）で登録し、同じ段階列として実行する共通基盤を定めます。処理器の追加は登録だけで行い、Core（段階列の実行側）は変更しません。処理器の失敗は `ProcessResult` の失敗として返し、Core へ例外を伝えません。代表実装（`copy_exe_processor.py`・`copy_http_server.py`）はテスト用フィクスチャであり、製品には同梱しません。

対象の実装は次のとおりです。

| 種別 | 実装 |
| --- | --- |
| 共通契約・登録・段階実行 | `src/comfyui_support_tools/shared/post_processor_runtime.py` |
| manifest（処理器の宣言と設定の検証） | `src/comfyui_support_tools/shared/post_processor_manifest.py` |
| Adapter 宣言（種別・入出力型・タイムアウト） | `src/comfyui_support_tools/shared/post_processor_adapter_contract.py` |
| exe 外部 Processor | `src/comfyui_support_tools/shared/post_processor_exe.py` |
| HTTP 外部 Processor | `src/comfyui_support_tools/shared/post_processor_http.py` |
| テスト | `tests/test_post_processor_runtime.py`、`tests/test_post_processor_adapter_contract.py` |
| テスト用フィクスチャ | `tests/fixtures/post_processor/`（`copy_exe_processor.py`、`copy_http_server.py`） |

## 全体構成

```
Core（段階列の呼び出し側）
  │  run_pipeline(registry, steps, input_path, work_dir)
  ▼
ProcessorRegistry ── register / unregister / get / describe
  │
  ├─ CallablePostProcessor（標準: Python 関数）
  ├─ ExecutableProcessor（外部: exe を argv で起動）
  └─ HttpProcessor（外部: HTTP API を呼ぶ）
```

Core は `PostProcessor` の共通契約だけを知ります。標準と外部の区別は、段階列の中では現れません。

## 共通契約（PostProcessor）

| メソッド | 役割 | 失敗時の扱い |
| --- | --- | --- |
| `manifest`（describe） | 処理器の宣言を返す。能力発見に使う | 宣言の検証は登録前に `AdapterContractError` で拒否する |
| `health()` | 利用可能かを返す（既定は利用可能） | 利用不可は `ProcessorHealth(ok=False, detail=...)` で返す。例外は投げない |
| `process(request)` | 設定を検証し、既定値を補ってから `_execute` を呼ぶ | `ProcessResult(ok=False, ...)` を返す。例外は投げない |
| `cancel()` | 実行中の処理にキャンセルを要求する | 外部との通信失敗は無視する |

`process` は次の順に進みます。

1. キャンセル状態を初期化する（開始前の `cancel` は次の `process` 開始時に消える）。
2. `manifest.resolve_settings` で未知の設定・型違い・必須項目の欠落を拒否し、既定値を補う。失敗は `設定が不正です` の失敗結果になる。
3. `_execute` を呼ぶ。例外は `処理中に例外が発生しました` の失敗結果に変える。

## manifest（describe）

manifest は処理器1件の宣言で、次の項目を持ちます。

| 項目 | 規則 |
| --- | --- |
| `name` | 英数字・`_` で始まり、`.` `-` を含めて 1〜64 文字 |
| `version` `source` `license` | 空でない文字列（登録後に一覧で確認できる） |
| `kind` | `plugin` / `exe` / `http` のいずれか |
| `input_type` `output_type` | 型名。隣り合う段階の出力型と入力型が一致しない構成は `run_pipeline` が拒否する |
| `timeout_seconds` | 有限で正、上限 3600 秒以下 |
| `settings` | 項目（`name`・`type`・任意の `default`）の配列。型は `int` `float` `str` `bool` |

`describe()` は上記を JSON へ変換できる辞書で返します。設定項目は名前・型・既定値（ある場合）を並べます。

## 設定の検証規則

- 未知の設定名は拒否する。
- `bool` は `int` として扱わない。`float` 型は `int` も受け付けるが、NaN・無限大・巨大整数は拒否する。
- 既定値のない項目は呼び出し時に必ず指定する。

## 段階実行（run_pipeline）

`run_pipeline` は次の順に動きます。

1. 段階が空、作業ディレクトリが存在しない、未登録の処理器名がある場合は `PostProcessorRuntimeError` を投げる（構成の誤り）。
2. `validate_chain` で入出力型の繋がりを確認する。不一致も `PostProcessorRuntimeError`。
3. 段階ごとに `作業ディレクトリ/NN_処理器名.拡張子` へ出力し、それを次段の入力にする。
4. 各段階は `run_safely` で実行する。`run_safely` は、例外・`ProcessResult` 以外の戻り値を失敗にし、成功なのに出力ファイルが無ければ失敗にする。
5. 失敗した段階で止め、`PipelineRun(ok=False, steps=...)` を返す。残りの段階は実行しない。

処理器の失敗は `PipelineRun` の失敗として返ります。例外は構成の誤りに限られ、実行時の失敗は Core へ伝播しません。

## exe 外部 Processor（ExecutableProcessor）

起動の契約は次のとおりです。

- `argv`（先頭が実行ファイル）を明示して起動する。`shell` は使わない。
- 起動コマンドは `argv + --input <入力> --output <出力> --settings-json <設定JSON>` とする。
- 標準入力は閉じる（`DEVNULL`）。標準出力・標準エラーは取り込む。
- 宣言された `timeout_seconds` を超えたら子プロセスを kill し、`タイムアウトしました` の失敗にする。
- `cancel()` は実行中の子プロセスを kill する。キャンセルされた処理は失敗にする。
- 終了コードが 0 以外なら失敗にする。失敗理由には標準エラーの末尾 500 文字を含める。
- 起動できない（実行ファイルが無い等）場合は `起動に失敗しました` の失敗にする。
- ユーザー環境の Python や venv は暗黙に使わない。どの実行ファイルを使うかは呼び出し側が `argv` で決める。
- `argv` が空、または空でない文字列以外を含む場合は、構成の誤りとして `PostProcessorRuntimeError` を投げる。

## HTTP 外部 Processor（HttpProcessor）

HTTP API の契約は次のとおりです。

| エンドポイント | 要求 | 応答 |
| --- | --- | --- |
| `GET /health` | なし | 200 なら利用可能 |
| `POST /process` | `{"input_path", "output_path", "settings"}` の JSON | `{"ok": bool, "warnings": [文字列], "error": 文字列}` |
| `POST /cancel` | `{}` | 応答は無視する（失敗も無視する） |

- 接続先は `base_url` で明示する。`http` / `https` 以外や、ホストの無い URL は構成の誤りとして拒否する。
- 環境変数のプロキシ（`HTTP_PROXY` 等）は使わない。`ProxyHandler({})` の opener だけで通信する。
- `process` のタイムアウトは宣言された `timeout_seconds` を使う。`health` と `cancel` は 5 秒とする。
- 応答本文は最大 1 MiB まで読む。超えた場合は失敗にする。
- 応答が JSON でない、`ok` が無い、`warnings` が文字列の配列でない場合は失敗にする。
- `ok` が false の場合は、応答の `error` を失敗理由にする。
- キャンセル済みの処理は、応答が届いても成功として採用しない。
- 通信失敗・HTTP エラー・タイムアウトはすべて失敗結果にする。

## 処理失敗の返し方

| 事象 | 返し方 |
| --- | --- |
| 設定が契約に合わない | `ProcessResult(ok=False)`（`設定が不正です`） |
| 処理中の例外 | `ProcessResult(ok=False)`（`処理中に例外が発生しました`） |
| 外部プロセスの失敗・タイムアウト・キャンセル | `ProcessResult(ok=False)` |
| HTTP の失敗・タイムアウト・不正な応答 | `ProcessResult(ok=False)` |
| 成功なのに出力ファイルが無い | `run_safely` が `ProcessResult(ok=False)` にする |
| 戻り値が `ProcessResult` でない | `run_safely` が `ProcessResult(ok=False)` にする |
| 登録・段階構成の誤り | `PostProcessorRuntimeError`（呼び出し側の誤りとして例外） |

Core へ伝えるのは `PostProcessorRuntimeError`（構成の誤り）だけです。処理の失敗は、例外ではなく結果の値で返します。

## 登録（Core 変更なし）

`ProcessorRegistry` は次を提供します。

- `register(processor)`: `PostProcessor` の実装だけを受け付け、同名の処理器があれば拒否する。
- `unregister(name)`: 登録済みの処理器を取り除く。未登録なら拒否する。
- `get(name)`: 名前で処理器を返す。未登録なら拒否する。
- `describe()`: 登録順に各処理器の宣言を返す。

処理器を追加するには、呼び出し側が `PostProcessor` の実装を `register` するだけです。Core の段階列処理や `run_pipeline` を変更しません。

## 標準 Processor との混在

標準（`CallablePostProcessor`）と外部（exe・HTTP）は、同じ `PipelineStep` 列に並べられます。

```
steps = [
    PipelineStep("標準の処理器名"),
    PipelineStep("exe の処理器名", {"strength": 0.5}),
    PipelineStep("HTTP の処理器名"),
]
```

- 標準の処理は関数 `(input_path, output_path, settings) -> None` として書き、出力ファイルを作る責任を持つ。
- 段階の順序と型の繋がりは、宣言（`input_type` / `output_type`）だけで判断する。実装の種類では判断しない。

## テスト用フィクスチャの扱い

`tests/fixtures/post_processor/` の `copy_exe_processor.py` と `copy_http_server.py` は、契約を確かめるための代表実装です。入力を出力へ写し、`|exe` や `|http` を追記するだけの処理です。製品には同梱せず、テストからだけ起動します。実際の画像処理などの Processor は、この契約に従って別途実装します。

## 未対応・後続

| 項目 | 状態 |
| --- | --- |
| `kind = plugin` | 宣言の検証だけ対応する。実行器（`PostProcessor` の実装）は未実装 |
| HTTP タイムアウト時の相手側停止 | 呼び出し側の失敗として返す。相手へ `/cancel` は送らない（後続で検討） |
| 実 ComfyUI・A1111 などでの動作確認 | 未確認。本設計はテスト用フィクスチャでの確認に限る |
| 製品の Processor 実装 | 範囲外。本基盤の契約に従って個別に作る |
