# Weak-Signal / Layer Separation Core（層分離の数値コア）

[English](en/weak_signal_layer_separation.md)

## 要約
- 目的: 反射・裏写り・低コントラスト復元へ横展開する Weak-Signal / Layer Separation Application（Issue #346）の基礎として、層分離の入力検証と、成分の合成・分解を行う純粋な数値ロジックを用意する。
- 現状: 今回は numpy 配列を入力とするコアだけを実装する。画像読込、UI、Touka adapter、実データでの復元品質評価、OCR連携は後続に残す。
- 実装: `src/comfyui_support_tools/shared/layer_separation.py`、テスト: `tests/test_layer_separation_core.py`。
- 決定性: 乱数を使わず、同じ入力からは毎回同じ結果を返す。

## 入力契約
- 観測・成分は `numpy.ndarray` の浮動小数点配列とし、形状は `(H, W)` または `(H, W, C)`（`C` は 1 または 3）とする。
- 値は有限かつ `[0, 1]` の範囲に限る。`TOLERANCE`（1e-6）以内の端数だけ範囲内へ丸める。
- 整数 dtype、リスト、空配列、NaN・無限大、範囲外、次元・チャンネル数の不正は例外にする（型は `TypeError`、値・形状は `ValueError`）。
- alpha（不透明度）はスカラー、`(H, W)`、または層と同じ形状の配列とし、`[0, 1]` に限る。

## 成分モデル
| 関数 | 式 | 出力 |
| --- | --- | --- |
| `compose_alpha_blend(top, bottom, alpha)` | `observed = α·top + (1−α)·bottom` | 合成画像 |
| `decompose_alpha_blend(observed, bottom, alpha)` | `top = (observed − (1−α)·bottom) / α` | `LayerSplit` |
| `compose_additive(transmission, reflection)` | `observed = transmission + reflection` | 合成画像（範囲外は例外） |
| `decompose_additive(observed, reflection_estimate)` | `transmission = observed − reflection_estimate` | `LayerSplit` |

- 分解の結果は `[0, 1]` へ丸め、`LayerSplit.residual` に「観測 − 合成し直した結果」を残す。残差が大きい画素は、既知の下層や反射推定が観測と整合しないことを示す。
- `decompose_alpha_blend` は `α < 1e-6`（`ALPHA_EPSILON`）の画素を一意に決められないため例外にする。
- `compose_additive` は合計が 1 を超える場合を例外にする（黙ってクリップしない）。

## 処理フロー
1. 公開関数が入力を `validate_layer_array` と `_expand_alpha` で検証する。
2. 形状の一致を確認する。
3. 式で合成または逆算し、`[0, 1]` へ丸める。
4. 分解は合成し直した残差を計算して `LayerSplit` で返す。

## 今回の範囲外
- 画像の読込・保存、UI、Touka adapter、Mode Classifier、Candidate ranking。
- 反射除去モデル（RDNet、DExNet など）や wavelet 系 backend。
- 実データでの復元品質評価と、observed / inferred の provenance 付き出力。
- video・burst 入力、OCR / Inspector 連携。

## 関連
- Issue #346（Weak-Signal / Layer Separation Application）
- Issue #14（Touka runtime）、Issue #81（Multi-Method Ensemble）
