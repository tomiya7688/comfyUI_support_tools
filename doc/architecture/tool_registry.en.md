# Tool / Settings Registry (Issue #447 Stage 1)

## Summary
This defines a pure data model in which each tool's stable ID, label key, enabled state, and settings keys are written once in one place (`ToolEntry`). The implementation lives in `src/comfyui_support_tools/shared/tool_registry.py` and depends on neither the GUI, app.py, nor settings. Duplicates and missing references are returned as `RegistryIssue` data rather than raised as exceptions. Stage 1 covers only pure logic and tests; wiring into the GUI and changes to app.py are later work.

## Related existing change
- PR #524 (partial #447) made `ToolDescriptor` / `TOOL_DESCRIPTORS` in `scripts/tab_catalog.py` the source of truth for legacy tabs, deriving `TAB_CATALOG` and settings IDs.
- `ToolEntry` / `ToolRegistry` in this stage are a separate GUI-independent shared layer. They do not replace #524's `ToolDescriptor` and do not duplicate it. Unifying the two (moving the legacy derivation source to `ToolRegistry`) is later work.

## Data model
- `ToolEntry` (immutable): `id` (stable ID; class or file names are not used as identity), `label_key` (key for looking up a display name; the display string itself is not stored), `enabled` (bool), `settings_keys` (sequence of settings keys; registration order is kept).
- Validation at construction: `id` and `label_key` are non-empty strings, `enabled` is a bool, and `settings_keys` is a sequence of strings (a bare string is rejected). Violations raise `ValueError`.
- `ToolRegistry` (immutable): keeps `entries` in registration order. Construction is refused (`ValueError`) when IDs or settings keys are duplicated.
- Lookup: `find` (None if absent), `get` (`ValueError` if absent), `ids`, `enabled_ids`, `owner_of_settings_key`. UI order follows the registration order of `entries`.
- Changing enabled state: `with_enabled` returns a new registry and leaves the original unchanged.

## Consistency check
- `check_consistency(entries, *, known_label_keys=None, known_settings_keys=None)` returns a tuple of issues (`RegistryIssue`: kind, subject, detail). It never raises.
- Detected kinds: `duplicate_id`, `duplicate_settings_key` (including duplicates within the same tool), `missing_label_key` and `missing_settings_key` (references not in the known sets).
- Passing `None` for a known set skips that reference check. When the GUI or a translation catalog is connected, pass the known sets to run the check.

## Extension
- To add a fake tool, add one `ToolEntry`; it then appears in lookup and passes the check (covered by tests).
- Renaming an ID keeps the settings key unchanged; only the owner ID changes. `settings_keys` is the source of truth for persisted keys.

## Not implemented (remaining work)
- GUI wiring (legacy UI / new GUI): reading the legacy tab list and order from `ToolRegistry`.
- `scripts/app.py` still has a hand-written registration list. A legacy registration adapter is later work.
- Unifying or shrinking `scripts/tab_catalog.py` (#524 `ToolDescriptor`) and `STABLE_SETTINGS_IDS`.
- category, media_kinds, action_id, and migration_state are not held in stage 1.
- Catalogs of known label keys and settings keys are not yet provided.
- Issue #447 completion criteria (a real-world rename regression check and an overall legacy order compatibility check) are not met.

## Tests
- `tests/test_tool_registry.py`: construction validation, registration-order lookup, settings key owner, enabled-state change, rejection of duplicates, consistency issues returned as data, fake tool addition, and owner after rename.
