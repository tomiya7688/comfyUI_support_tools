# Alt Access Keys (Mnemonics) Design (Issue #285)

## Summary

This is the design for enabling Alt + character key (mnemonic / access key) operation in the new GUI.
Stage 1 implements, as Tk-independent pure functions, access key assignment, duplicate and reserved-key conflict detection within a scope, display label generation, and key-to-Action-ID resolution.
Wiring to Tk widgets (showing keys on Alt press, applying them to menus, focus movement) is a later stage.
The canonical text is the Japanese version: [アクセスキー設計](../../gui/access_keys.md).

## Stage 1 scope

- Target: `src/comfyui_support_tools/applications/main_gui/ui/processing/access_key_processing.py`
- Included: key normalization, conflict detection, key-to-Action-ID resolution, display labels (underline position or "label(key)" form)
- Not included (later): Tk wiring, showing keys on Alt press, assignment to menus / panels / dialogs, focus management, manual GUI verification

## Assignment policy

- An access key is one ASCII letter or one digit (normalized to uppercase). Function keys such as `F10` and symbols are out of scope.
- Conflict detection runs per scope (for example `menu` or `panel`). The same character may be used in different scopes.
- Two or more definitions with the same key in one scope are reported as `duplicate`.
- Reserved keys are passed by the caller as `reserved`. The default is an empty set; OS convention checks come later.
- Definitions are held as `AccessKeySpec` (scope, action_id, label, access_key, enabled), keeping display text separate from the action identifier. The action_id does not change when the UI language changes.

## Display policy

- If the key character appears in the label, the label is returned with an underline at that position (equivalent to Tk `underline`).
- Otherwise the label is returned as "label(key)". Example: `ファイル` + `F` gives `ファイル(F)`.
- When keys are shown (for example only while Alt is held) is decided in a later GUI stage.

## Resolution policy (follows #225 Architecture)

```text
Keyboard / Alt Event
 -> resolve_access_key(specs, scope, key)
 -> Action ID
 -> UI Commander (same path as mouse operation)
 -> actual Action
```

- Disabled definitions (`enabled=False`) are not resolved.
- If more than one definition in the same scope matches, `ValueError` is raised (conflicts are expected to be rejected beforehand by detection).

## Public API

| Name | Role |
| --- | --- |
| `AccessKeySpec` | Access key definition |
| `normalize_access_key(value)` | Normalizes to one uppercase character; raises `ValueError` if invalid |
| `find_access_key_conflicts(specs, reserved)` | Returns duplicate / reserved conflicts |
| `resolve_access_key(specs, scope, access_key)` | Returns the Action ID, or None if unresolved |
| `display_access_key_label(label, access_key)` | Returns display text and underline position |

## Tests

- `tests/test_access_key_processing.py` (Tk-independent unit tests)
- Manual GUI checks of Alt operation and display with Japanese fonts: not confirmed (later stage).

## Open items (later)

- Assignment to menus (File / Edit / View / Tools / Help) and display on Alt press
- Focus movement to Library / Media Browser / Inspector / Job Queue
- OS-reserved key check (platform-specific conflicts)
- Reflecting disabled / hidden actions in the GUI
