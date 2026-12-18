# Architecture checks

Two complementary checks protect different boundaries.

## Packaged application boundary

`app_boundary_check.py` enforces the distribution rule that packaged apps/services may live in the same one-dir folder, but must not share Python runtimes or internal implementation details.

Allowed communication is through explicit process boundaries and APIs (for example HTTP/WebSocket). Packaged sibling executables may be started directly.

The rules (ARCH000–ARCH006) and their known limits are listed in `tests/tools/architecture/README.md`. ARCH006 blocks `sys.path` / `site.addsitedir` additions of another environment's venv or site-packages. ARCH003 also covers PATH Python in `os.system`, `os.popen`, and `shell=True` command strings.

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
