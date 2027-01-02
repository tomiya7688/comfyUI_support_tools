"""Style Analyzer 第1段階: 画像の描画特徴量を計算する純粋関数群（モデル推論・GPU・外部APIを使わない）。"""

from __future__ import annotations

import numpy as np

# 輝度変換係数（ITU-R BT.601）
_LUMA_WEIGHTS = np.array([0.299, 0.587, 0.114], dtype=np.float64)
# 輝度勾配の大きさがこの値以上なら「線（エッジ）」とみなす（0〜255スケール）
_EDGE_GRADIENT = 48.0
# 輝度勾配の大きさがこの値未満なら「平坦」とみなす（0〜255スケール）
_FLAT_GRADIENT = 4.0
# 平均絶対残差をこの値で割って0〜1に正規化する（テクスチャ量のスケール）
_TEXTURE_SCALE = 32.0
# 入力画像の最小辺長（勾配計算に必要な最小値）
_MIN_SIDE = 3
# 特徴量の名前と値の区分（軸名）
AXIS_LINE = "line"
AXIS_SHADING = "shading"
AXIS_MEDIUM = "medium"
AXIS_PALETTE = "palette"


# {
# 責務: [ _validate_image: 入力画像がuint8のグレースケール/RGB/RGBA配列かを検証する ]
# 処理: [ 1: ndarrayかとdtypeがuint8かを確認する, 2: 次元と辺長が条件を満たすかを確認する ]
# 引数: [ image: 検証対象の画像配列 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型・次元・辺長・チャンネル数が不正な場合 ]
# }
def _validate_image(image: np.ndarray) -> None:
    if not isinstance(image, np.ndarray):
        raise ValueError("imageはnumpy配列で指定してください")
    if image.dtype != np.uint8:
        raise ValueError(f"imageのdtypeはuint8で指定してください: {image.dtype}")
    if image.ndim == 2:
        height, width = image.shape
    elif image.ndim == 3 and image.shape[2] in (3, 4):
        height, width = image.shape[:2]
    else:
        raise ValueError(f"imageは(H, W)または(H, W, 3|4)で指定してください: {image.shape}")
    if height < _MIN_SIDE or width < _MIN_SIDE:
        raise ValueError(f"imageの各辺は{_MIN_SIDE}px以上で指定してください: {height}x{width}")


