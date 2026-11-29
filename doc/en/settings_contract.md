# Processing Settings Contract (separated from GUI state) — #2

[日本語](../gui/settings_contract.md)

## Summary

Each tab keeps its GUI state (Tk variables) apart from the settings passed to processing. Processing settings are immutable, Tkinter-free dataclasses (frozen) in `shared/contracts/<tab>_settings.py`. A tab builds the settings object from its Tk variables in `settings()`, and `run()` uses the snapshot taken at start. Preset keys and their order stay as before.

## Structure

| Part | Location | Role |
| --- | --- | --- |
| Settings contract | `shared/contracts/<tab>_settings.py` | Frozen dataclass with `from_preset(values, current)` and `to_preset()` |
| Generation feature settings | `shared/contracts/feature_settings.py` | Stable feature ID (for example `generation.random_image`) with its values |
| Per-run options | `shared/contracts/feature_option.py` | `FeatureOption` and resolution order (per run > application > global > default OFF) |
| Preset storage | `scripts/widgets/preset_store.py` | Writes `schema_version` as the first key. Reads unversioned legacy presets |
| Pure processing | `scripts/backend/` | No Tkinter, no I/O. Called from tabs |

## Rules

- `from_preset` keeps the value from `current` for missing keys and for keys with the wrong type.
- `to_preset` returns the existing preset keys and types unchanged.
- The preset `schema_version` is currently `1`. Future versions and invalid values (booleans, non-integers, zero or less) are rejected on load.
- Preset names use the same normalisation on save and load, and names that would leave the preset directory are rejected.
- Tabs use Tk variables only for display of input fields. Processing decisions use the settings object.
- Validation, command assembly and result parsing are pure functions in `scripts/backend/` (for example `touka_run_plan.py`, `touka_reference_suggestion.py`, `touka_ranking.py`).

## Status

- Tabs with a processing settings contract: static spec, duplicate line delete, tag delete, zipper, tag replacer, tag splitter, tag to prompt, wildcard checker, brace checker, YouTube downloader, WebP conversion, Ollama prompt, FFmpeg repair, screenshot from movie, movie to text, text merger, flat file copy, video re-encoder, docstring audit, random line picker, body prompt, folder tagger, Touka enhancer (settings, validation and command assembly), random image, random image (img2img), prompt generate, start WebUI.
- Start WebUI has a launch settings contract; argument parsing and command assembly live in `scripts/backend/start_webui_launch.py`. Process start and stop remain in the backend as before.
- The Touka enhancer auto object detection moved its ROI and object preset decisions to `touka_auto_object.py`. OpenCV reading and detection stay in the tab.
- The Touka enhancer preview range calculations (initial values, confirmed values, representative window, score, ROI pixel box) moved to `touka_preview_range.py`. Video reading, Tk dialogs and display stay in the tab.
- The Touka enhancer video lookup is now a single helper, `find_input_video`.
- The Touka enhancer manual ROI selection now computes the normalised ROI from the dragged rectangle in `touka_preview_range.py` (`roi_from_drag`). Canvas drawing and input stay in the tab.
- Not yet done: checks in the real GUI (not possible in the sandbox).
- The three optional Random Image features (NudeNet mosaic, prompt correction, failure isolation) are resolved by `resolve_random_image_options` in `scripts/backend/random_image_options.py`. The resolution order is per-run override (`feature_overrides`), then application override (`application_overrides`), then the saved value (the existing flat preset keys), then the default (all OFF). The generator uses this result when it applies settings. The saved keys are unchanged.
- Not yet connected: hires fix goes through a different path and is out of scope. No GUI or CLI route sets a per-run override yet, so no caller sets one today. The GUI and CLI routes that set an override, and the CLI `--enable-*` exposure, are future work.
- The Random Image prompt correction checkbox now reads its initial value from the generator settings at startup.

## Notes

- A snapshot is taken at start, so changing Tk variables during a run does not affect that run.
- Tk variable initial values are unchanged. Defaults that come from configuration files (such as output folders) are empty strings in the contract.
- GUI behaviour (buttons, saving and loading presets, running) cannot be checked in CI or the sandbox. Please check the migrated tabs in the real application.
