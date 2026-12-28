# Post Processor Common Execution Runtime

[日本語](../../post_processor_runtime/README.md)

## Summary

This document defines the common runtime in which standard Post Processors (Python functions) and external Processors (exe and HTTP) are registered and run as one pipeline, all under the same contract (describe, health, process, cancel). A new Processor is added by registration only, and Core (the pipeline runner) is not changed. Processor failures are returned as a failed `ProcessResult`, and no exception is propagated to Core. The representative implementations (`copy_exe_processor.py` and `copy_http_server.py`) are test fixtures and are not shipped in the product.

Implementation scope:

| Area | Implementation |
| --- | --- |
| Common contract, registration, pipeline run | `src/comfyui_support_tools/shared/post_processor_runtime.py` |
| Manifest (Processor declaration and settings validation) | `src/comfyui_support_tools/shared/post_processor_manifest.py` |
| Adapter declaration (kind, input/output type, timeout) | `src/comfyui_support_tools/shared/post_processor_adapter_contract.py` |
| External exe Processor | `src/comfyui_support_tools/shared/post_processor_exe.py` |
| External HTTP Processor | `src/comfyui_support_tools/shared/post_processor_http.py` |
| Tests | `tests/test_post_processor_runtime.py`, `tests/test_post_processor_adapter_contract.py` |
| Test fixtures | `tests/fixtures/post_processor/` (`copy_exe_processor.py`, `copy_http_server.py`) |

## Overall structure

```
Core (caller of the pipeline)
  │  run_pipeline(registry, steps, input_path, work_dir)
  ▼
ProcessorRegistry ── register / unregister / get / describe
  │
  ├─ CallablePostProcessor (standard: Python function)
  ├─ ExecutableProcessor (external: exe launched by argv)
  └─ HttpProcessor (external: calls an HTTP API)
```

Core knows only the common `PostProcessor` contract. Inside a pipeline, the difference between standard and external Processors does not appear.

## Common contract (PostProcessor)

| Member | Role | On failure |
| --- | --- | --- |
| `manifest` (describe) | Returns the Processor declaration, used for capability discovery | The declaration is validated before registration and rejected with `AdapterContractError` |
| `health()` | Returns whether the Processor is usable (default: usable) | Unusable is returned as `ProcessorHealth(ok=False, detail=...)`. No exception is raised |
| `process(request)` | Validates settings, fills defaults, then calls `_execute` | Returns `ProcessResult(ok=False, ...)`. No exception is raised |
| `cancel()` | Requests cancellation of the running process | Communication failures with an external party are ignored |

`process` proceeds in this order:

1. Reset the cancel state. A `cancel` issued before start is cleared when the next `process` begins.
2. `manifest.resolve_settings` rejects unknown settings, type mismatches, and missing required items, and fills defaults. A failure becomes a `設定が不正です` (invalid settings) failed result.
3. Call `_execute`. An exception becomes a `処理中に例外が発生しました` (exception during processing) failed result.

## Manifest (describe)

A manifest is the declaration of one Processor and has the following fields.

| Field | Rule |
| --- | --- |
| `name` | Starts with an ASCII letter, digit, or `_`; may contain `.` and `-`; 1 to 64 characters |
| `version` `source` `license` | Non-empty strings (shown in the list after registration) |
| `kind` | One of `plugin` / `exe` / `http` |
| `input_type` `output_type` | Type names. `run_pipeline` rejects a chain where an adjacent output type does not match the next input type |
| `timeout_seconds` | Finite and positive, at most 3600 seconds |
| `settings` | Array of items (`name`, `type`, optional `default`). Types: `int`, `float`, `str`, `bool` |

`describe()` returns the above as a dictionary convertible to JSON. Setting items list name, type, and default (when present).

## Settings validation rules

- Unknown setting names are rejected.
- `bool` is not treated as `int`. A `float` setting also accepts `int`, but NaN, infinity, and oversized integers are rejected.
- A setting without a default must be given at call time.

## Pipeline run (run_pipeline)

`run_pipeline` works as follows.

1. If the steps are empty, the work directory does not exist, or a processor name is not registered, it raises `PostProcessorRuntimeError` (a configuration error).
2. `validate_chain` checks that input and output types connect. A mismatch also raises `PostProcessorRuntimeError`.
3. Each step writes its output to `work_dir/NN_<processor name><extension>`, which becomes the next step's input.
4. Each step runs through `run_safely`. `run_safely` turns an exception or a non-`ProcessResult` return value into a failure, and turns a success with no output file into a failure.
5. The run stops at the first failed step and returns `PipelineRun(ok=False, steps=...)`. Remaining steps are not run.

Processor failures are returned as a failed `PipelineRun`. Exceptions are limited to configuration errors, so run-time failures do not propagate to Core.

