# Zipper (bundled 7-Zip and executable resolution)

[日本語](../../zipper/README.md)

## Summary

The plan is to bundle the 7-Zip used by Zipper in the distribution, so that installing 7-Zip on the user's PC is not required. Users can also replace it with any 7-Zip console executable. Executable resolution is separated from the UI and implemented in steps as pure logic. Stage 1 of Issue #226 implements only the resolution order, candidate path building, and the validation result types.

## Resolution order

1. Custom path (the executable set by the user)
2. Bundled 7-Zip (the 7-Zip console executable in the distribution)
3. Existing installation (migration period only; included as a candidate only when the policy allows it)
4. Unavailable (an explicit error)

When the custom path is invalid, resolution stops by default and does not silently move on to another candidate. Only when the policy allows it does resolution fall back to the bundled version, and it always reports the invalid custom path.

## Stages

| Stage | Content | Status |
| --- | --- | --- |
| Stage 1 | Resolution order, candidate path building, validation result types (pure logic) | Implemented on this page |
| Later | Placement and download of the bundled binary, external process launch, version detection, connection to the Zipper UI and settings, bundling into PyInstaller onedir | Out of scope |

## Related

- Stage 1 details: [7-Zip executable resolution (pure logic)](seven_zip_resolution.md)
- Issue: #226 (P2)
- Parent: there is no separate Zipper parent page yet, so this page also serves as the parent

(The Japanese page is canonical. This English page follows it.)
