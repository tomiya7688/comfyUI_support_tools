# 7-Zip executable resolution (pure logic)

[日本語](../../zipper/seven_zip_resolution.md)

## Summary

This is pure logic that builds the candidate paths for the 7-Zip executable used by Zipper and decides which candidate to use, following the resolution order. The caller injects the file-existence check as a function. The module itself does not touch the file system, subprocess, or GUI. The implementation is `shared/zipper/seven_zip_resolver.py`.

## Candidate building: build_candidates

| Argument | Meaning |
| --- | --- |
| `custom_path` | Executable specified by the user. Surrounding whitespace is removed; an empty value is not a candidate |
| `bundled_path` | Path of the bundled version. None means no candidate |
| `legacy_system_path` | Path of an existing installation. It becomes a candidate only when the policy allows it |
| `policy` | `SevenZipResolutionPolicy` |

The candidate order is fixed: custom path, bundled version, existing installation.

`bundled_executable_path(app_dir)` builds the bundled path. It joins `tools/7zip/7z.exe` under `app_dir` and returns a Windows-style path that keeps spaces and Japanese characters. The exact layout in the distribution, and whether `7zr.exe` is adopted, will be decided in a later stage.

## Policy: SevenZipResolutionPolicy

| Field | Default | Meaning |
| --- | --- | --- |
| `fallback_to_bundled_on_invalid_custom` | false | Whether to move on to the bundled version when the custom path is invalid. When false, resolution stops |
| `allow_legacy_system_fallback` | false | Whether an existing installation is included as a candidate during the migration period |

## Resolution: resolve_seven_zip

`resolve_seven_zip(candidates, is_available, policy)` checks the candidates in order with `is_available(path)`. It stops at the first usable candidate.

| Status | Condition | Selected | Message |
| --- | --- | --- | --- |
| `resolved` | A usable candidate was found | That candidate | Empty, unless the custom path was invalid and resolution moved on; then it names the invalid custom path |
| `invalid_custom` | The custom path is invalid and the policy does not allow moving to the bundled version | None | Names the invalid custom path. The bundled version is not checked |
| `unavailable` | All candidates were exhausted | None | States that no usable executable exists; also names the custom path if it was invalid |

The checks are kept in order as `SevenZipCandidateCheck` (candidate and availability) entries in `SevenZipResolution.checks`.

## Out of scope

- Placement, download, or replacement of the bundled binary.
- External process launch and version retrieval. Data for version, path, and status display will be added later.
- The Zipper UI and the custom path setting in Global Settings. The UI must not search for paths directly.
- Bundling into PyInstaller onedir, and adding THIRD_PARTY_NOTICES and license documents.
- Automatic update of a user-specified 7-Zip, and fetching over the network.
- Unifying other archive backends.

## Related

- Parent page: [Zipper (bundled 7-Zip and executable resolution)](README.md)
- Tests: `tests/test_zipper_seven_zip_resolver.py`
