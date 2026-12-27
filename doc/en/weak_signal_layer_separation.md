# Weak-Signal / Layer Separation Core

[日本語](../weak_signal_layer_separation.md)

Note: the Japanese page [weak_signal_layer_separation.md](../weak_signal_layer_separation.md) is canonical. If the two disagree, Japanese wins.

## Summary
- Purpose: Provide the numeric base for the Weak-Signal / Layer Separation Application (Issue #346), which will be reused for reflection, show-through, and low-contrast recovery. This step adds pure numeric logic for input validation and for composing and decomposing layers.
- Status: Only the numpy-array core is implemented. Image I/O, UI, the Touka adapter, quality evaluation on real data, and OCR integration are left for later.
- Implementation: `src/comfyui_support_tools/shared/layer_separation.py`. Tests: `tests/test_layer_separation_core.py`.
- Determinism: No random numbers are used. The same input always returns the same result.

## Input contract
- Observations and components are floating-point `numpy.ndarray` values with shape `(H, W)` or `(H, W, C)`, where `C` is 1 or 3.
- Values must be finite and in `[0, 1]`. Only fractional overshoot within `TOLERANCE` (1e-6) is clipped back into range.
- Integer dtypes, lists, empty arrays, NaN or infinity, out-of-range values, and invalid dimensions or channel counts raise exceptions (`TypeError` for type, `ValueError` for values and shape).
- Alpha (opacity) is a scalar, an `(H, W)` array, or an array with the layer's shape, limited to `[0, 1]`.

## Component model
| Function | Formula | Output |
| --- | --- | --- |
| `compose_alpha_blend(top, bottom, alpha)` | `observed = α·top + (1−α)·bottom` | Composed image |
| `decompose_alpha_blend(observed, bottom, alpha)` | `top = (observed − (1−α)·bottom) / α` | `LayerSplit` |
| `compose_additive(transmission, reflection)` | `observed = transmission + reflection` | Composed image (out-of-range raises) |
| `decompose_additive(observed, reflection_estimate)` | `transmission = observed − reflection_estimate` | `LayerSplit` |

- Decomposed components are clipped to `[0, 1]`, and `LayerSplit.residual` keeps "observed minus the recomposed result". Large residual pixels show that the known bottom layer or the reflection estimate does not agree with the observation.
- `decompose_alpha_blend` raises for pixels with `α < 1e-6` (`ALPHA_EPSILON`), because the component cannot be determined uniquely there.
- `compose_additive` raises when the sum exceeds 1. It does not clip silently.

## Processing flow
1. Public functions validate inputs with `validate_layer_array` and `_expand_alpha`.
2. Shapes are checked for equality.
3. The formula composes or inverts the layers, and results are clipped to `[0, 1]`.
4. Decomposition computes the residual from the recomposed result and returns it in `LayerSplit`.

## Out of scope
- Image reading and saving, UI, the Touka adapter, the Mode Classifier, and candidate ranking.
- Reflection-removal models (RDNet, DExNet, etc.) and wavelet-based backends.
- Quality evaluation on real data, and output with observed / inferred provenance.
- Video and burst input, and OCR / Inspector integration.

## Related
- Issue #346 (Weak-Signal / Layer Separation Application)
- Issue #14 (Touka runtime), Issue #81 (Multi-Method Ensemble)
