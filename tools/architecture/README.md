# Architecture checks

Two complementary checks protect different boundaries.

## Packaged application boundary

`app_boundary_check.py` enforces the distribution rule that packaged apps/services may live in the same one-dir folder, but must not share Python runtimes or internal implementation details.

Allowed communication is through explicit process boundaries and APIs (for example HTTP/WebSocket). Packaged sibling executables may be started directly.

The rules (ARCH000–ARCH006) and their known limits are listed in `tests/tools/architecture/README.md`. ARCH006 blocks `sys.path` / `site.addsitedir` additions of another environment's venv or site-packages. ARCH003 also covers PATH Python in `os.system`, `os.popen`, and `shell=True` command strings.

ARCH005 (#446) also follows a `venv_python(...)` result or a `Scripts/python.exe` path through variables, split path assignments, and helper calls whose name does not indicate launching (for example `build_cmd(...)`). Results of `packaged_executable(...)` are allowed. Known violations (for example #129 `embedded_start_webui.py`) are recorded in the baseline with a reason (#129 / #446).

ARCH005 (#446) は、`venv_python(...)` の結果や `Scripts/python.exe` のパスを、変数・分けた代入・起動を表さない名前の組み立て関数の戻り値を通して追跡します。`packaged_executable(...)` の結果は許可します。既知の違反（例: #129 の `embedded_start_webui.py`）は、理由（#129 / #446）を付けて baseline に記録します。

Run:

```bash
python tools/architecture/app_boundary_check.py
```

## UPD application structure

`upd_check.py` applies the UPD Commander rules to new code under
`src/comfyui_support_tools/applications/`.

It currently blocks:
- `UPD101`: invalid layer/role imports, including UI -> Data direct dependency
- `UPD102`: direct import of another Application's internal implementation
- `UPD201`: loops inside Commander
- `UPD202`: calculations inside Commander
- `UPD203`: direct IO/API/subprocess work inside Commander

Legacy `scripts/` is intentionally outside this strict UPD scan. Migration is incremental.

Run:

```bash
python tools/architecture/upd_check.py
```

The completion gate runs both architecture checks automatically.
