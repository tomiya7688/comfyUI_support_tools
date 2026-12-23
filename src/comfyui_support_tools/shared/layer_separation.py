from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# 観測値・成分の許容範囲の下限と上限（正規化済みの輝度・色）
VALUE_MIN = 0.0
VALUE_MAX = 1.0
# 数値誤差として許容する範囲外の量
TOLERANCE = 1e-6
# alpha blend の逆算で割り算を許す最小のalpha（これ未満は成分を一意に決められない）
ALPHA_EPSILON = 1e-6

AlphaLike = float | np.ndarray


# {
#   責務: [LayerSplit: 分解で得た成分と、観測との残差を保持する]
#   フィールド: [component: 分解した成分（[0,1]の float64 配列）, residual: 観測から合成結果を引いた残差（観測と同じ形状）]
#   処理: []
# }
@dataclass(frozen=True)
class LayerSplit:
    component: np.ndarray
    residual: np.ndarray


# {
#   責務: [validate_layer_array: 観測または成分を、形状と値範囲を検証した float64 配列として返す]
#   処理: [1: ndarrayとfloat dtypeを確認する, 2: 空・次元・チャンネル数を確認する, 3: 有限値かつ[0,1]の範囲か確認する, 4: float64配列を返す]
#   引数: [value: 検証対象の配列, name: エラー表示用の名前]
#   戻り値: [array: float64 の検証済み配列（形状は (H, W) または (H, W, C)）]
# }
def validate_layer_array(value: object, name: str) -> np.ndarray:
    if not isinstance(value, np.ndarray):
        raise TypeError(f"{name} は numpy.ndarray である必要があります: {type(value).__name__}")
    if value.dtype.kind != "f":
        raise TypeError(f"{name} は浮動小数点 dtype である必要があります: {value.dtype}")
    if value.ndim not in (2, 3):
        raise ValueError(
            f"{name} の次元は 2 (H, W) または 3 (H, W, C) である必要があります: ndim={value.ndim}"
        )
    if value.size == 0 or any(dim == 0 for dim in value.shape):
        raise ValueError(f"{name} は空配列にできません: shape={value.shape}")
    if value.ndim == 3 and value.shape[2] not in (1, 3):
        raise ValueError(
            f"{name} のチャンネル数は 1 または 3 である必要があります: C={value.shape[2]}"
        )
    data = value.astype(np.float64, copy=True)
    if not np.all(np.isfinite(data)):
        raise ValueError(f"{name} に NaN または無限大が含まれます")
    if np.any(data < VALUE_MIN - TOLERANCE) or np.any(data > VALUE_MAX + TOLERANCE):
        raise ValueError(f"{name} の値は [{VALUE_MIN}, {VALUE_MAX}] の範囲である必要があります")
    # 許容誤差内の端数を範囲内へ丸める
    return np.clip(data, VALUE_MIN, VALUE_MAX)


# {
#   責務: [_expand_alpha: alphaを層の形状に合わせて検証し、合成に使える形にする]
#   処理: [1: スカラーならそのまま返す, 2: 検証のためfloat配列にする, 3: (H, W)のalphaは最後の軸を足して層と揃える, 4: 形状と値範囲を確認する]
#   引数: [alpha: 不透明度（スカラー、(H, W)、または層と同じ形状）, layer_shape: 層の形状]
#   戻り値: [alpha_expanded: 層と放送可能なalpha]
# }
def _expand_alpha(alpha: AlphaLike, layer_shape: tuple[int, ...]) -> AlphaLike:
    if np.ndim(alpha) == 0:
        scalar = float(alpha)
        if (
            not np.isfinite(scalar)
            or scalar < VALUE_MIN - TOLERANCE
            or scalar > VALUE_MAX + TOLERANCE
        ):
            raise ValueError(
                f"alpha は [{VALUE_MIN}, {VALUE_MAX}] の範囲である必要があります: {scalar}"
            )
        return float(np.clip(scalar, VALUE_MIN, VALUE_MAX))
    if not isinstance(alpha, np.ndarray) or alpha.dtype.kind != "f":
        raise TypeError("alpha は浮動小数点の numpy.ndarray またはスカラーである必要があります")
    expanded = alpha
    # 3次元の層だけ、(H, W) と (H, W, 1) のalphaを許す（2次元の層では (H, W, 1) を形状不一致にする）
    if len(layer_shape) == 3 and alpha.shape == layer_shape[:2]:
        # (H, W) のalphaは全チャンネルに同じ値を適用する
        expanded = alpha[..., np.newaxis]
    allowed_shapes = (layer_shape,)
    if len(layer_shape) == 3:
        allowed_shapes = (layer_shape, layer_shape[:2] + (1,))
    if expanded.shape not in allowed_shapes:
        raise ValueError(
            f"alpha の形状が層と一致しません: alpha={alpha.shape}, layer={layer_shape}"
        )
    data = expanded.astype(np.float64, copy=True)
    if not np.all(np.isfinite(data)):
        raise ValueError("alpha に NaN または無限大が含まれます")
    if np.any(data < VALUE_MIN - TOLERANCE) or np.any(data > VALUE_MAX + TOLERANCE):
        raise ValueError(f"alpha は [{VALUE_MIN}, {VALUE_MAX}] の範囲である必要があります")
    return np.clip(data, VALUE_MIN, VALUE_MAX)


