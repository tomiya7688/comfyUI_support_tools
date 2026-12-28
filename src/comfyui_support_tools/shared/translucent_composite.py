from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

# 数値比較の許容誤差（浮動小数点の丸め誤差を吸収する）
_EPS = 1e-6


# {
# 責務: [ CompositeValidation: 半透明合成結果の検証結果を保持する ]
# フィールド: [ value_range_ok: 結果と不透明度が0〜1に収まるか, between_layers_ok: 結果が各画素で前景と背景の間に収まるか, opacity_consistent_ok: 結果から逆算した被覆率が不透明度と一致するか, max_coverage_error: 逆算被覆率と不透明度の最大誤差 ]
# 処理: [ okプロパティで3つの判定がすべて真かを返す ]
# }
@dataclass(frozen=True)
class CompositeValidation:
    value_range_ok: bool
    between_layers_ok: bool
    opacity_consistent_ok: bool
    max_coverage_error: float

    # {
    # 責務: [ ok: 3つの検証項目がすべて合格かを返す ]
    # 処理: [ 1: value_range_ok, between_layers_ok, opacity_consistent_ok の論理積を返す ]
    # 引数: [ なし ]
    # 戻り値: [ bool: すべて合格ならTrue ]
    # }
    @property
    def ok(self) -> bool:
        return self.value_range_ok and self.between_layers_ok and self.opacity_consistent_ok


# {
# 責務: [ _as_image: 前景・背景画像をfloat64の (H, W, C) 配列として検証する ]
# 処理: [ 1: float64へ変換する, 2: 3次元かつ画素数が1以上かを確認する, 3: 有限値かつ0〜1の範囲かを確認する ]
# 引数: [ image: 画像配列, name: エラー表示用の名前 ]
# 戻り値: [ np.ndarray: 検証済みのfloat64配列 ]
# エラー: [ ValueError: 形状が不正、非有限値、または0〜1の範囲外の場合 ]
# }
def _as_image(image: object, name: str) -> np.ndarray:
    arr = np.asarray(image, dtype=np.float64)
    if arr.ndim != 3 or arr.shape[0] == 0 or arr.shape[1] == 0 or arr.shape[2] == 0:
        raise ValueError(f"{name}は (H, W, C) の空でない配列で指定してください: {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name}に非有限値が含まれています")
    if arr.min() < 0.0 or arr.max() > 1.0:
        raise ValueError(f"{name}の値は0〜1の範囲で指定してください")
    return arr