## External exe Processor (ExecutableProcessor)

The launch contract is as follows.

- Launch the declared `argv` (first element is the executable) explicitly. `shell` is not used.
- The command is `argv + --input <input> --output <output> --settings-json <settings JSON>`.
- Standard input is closed (`DEVNULL`). Standard output and standard error are captured.
- If the declared `timeout_seconds` is exceeded, the child process is killed and the result is the failure `タイムアウトしました` (timed out).
- `cancel()` kills the running child process. A cancelled run is a failure.
- A non-zero exit code is a failure. The failure reason includes the last 500 characters of standard error.
- If the process cannot be started (for example, the executable does not exist), the result is the failure `起動に失敗しました` (failed to start).
- The Python or venv of the user's environment is never used implicitly. The caller chooses the executable through `argv`.
- An empty `argv`, or one containing anything other than non-empty strings, raises `PostProcessorRuntimeError` as a configuration error.

## External HTTP Processor (HttpProcessor)

The HTTP API contract is as follows.

| Endpoint | Request | Response |
| --- | --- | --- |
| `GET /health` | None | 200 means usable |
| `POST /process` | JSON `{"input_path", "output_path", "settings"}` | `{"ok": bool, "warnings": [strings], "error": string}` |
| `POST /cancel` | `{}` | Response ignored (failures ignored too) |

- The endpoint is given explicitly as `base_url`. A scheme other than `http` / `https`, or a URL without a host, is rejected as a configuration error.
- Environment proxy variables (such as `HTTP_PROXY`) are not used. Communication goes only through an opener built with `ProxyHandler({})`.
- `process` uses the declared `timeout_seconds`. `health` and `cancel` use 5 seconds.
- The response body is read up to 1 MiB. A larger body is a failure.
- A response that is not JSON, lacks `ok`, or whose `warnings` is not an array of strings is a failure.
- If `ok` is false, the response `error` is used as the failure reason.
- A run that was cancelled is not adopted as a success even if a response arrives.
- Communication failures, HTTP errors, and timeouts all become failed results.

## How processing failures are returned

| Event | How it is returned |
| --- | --- |
| Settings do not match the contract | `ProcessResult(ok=False)` (`設定が不正です`) |
| Exception during processing | `ProcessResult(ok=False)` (`処理中に例外が発生しました`) |
| External process failure, timeout, or cancellation | `ProcessResult(ok=False)` |
| HTTP failure, timeout, or invalid response | `ProcessResult(ok=False)` |
| Success but no output file | `run_safely` turns it into `ProcessResult(ok=False)` |
| Return value is not a `ProcessResult` | `run_safely` turns it into `ProcessResult(ok=False)` |
| Registration or pipeline configuration error | `PostProcessorRuntimeError` (raised as a caller error) |

Only `PostProcessorRuntimeError` (configuration error) is raised to Core. Processing failures are returned as values, not exceptions.

## Registration (no Core change)

`ProcessorRegistry` provides:

- `register(processor)`: accepts only `PostProcessor` implementations and rejects a duplicate name.
- `unregister(name)`: removes a registered Processor. Rejects an unknown name.
- `get(name)`: returns a Processor by name. Rejects an unknown name.
- `describe()`: returns each Processor's declaration in registration order.

To add a Processor, the caller only calls `register` with a `PostProcessor` implementation. Core's pipeline logic and `run_pipeline` are not changed.

## Mixing with standard Processors

Standard (`CallablePostProcessor`) and external (exe and HTTP) Processors can be placed in the same `PipelineStep` list.

```
steps = [
    PipelineStep("standard processor name"),
    PipelineStep("exe processor name", {"strength": 0.5}),
    PipelineStep("HTTP processor name"),
]
```

- A standard step is written as a function `(input_path, output_path, settings) -> None` and is responsible for writing the output file.
- The order of steps and the type connections are decided by the declarations (`input_type` / `output_type`) only, not by the kind of implementation.

## Handling of test fixtures

`copy_exe_processor.py` and `copy_http_server.py` under `tests/fixtures/post_processor/` are representative implementations used to verify the contract. They only copy the input to the output and append `|exe` or `|http`. They are not shipped in the product and are started only from tests. Real Processors, such as image processing, are implemented separately following this contract.

## Unsupported and follow-up items

| Item | Status |
| --- | --- |
| `kind = plugin` | Only declaration validation is supported. No runner (a `PostProcessor` implementation) yet |
| Remote side stop on HTTP timeout | Returned as a caller-side failure. `/cancel` is not sent to the remote side (to be considered later) |
| Operation check on real ComfyUI, A1111, etc. | Not confirmed. This design is verified only with test fixtures |
| Product Processor implementations | Out of scope. Each is implemented individually following this contract |