# {
# 責務: [ _to_rgb: 入力画像をRGB（float64, 0〜255）へ揃える ]
# 処理: [ 1: グレースケールは3チャンネルへ複製する, 2: RGBAはアルファを捨ててRGBだけを使う, 3: float64へ変換する ]
# 引数: [ image: 検証済みの画像配列 ]
# 戻り値: [ np.ndarray: shapeが(H, W, 3)のfloat64配列 ]
# 補足: [ アルファ情報は描画特徴の対象外として捨てる ]
# }
def _to_rgb(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        rgb = np.repeat(image[:, :, np.newaxis], 3, axis=2)
    else:
        rgb = image[:, :, :3]
    return rgb.astype(np.float64)


# {
# 責務: [ _gradient_magnitude: 輝度の勾配の大きさを画素ごとに求める ]
# 処理: [ 1: 横方向と縦方向の差分を求める, 2: 共通の範囲に揃えて二乗和の平方根を取る ]
# 引数: [ luma: (H, W)の輝度配列 ]
# 戻り値: [ np.ndarray: shapeが(H-1, W-1)の勾配の大きさ配列（0〜255スケール） ]
# }
def _gradient_magnitude(luma: np.ndarray) -> np.ndarray:
    grad_x = np.diff(luma, axis=1)[:-1, :]
    grad_y = np.diff(luma, axis=0)[:, :-1]
    return np.sqrt(grad_x * grad_x + grad_y * grad_y)


# {
# 責務: [ _texture_level: 3x3平均との残差からテクスチャ量を0〜1で求める ]
# 処理: [ 1: 端を複製して3x3平均を作る, 2: 輝度と平均の差の絶対値を平均する, 3: _TEXTURE_SCALEで割って1以下に丸める ]
# 引数: [ luma: (H, W)の輝度配列 ]
# 戻り値: [ float: 0〜1のテクスチャ量 ]
# }
def _texture_level(luma: np.ndarray) -> float:
    padded = np.pad(luma, 1, mode="edge")
    height, width = luma.shape
    total = np.zeros_like(luma)
    for dy in range(3):
        for dx in range(3):
            total += padded[dy : dy + height, dx : dx + width]
    residual = np.abs(luma - total / 9.0)
    return float(min(1.0, residual.mean() / _TEXTURE_SCALE))


# {
# 責務: [ _mean_saturation: RGB画素のHSV彩度の平均を0〜1で求める ]
# 処理: [ 1: 各画素の最大値と最小値の差を最大値で割る, 2: 最大値が0の画素は彩度0とする, 3: 全画素の平均を取る ]
# 引数: [ rgb: (H, W, 3)のfloat64配列（0〜255） ]
# 戻り値: [ float: 0〜1の平均彩度 ]
# }
def _mean_saturation(rgb: np.ndarray) -> float:
    max_channel = rgb.max(axis=2)
    min_channel = rgb.min(axis=2)
    safe_max = np.where(max_channel > 0, max_channel, 1.0)
    saturation = np.where(max_channel > 0, (max_channel - min_channel) / safe_max, 0.0)
    return float(saturation.mean())


# {
# 責務: [ _unique_color_ratio: 画像に現れる異なる色の数を画素数で割った比率を求める ]
# 処理: [ 1: RGBを1つの整数へ詰める, 2: 異なる値の数を数える, 3: 画素数で割る ]
# 引数: [ rgb: (H, W, 3)のfloat64配列（0〜255） ]
# 戻り値: [ float: 0より大きく1以下の比率 ]
# }
def _unique_color_ratio(rgb: np.ndarray) -> float:
    channels = rgb.astype(np.int64).reshape(-1, 3)
    packed = (channels[:, 0] << 16) | (channels[:, 1] << 8) | channels[:, 2]
    return float(np.unique(packed).size / packed.size)


# {
# 責務: [ compute_style_features: 画像1枚から線・陰影・画材・色数の描画特徴量を0〜1で計算する ]
# 処理: [ 1: 入力を検証する, 2: RGBへ揃えて輝度を求める, 3: 勾配の大きさから線と陰影の比率を求める, 4: 彩度・テクスチャ・色数を求める, 5: 軸ごとの辞書にまとめる ]
# 引数: [ image: uint8配列。(H, W)のグレースケール、(H, W, 3)のRGB、(H, W, 4)のRGBA（アルファは無視） ]
# 戻り値: [ dict: {"line": {"edge_ratio": float}, "shading": {"flat_ratio": float, "soft_gradient_ratio": float}, "medium": {"saturation_mean": float, "texture_level": float}, "palette": {"unique_color_ratio": float}} ]
# エラー: [ ValueError: 入力の型・次元・辺長・dtypeが不正な場合 ]
# 副作用: [ 入力配列は変更しない ]
# 補足: [ 内容（何が写っているか）は扱わず、描画の特徴だけを返す。同じ入力なら常に同じ結果になる ]
# }
def compute_style_features(image: np.ndarray) -> dict[str, dict[str, float]]:
    _validate_image(image)
    rgb = _to_rgb(image)
    luma = rgb @ _LUMA_WEIGHTS
    magnitude = _gradient_magnitude(luma)
    total = float(magnitude.size)
    flat_ratio = float(np.count_nonzero(magnitude < _FLAT_GRADIENT) / total)
    edge_ratio = float(np.count_nonzero(magnitude >= _EDGE_GRADIENT) / total)
    soft_ratio = float(
        np.count_nonzero((magnitude >= _FLAT_GRADIENT) & (magnitude < _EDGE_GRADIENT)) / total
    )
    return {
        AXIS_LINE: {"edge_ratio": edge_ratio},
        AXIS_SHADING: {"flat_ratio": flat_ratio, "soft_gradient_ratio": soft_ratio},
        AXIS_MEDIUM: {
            "saturation_mean": _mean_saturation(rgb),
            "texture_level": _texture_level(luma),
        },
        AXIS_PALETTE: {"unique_color_ratio": _unique_color_ratio(rgb)},
    }


# {
# 責務: [ select_style_features: 特徴量のうち閾値以上の項目だけを残す ]
# 処理: [ 1: 閾値が0以上1以下かを確認する, 2: 各軸の項目を走査する, 3: 値が閾値以上の項目だけを新しい辞書へ入れる ]
# 引数: [ features: compute_style_featuresの戻り値, threshold: 採用する最小値（0〜1） ]
# 戻り値: [ dict: 軸ごとに閾値以上の項目だけを残した辞書（空の軸は含めない） ]
# エラー: [ ValueError: thresholdが数値でない、または0〜1の範囲外の場合 ]
# 補足: [ 入力のfeaturesは変更しない。閾値を上げると出力に残る項目が減る ]
# }
def select_style_features(
    features: dict[str, dict[str, float]], threshold: float
) -> dict[str, dict[str, float]]:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError("thresholdは数値で指定してください")
    if not 0.0 <= float(threshold) <= 1.0:
        raise ValueError(f"thresholdは0〜1の範囲で指定してください: {threshold}")
    selected: dict[str, dict[str, float]] = {}
    for axis, items in features.items():
        kept = {name: value for name, value in items.items() if value >= threshold}
        if kept:
            selected[axis] = kept
    return selected
