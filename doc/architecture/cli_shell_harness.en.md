# CLI Shell / Agent Harness (Stage 1: pure parts)

> Japanese (canonical): [cli_shell_harness.md](cli_shell_harness.md)

## Summary

This implements the pure, dependency-free part of the CLI-Anything-compatible Agent Harness from Issue #317 in `comfyui_support_tools.shared.cli_shell`. It covers command definition and registration, argument validation, machine-readable success and failure envelopes, exit-code mapping, and capability descriptions. Wiring real commands, the REPL, the console entrypoint, PyInstaller packaging, and SKILL.md are later stages.

## Stage 1 scope

| Scope | Status |
| --- | --- |
| Command definitions (`CommandSpec` / `ArgumentSpec`) and registration (`CommandRegistry`) | Implemented |
| Argument validation (unknown arguments, missing required, types, choices, defaults) | Implemented |
| Result envelopes (`build_success` / `build_failure`) and JSON text | Implemented |
| Error codes and exit codes (0/1/2) | Implemented |
| Command descriptions for capabilities (`describe_commands`) | Implemented |
| Connection to real Application APIs, ComfyUI launch, external CLI execution, GUI | Not done (stage 2 onward) |
| `cli-anything-kadoka-tools` entrypoint, REPL, `--json` wiring | Not done (stage 2 onward) |
| Session/state persistence, job integration, SKILL.md, PyInstaller packaging | Not done (later) |

## Responsibilities and placement

- `command_registry.py`: command definition, registration, and argument validation. It holds no business logic.
- `result_envelope.py`: result shape and error codes. It builds the JSON text written to stdout.
- Depends only on the standard library. Later stages will make the CLI a thin layer over Application APIs without duplicating logic.

## Envelope contract

Success:

```json
{"ok": true, "command": "workflow.list", "data": [], "warnings": [], "artifacts": []}
```

Failure (`command` is an additive field; `data` and `artifacts` are omitted):

```json
{"ok": false, "command": "workflow.run", "error": {"code": "BACKEND_UNAVAILABLE", "message": "ComfyUI is not available"}, "warnings": []}
```

- Exit codes: success 0; `INVALID_ARGUMENT` / `UNKNOWN_COMMAND` 2; other failures 1.
- JSON is one line, uses `ensure_ascii=False`, and has stable key order.

## Verification

- `tests/test_cli_shell_contract.py` (unittest) covers registration, argument validation, envelopes, and exit codes.
- Not yet verified: real `--json` output, subprocess CLI launches, and packaged exe behavior. These are planned for stage 2 onward.

## References

- Issue #317 (CLI-Anything-compatible Agent Harness / Shell)
- Upstream: https://github.com/HKUDS/CLI-Anything (Apache-2.0). This stage does not copy upstream code; it targets protocol/UX compatibility only.