# {
# 責務: [ _as_opacity: 不透明度マップを検証する ]
# 処理: [ 1: float64へ変換する, 2: 指定の (H, W) 形状と一致するかを確認する, 3: 有限値かつ0〜1の範囲かを確認する ]
# 引数: [ opacity: 不透明度マップ, shape: 期待する (H, W) 形状 ]
# 戻り値: [ np.ndarray: 検証済みのfloat64配列 ]
# エラー: [ ValueError: 形状が一致しない、非有限値、または0〜1の範囲外の場合 ]
# }
def _as_opacity(opacity: object, shape: tuple[int, int]) -> np.ndarray:
    arr = np.asarray(opacity, dtype=np.float64)
    if arr.shape != shape:
        raise ValueError(
            f"opacityは前景と同じ (H, W) 形状で指定してください: {arr.shape} != {shape}"
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("opacityに非有限値が含まれています")
    if arr.min() < 0.0 or arr.max() > 1.0:
        raise ValueError("opacityの値は0〜1の範囲で指定してください")
    return arr


# {
# 責務: [ composite_over: 前景を不透明度で背景へPorter-Duff overとして合成する ]
# 処理: [ 1: 前景・背景・不透明度を検証する, 2: 前景と背景の形状一致を確認する, 3: 各画素で a * F + (1 - a) * B を計算する ]
# 引数: [ foreground: 前景の (H, W, C) 配列 (0〜1), background: 背景の (H, W, C) 配列 (0〜1), opacity: 前景の不透明度 (H, W) 配列 (0〜1) ]
# 戻り値: [ np.ndarray: 合成結果の (H, W, C) float64配列 ]
# エラー: [ ValueError: 形状や値の範囲が不正な場合 ]
# 補足: [ 背景は不透明とみなすstraight alphaのover合成。乱数は使わないため同じ入力には常に同じ結果を返す ]
# }
def composite_over(foreground: object, background: object, opacity: object) -> np.ndarray:
    fg = _as_image(foreground, "foreground")
    bg = _as_image(background, "background")
    if fg.shape != bg.shape:
        raise ValueError(f"foregroundとbackgroundの形状が一致しません: {fg.shape} != {bg.shape}")
    alpha = _as_opacity(opacity, fg.shape[:2])[..., np.newaxis]
    # 不透明な背景へのover合成: out = a * F + (1 - a) * B
    return alpha * fg + (1.0 - alpha) * bg


# {
# 責務: [ validate_composite_result: 合成結果が値域・層の間・不透明度の対応を満たすかを検証する ]
# 処理: [ 1: 入力を検証する, 2: 結果と不透明度の値域を確認する, 3: 各画素の結果が前景と背景の間にあるかを確認する, 4: F != B の画素で被覆率 (R - B) / (F - B) を求め不透明度と比較する ]
# 引数: [ result: 検証対象の合成結果 (H, W, C), foreground: 前景 (H, W, C), background: 背景 (H, W, C), opacity: 不透明度 (H, W) ]
# 戻り値: [ CompositeValidation: 各検証項目の判定と被覆率の最大誤差 ]
# エラー: [ ValueError: 形状が一致しない、または入力値が不正な場合 ]
# 補足: [ 被覆率が不透明度と一致することは、不透明度の増加に対して結果が前景へ単調に近づくことと同値 ]
# }
def validate_composite_result(
    result: object,
    foreground: object,
    background: object,
    opacity: object,
) -> CompositeValidation:
    fg = _as_image(foreground, "foreground")
    bg = _as_image(background, "background")
    if fg.shape != bg.shape:
        raise ValueError(f"foregroundとbackgroundの形状が一致しません: {fg.shape} != {bg.shape}")
    alpha = _as_opacity(opacity, fg.shape[:2])
    res = np.asarray(result, dtype=np.float64)
    if res.shape != fg.shape:
        raise ValueError(f"resultの形状が前景と一致しません: {res.shape} != {fg.shape}")

    # 値域: 結果が有限かつ0〜1に収まり、不透明度も0〜1であること
    value_range_ok = bool(
        np.all(np.isfinite(res)) and res.min() >= -_EPS and res.max() <= 1.0 + _EPS
    )

    # 層の間: 各チャンネルの結果が前景と背景の値の範囲内にあること
    lo = np.minimum(fg, bg) - _EPS
    hi = np.maximum(fg, bg) + _EPS
    between_layers_ok = bool(np.all((res >= lo) & (res <= hi)))

    # 被覆率の逆算: F != B のチャンネルだけで (R - B) / (F - B) を求める
    diff = fg - bg
    valid = np.abs(diff) > _EPS
    safe_diff = np.where(valid, diff, 1.0)
    coverage_per_channel = np.where(valid, (res - bg) / safe_diff, 0.0)
    channel_count = valid.sum(axis=-1)
    pixel_mask = channel_count > 0
    if np.any(pixel_mask):
        coverage = coverage_per_channel.sum(axis=-1)[pixel_mask] / channel_count[pixel_mask]
        max_error = float(np.max(np.abs(coverage - alpha[pixel_mask])))
    else:
        # 前景と背景が全画素で同じ場合は被覆率の比較対象がない
        max_error = 0.0
    opacity_consistent_ok = max_error <= 1e-5

    return CompositeValidation(
        value_range_ok=value_range_ok,
        between_layers_ok=between_layers_ok,
        opacity_consistent_ok=opacity_consistent_ok,
        max_coverage_error=max_error,
    )


# {
# 責務: [ is_opacity_monotonic: 昇順の不透明度列に対し、合成結果が前景へ単調に近づくかを検証する ]
# 処理: [ 1: 不透明度列が1つ以上あるかを確認する, 2: 各マップを検証し、画素ごとに昇順かを確認する, 3: 各段階で合成し、前景からの平均絶対距離が増えないかを確認する ]
# 引数: [ foreground: 前景 (H, W, C), background: 背景 (H, W, C), opacity_stack: 昇順に並んだ不透明度マップの列 ]
# 戻り値: [ bool: 全画素で単調性が保たれていればTrue ]
# エラー: [ ValueError: 列が空、形状や値が不正、または不透明度マップが昇順でない場合 ]
# }
def is_opacity_monotonic(
    foreground: object,
    background: object,
    opacity_stack: Sequence[object],
) -> bool:
    if len(opacity_stack) == 0:
        raise ValueError("opacity_stackは1つ以上の不透明度マップを指定してください")
    fg = _as_image(foreground, "foreground")
    maps = [_as_opacity(m, fg.shape[:2]) for m in opacity_stack]
    for prev, cur in zip(maps, maps[1:], strict=False):
        if np.any(cur < prev - _EPS):
            raise ValueError("opacity_stackは画素ごとに昇順で指定してください")

    distances = []
    for m in maps:
        composed = composite_over(fg, background, m)
        # 前景からの平均絶対距離（チャンネル平均）
        distances.append(np.mean(np.abs(composed - fg), axis=-1))
    for prev, cur in zip(distances, distances[1:], strict=False):
        if np.any(cur > prev + _EPS):
            return False
    return True
