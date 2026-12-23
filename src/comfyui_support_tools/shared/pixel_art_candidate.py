from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .pixel_art_core import PixelGrid
from .pixel_art_plan import ConversionPlan, apply_conversion_plan


# {
# 責務: [ CandidateCheck: 候補グリッドが変換計画をそのまま満たすかの検証結果を保持する ]
# フィールド: [ size_ok: 目標の幅と高さに一致するか, palette_ok: 不透明色数が上限以内か, color_count: 不透明画素のRGB種類数 ]
# 処理: [ 1: 寸法一致を判定する, 2: 色数上限を判定する, 3: 結果を不変データとして保持する ]
# 補足: [ conformsで両方を満たすかを返す。候補を変更せず、判定結果だけを表す ]
# }
@dataclass(frozen=True)
class CandidateCheck:
    size_ok: bool
    palette_ok: bool
    color_count: int

    # {
    # 責務: [ conforms: 寸法と色数の両方が計画を満たすかを返す ]
    # 処理: [ 1: size_okとpalette_okの両方を確認する, 2: 両方真ならTrueを返す ]
    # 引数: [ なし ]
    # 戻り値: [ bool: 計画をそのまま満たすならTrue ]
    # }
    @property
    def conforms(self) -> bool:
        return self.size_ok and self.palette_ok


# {
# 責務: [ validate_candidate: 候補グリッドが変換計画の目標サイズと色数上限を満たすかを検証する ]
# 処理: [ 1: 幅と高さが計画と一致するかを確認する, 2: 不透明画素のRGB種類数を数える, 3: 色数上限が無いかNone、または種類数が上限以内かを確認する, 4: CandidateCheckにまとめて返す ]
# 引数: [ grid: 検証する候補グリッド, plan: 照合する変換計画 ]
# 戻り値: [ CandidateCheck: 寸法・色数の判定結果 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 透明画素（alpha 0）は色数に数えない。候補を縮約・量子化はせず、そのまま判定する ]
# }
def validate_candidate(grid: PixelGrid, plan: ConversionPlan) -> CandidateCheck:
    size_ok = grid.width == plan.width and grid.height == plan.height
    color_count = len({(px[0], px[1], px[2]) for px in grid.pixels if px[3] != 0})
    palette_ok = plan.max_colors is None or color_count <= plan.max_colors
    return CandidateCheck(size_ok=size_ok, palette_ok=palette_ok, color_count=color_count)


# {
# 責務: [ select_candidate: 変換計画をそのまま満たす最初の候補の添字を選ぶ ]
# 処理: [ 1: 候補を先頭から順に検証する, 2: 最初に計画を満たす候補の添字を返す, 3: 満たす候補が無ければNoneを返す ]
# 引数: [ candidates: 候補グリッドの列（入力順が優先順位）, plan: 照合する変換計画 ]
# 戻り値: [ int | None: 採用する候補の添字、満たす候補が無ければNone ]
# 副作用: [ なし ]
# 補足: [ 入力順で決まるので同じ入力には常に同じ結果を返す ]
# }
def select_candidate(candidates: Sequence[PixelGrid], plan: ConversionPlan) -> int | None:
    for index, candidate in enumerate(candidates):
        if validate_candidate(candidate, plan).conforms:
            return index
    return None


# {
# 責務: [ adopt_candidate: 候補から採用するグリッドを決め、計画どおりの結果を返す ]
# 処理: [ 1: 候補が空なら例外にする, 2: select_candidateで計画を満たす候補を探す, 3: 見つかればその候補を返す, 4: 見つからなければ先頭候補にapply_conversion_planを適用して返す ]
# 引数: [ candidates: 候補グリッドの列（入力順が優先順位）, plan: 適用する変換計画 ]
# 戻り値: [ PixelGrid: 目標サイズかつ色数上限以内のグリッド ]
# エラー: [ ValueError: 候補が1つも無い場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 満たす候補が無い場合だけ変換で補う。同じ入力と計画には常に同じ結果を返す ]
# }
def adopt_candidate(candidates: Sequence[PixelGrid], plan: ConversionPlan) -> PixelGrid:
    if not candidates:
        raise ValueError("採用する候補が1つもありません")
    index = select_candidate(candidates, plan)
    if index is not None:
        return candidates[index]
    return apply_conversion_plan(candidates[0], plan)
