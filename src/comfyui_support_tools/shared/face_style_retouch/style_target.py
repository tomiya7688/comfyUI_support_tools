"""Face Style Retouch の描画スタイル目標（線・塗り・媒体・時代感・情報量）の純粋データ定義。

画像・顔検出・生成モデルを呼ばず、許容値と数値範囲の検証だけを行う。
値の語彙は #64 Style Analyzer の軸に揃えている。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 線の表現。#64 の Line 軸に対応する。
LINE_STYLES = frozenset(
    {"thin_line", "thick_line", "clean_lineart", "rough_sketchy", "soft_line", "sharp_line"}
)
# 塗り・陰影。#64 の Coloring / Shading 軸に対応する。
SHADING_STYLES = frozenset(
    {
        "cel_shading",
        "flat_color",
        "soft_shading",
        "painterly",
        "gradient_heavy",
        "high_contrast_shading",
    }
)
# 描画媒体。#64 の Medium / rendering 軸に対応する。
MEDIUMS = frozenset(
    {"digital_anime", "watercolor_like", "oil_painterly_like", "pencil_like", "ink_like"}
)
# 時代感・視覚言語。
ERAS = frozenset({"retro_anime", "anime_2000s", "modern_anime", "contemporary_illustration"})
# 情報量・抽象度。
DETAIL_DENSITIES = frozenset(
    {"simplified", "standard", "detailed", "highly_detailed", "chibi_deformed"}
)

# 目標の軸名。順序は結果の表示と差分計算で使うため固定する。
AXIS_NAMES = ("line_style", "shading_style", "medium", "era", "detail_density")
_AXIS_ALLOWED_VALUES = {
    "line_style": LINE_STYLES,
    "shading_style": SHADING_STYLES,
    "medium": MEDIUMS,
    "era": ERAS,
    "detail_density": DETAIL_DENSITIES,
}

# 表現の強さ（0.0 は変更なし相当、1.0 は最大）。既定値は中間。
STYLIZATION_STRENGTH_MIN = 0.0
STYLIZATION_STRENGTH_MAX = 1.0
DEFAULT_STYLIZATION_STRENGTH = 0.5


# {
#   責務: [FaceStyleTarget: 顔に適用する描画スタイル目標と保持方針を保持し、値の範囲を検証する]
#   フィールド: [
#     line_style: 線の表現（未指定はNone）
#     shading_style: 塗り・陰影（未指定はNone）
#     medium: 描画媒体（未指定はNone）
#     era: 時代感（未指定はNone）
#     detail_density: 情報量（未指定はNone）
#     stylization_strength: 表現の強さ（0.0 から 1.0）
#     preserve_identity: 本人性を保持するか
#     preserve_expression: 表情を保持するか
#     preserve_pose: 顔向きを保持するか
#     preserve_gaze: 視線を保持するか
#     preserve_hair: 髪（前髪を含む）を保持するか
#     preserve_palette: 元の肌色・配色の傾向を保持するか
#   ]
#   処理: [
#     1: 各軸の値が未指定（None）か、文字列の語彙内かを検証する（非文字列は語彙照合の前に拒否する）
#     2: 表現の強さが有限の数値で範囲内か検証する
#     3: 保持フラグが真偽値か検証する
#   ]
#   補足: [保持フラグが False の扱い（identity 等の別Retouchへの振り分け）は edit_scope で判定する]
# }
@dataclass(frozen=True)
class FaceStyleTarget:
    line_style: str | None = None
    shading_style: str | None = None
    medium: str | None = None
    era: str | None = None
    detail_density: str | None = None
    stylization_strength: float = DEFAULT_STYLIZATION_STRENGTH
    preserve_identity: bool = True
    preserve_expression: bool = True
    preserve_pose: bool = True
    preserve_gaze: bool = True
    preserve_hair: bool = True
    preserve_palette: bool = True

    # {
    #   責務: [__post_init__: 生成直後に軸の語彙・表現の強さ・保持フラグを検証する]
    #   処理: [
    #     1: 各軸の値が未指定か、文字列の語彙内かを確認する（非文字列は語彙照合の前に拒否する）
    #     2: stylization_strength が有限の数値で範囲内か確認する
    #     3: 保持フラグが真偽値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 語彙外の値、範囲外の強さ、真偽値でない保持フラグの場合]
    # }
    def __post_init__(self) -> None:
        for axis in AXIS_NAMES:
            value = getattr(self, axis)
            if value is None:
                continue
            # 非文字列（list 等）は frozenset の照合で TypeError になるため、先に型を確認する
            if not isinstance(value, str) or value not in _AXIS_ALLOWED_VALUES[axis]:
                raise ValueError(f"{axis} の値が未知です: {value!r}")
        strength = self.stylization_strength
        if isinstance(strength, bool) or not isinstance(strength, (int, float)):
            raise ValueError("stylization_strength は数値で指定してください")
        if not math.isfinite(strength):
            raise ValueError("stylization_strength は有限の数値で指定してください")
        if not STYLIZATION_STRENGTH_MIN <= strength <= STYLIZATION_STRENGTH_MAX:
            raise ValueError(
                f"stylization_strength は {STYLIZATION_STRENGTH_MIN} 以上 "
                f"{STYLIZATION_STRENGTH_MAX} 以下で指定してください"
            )
        for flag in (
            "preserve_identity",
            "preserve_expression",
            "preserve_pose",
            "preserve_gaze",
            "preserve_hair",
            "preserve_palette",
        ):
            if not isinstance(getattr(self, flag), bool):
                raise ValueError(f"{flag} は真偽値で指定してください")

    # {
    #   責務: [specified_axes: 値が指定された（変更対象の）軸名を順序付きで返す]
    #   処理: [
    #     1: AXIS_NAMES の順に、値が None でない軸を集める
    #   ]
    #   引数: []
    #   戻り値: [指定された軸名のtuple（AXIS_NAMES の順）]
    # }
    def specified_axes(self) -> tuple[str, ...]:
        return tuple(axis for axis in AXIS_NAMES if getattr(self, axis) is not None)