# {
#   責務: [compose_alpha_blend: 上層と下層を不透明度で合成し、観測モデルの順方向を計算する]
#   処理: [1: 両層を検証する, 2: 形状一致とalphaを確認する, 3: alpha加重和を計算する]
#   引数: [top: 上層の配列, bottom: 下層の配列, alpha: 上層の不透明度（スカラーまたは(H, W)・層と同形状）]
#   戻り値: [observed: 合成結果（[0,1]のfloat64配列）]
# }
def compose_alpha_blend(top: np.ndarray, bottom: np.ndarray, alpha: AlphaLike) -> np.ndarray:
    top_data = validate_layer_array(top, "top")
    bottom_data = validate_layer_array(bottom, "bottom")
    if top_data.shape != bottom_data.shape:
        raise ValueError(
            f"top と bottom の形状が一致しません: {top_data.shape} != {bottom_data.shape}"
        )
    alpha_data = _expand_alpha(alpha, top_data.shape)
    observed = alpha_data * top_data + (1.0 - alpha_data) * bottom_data
    return np.clip(observed, VALUE_MIN, VALUE_MAX)


# {
#   責務: [decompose_alpha_blend: 観測と既知の下層・不透明度から上層成分を逆算する]
#   処理: [1: 観測と下層を検証する, 2: alphaが十分大きいか確認する, 3: 上層を逆算して[0,1]へ丸める, 4: 合成し直した残差を計算する]
#   引数: [observed: 観測配列, bottom: 既知の下層配列, alpha: 上層の不透明度（alpha ≥ ALPHA_EPSILON が必要）]
#   戻り値: [split: 上層成分と残差を持つ LayerSplit]
# }
def decompose_alpha_blend(observed: np.ndarray, bottom: np.ndarray, alpha: AlphaLike) -> LayerSplit:
    observed_data = validate_layer_array(observed, "observed")
    bottom_data = validate_layer_array(bottom, "bottom")
    if observed_data.shape != bottom_data.shape:
        raise ValueError(
            f"observed と bottom の形状が一致しません: {observed_data.shape} != {bottom_data.shape}"
        )
    alpha_data = _expand_alpha(alpha, observed_data.shape)
    alpha_full = np.broadcast_to(alpha_data, observed_data.shape)
    if np.any(alpha_full < ALPHA_EPSILON):
        raise ValueError(f"alpha が {ALPHA_EPSILON} 未満の画素では上層成分を一意に決められません")
    recovered = (observed_data - (1.0 - alpha_full) * bottom_data) / alpha_full
    component = np.clip(recovered, VALUE_MIN, VALUE_MAX)
    residual = observed_data - compose_alpha_blend(component, bottom_data, alpha_data)
    return LayerSplit(component=component, residual=residual)


# {
#   責務: [compose_additive: 透過成分と反射成分を加算し、表示範囲内の観測を計算する]
#   処理: [1: 両成分を検証する, 2: 形状一致を確認する, 3: 加算する, 4: 表示範囲外なら例外にする]
#   引数: [transmission: 透過成分の配列, reflection: 反射成分の配列]
#   戻り値: [observed: 加算結果（[0,1]のfloat64配列）]
# }
def compose_additive(transmission: np.ndarray, reflection: np.ndarray) -> np.ndarray:
    transmission_data = validate_layer_array(transmission, "transmission")
    reflection_data = validate_layer_array(reflection, "reflection")
    if transmission_data.shape != reflection_data.shape:
        raise ValueError(
            f"transmission と reflection の形状が一致しません: {transmission_data.shape} != {reflection_data.shape}"
        )
    summed = transmission_data + reflection_data
    if np.any(summed > VALUE_MAX + TOLERANCE):
        raise ValueError("加算結果が表示範囲 [0, 1] を超えます")
    return np.clip(summed, VALUE_MIN, VALUE_MAX)


# {
#   責務: [decompose_additive: 観測から推定した反射成分を引いて透過成分を求める]
#   処理: [1: 観測と反射推定を検証する, 2: 差を計算して[0,1]へ丸める, 3: 加算で合成し直した残差を計算する]
#   引数: [observed: 観測配列, reflection_estimate: 反射成分の推定配列]
#   戻り値: [split: 透過成分と残差を持つ LayerSplit]
# }
def decompose_additive(observed: np.ndarray, reflection_estimate: np.ndarray) -> LayerSplit:
    observed_data = validate_layer_array(observed, "observed")
    reflection_data = validate_layer_array(reflection_estimate, "reflection_estimate")
    if observed_data.shape != reflection_data.shape:
        raise ValueError(
            f"observed と reflection_estimate の形状が一致しません: {observed_data.shape} != {reflection_data.shape}"
        )
    transmission = np.clip(observed_data - reflection_data, VALUE_MIN, VALUE_MAX)
    residual = observed_data - transmission - reflection_data
    return LayerSplit(component=transmission, residual=residual)
