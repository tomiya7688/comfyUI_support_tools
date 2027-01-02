"""風景の構造要素（空・地平線・山・水面）の配置計画を作る純粋ロジック。

シード値から決定的に、地平線の高さ・山の数と位置・水面の有無を求める。
座標はキャンバスに対する 0.0〜1.0 の正規化値（左上原点、y は下向きが正）で表す。
乱数は random.Random の random() だけを使い、Python バージョン間で結果が変わらないようにする。
画像生成・外部モデル・GUI は呼ばない。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

LAYER_BACKGROUND = "background"
LAYER_MIDDLE = "middle"
LAYER_FOREGROUND = "foreground"
ELEMENT_MOUNTAIN = "mountain"
ELEMENT_WATER = "water"

# 地平線の高さ（正規化 y）の範囲。極端に上下へ寄った構図を避ける。
HORIZON_Y_MIN = 0.35
HORIZON_Y_MAX = 0.65
# 山の数の上限。横長（アスペクト比 WIDE_ASPECT_THRESHOLD 以上）では稜線を増やす。
MAX_MOUNTAINS_NARROW = 2
MAX_MOUNTAINS_WIDE = 3
WIDE_ASPECT_THRESHOLD = 2.0
# 水面を置く確率と、水面帯の高さ。
WATER_PROBABILITY = 0.4
WATER_BAND_HEIGHT = 0.15
# 既定のアスペクト比（16:9）。
DEFAULT_ASPECT_RATIO = 16 / 9
# 出力の丸め桁数。to_dict の表示を安定させる。
COORDINATE_DIGITS = 4


# {
#   責務: [LandscapeElement: 風景の1つの構造要素（山・水面など）の配置を保持する]
#   フィールド: [
#     kind: 要素の種類（ELEMENT_MOUNTAIN / ELEMENT_WATER）
#     layer: 所属する奥行き層（LAYER_BACKGROUND / LAYER_MIDDLE / LAYER_FOREGROUND）
#     center_x: 中心の横位置（0.0〜1.0）
#     base_y: 底辺の縦位置（0.0〜1.0、下向き正）
#     width: 横幅（0.0〜1.0）
#     height: 縦の高さ（0.0〜1.0、base_y から上（山）または下（水面）へ伸びる）
#   ]
# }
@dataclass(frozen=True)
class LandscapeElement:
    kind: str
    layer: str
    center_x: float
    base_y: float
    width: float
    height: float

    # {
    #   責務: [to_dict: 要素を表示・保存用の辞書へ変換する]
    #   処理: [
    #     1: 各フィールドを辞書へ詰める
    #     2: 座標を COORDINATE_DIGITS 桁へ丸める
    #   ]
    #   引数: []
    #   戻り値: [
    #     dict: kind・layer・center_x・base_y・width・height を持つ辞書
    #   ]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "layer": self.layer,
            "center_x": round(self.center_x, COORDINATE_DIGITS),
            "base_y": round(self.base_y, COORDINATE_DIGITS),
            "width": round(self.width, COORDINATE_DIGITS),
            "height": round(self.height, COORDINATE_DIGITS),
        }


# {
#   責務: [LandscapePlan: シードから決まった風景の構造配置計画を保持する]
#   フィールド: [
#     seed: 計画を作った乱数シード
#     aspect_ratio: キャンバスの横/縦の比
#     horizon_y: 地平線の縦位置（0.0〜1.0、下向き正）。空はこれより上になる
#     elements: 山・水面などの要素を奥行き順に並べたタプル
#   ]
# }
@dataclass(frozen=True)
class LandscapePlan:
    seed: int
    aspect_ratio: float
    horizon_y: float
    elements: tuple[LandscapeElement, ...]

    # {
    #   責務: [to_dict: 計画全体を表示・保存用の辞書へ変換する]
    #   処理: [
    #     1: シード・アスペクト比・地平線の高さを辞書へ詰める
    #     2: 各要素を to_dict で辞書へ変換して並べる
    #   ]
    #   引数: []
    #   戻り値: [
    #     dict: seed・aspect_ratio・horizon_y・elements を持つ辞書
    #   ]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "seed": self.seed,
            "aspect_ratio": round(self.aspect_ratio, COORDINATE_DIGITS),
            "horizon_y": round(self.horizon_y, COORDINATE_DIGITS),
            "elements": [element.to_dict() for element in self.elements],
        }


# {
#   責務: [_validate_seed: シード値が整数であることを検証する]
#   処理: [
#     1: bool を含む整数以外の型を TypeError で拒否する
#     2: 検証済みの整数を返す
#   ]
#   引数: [
#     seed: 検証するシード値
#   ]
#   戻り値: [
#     int: 検証済みのシード値
#   ]
#   エラー: [
#     TypeError: seed が int でない、または bool の場合
#   ]
# }
def _validate_seed(seed: object) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed は int で指定してください")
    return seed


# {
#   責務: [_validate_aspect_ratio: アスペクト比が正の有限な実数であることを検証する]
#   処理: [
#     1: bool と数値以外の型を TypeError で拒否する
#     2: NaN・無限大・0 以下を ValueError で拒否する
#     3: 検証済みの float を返す
#   ]
#   引数: [
#     aspect_ratio: 検証するアスペクト比（横/縦）
#   ]
#   戻り値: [
#     float: 検証済みのアスペクト比
#   ]
#   エラー: [
#     TypeError: aspect_ratio が数値でない、または bool の場合
#     ValueError: aspect_ratio が有限な正の値でない場合
#   ]
# }
def _validate_aspect_ratio(aspect_ratio: object) -> float:
    if isinstance(aspect_ratio, bool) or not isinstance(aspect_ratio, (int, float)):
        raise TypeError("aspect_ratio は数値で指定してください")
    value = float(aspect_ratio)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("aspect_ratio は有限な正の値で指定してください")
    return value


# {
#   責務: [_mountain_count_limit: アスペクト比から山の数の上限を決める]
#   処理: [
#     1: アスペクト比が WIDE_ASPECT_THRESHOLD 以上なら横長用の上限を返す
#     2: それ以外は縦横比が狭い用の上限を返す
#   ]
#   引数: [
#     aspect_ratio: 検証済みのアスペクト比（横/縦）
#   ]
#   戻り値: [
#     int: 山の数の上限
#   ]
# }
def _mountain_count_limit(aspect_ratio: float) -> int:
    if aspect_ratio >= WIDE_ASPECT_THRESHOLD:
        return MAX_MOUNTAINS_WIDE
    return MAX_MOUNTAINS_NARROW


# {
#   責務: [_build_mountains: 地平線の上に並ぶ山の要素を乱数から作る]
#   処理: [
#     1: 上限の範囲で山の数を 1 以上に決める
#     2: 各山の横位置・横幅・高さを乱数で決める
#     3: 高さは地平線より上に収まるよう上限で抑える
#   ]
#   引数: [
#     rng: 乱数源（呼び出し側が シードで作った random.Random）
#     horizon_y: 地平線の縦位置
#     limit: 山の数の上限
#   ]
#   戻り値: [
#     list[LandscapeElement]: 背景層に置く山の要素の列
#   ]
# }
def _build_mountains(rng: random.Random, horizon_y: float, limit: int) -> list[LandscapeElement]:
    count = int(rng.random() * limit) + 1
    mountains: list[LandscapeElement] = []
    for _ in range(count):
        center_x = rng.random()
        width = 0.2 + 0.4 * rng.random()
        # 地平線より上へ出ない範囲で高さを決める
        height = min(0.1 + 0.25 * rng.random(), horizon_y)
        mountains.append(
            LandscapeElement(
                kind=ELEMENT_MOUNTAIN,
                layer=LAYER_BACKGROUND,
                center_x=center_x,
                base_y=horizon_y,
                width=width,
                height=height,
            )
        )
    return mountains


# {
#   責務: [_build_water: 地平線の下に水面帯を置くかをシードから決め、置く場合は要素を作る]
#   処理: [
#     1: 乱数で水面を置くかを決め、位置の乱数は置かない場合も常に消費して計画を安定させる
#     2: 置く場合は地平線の下の位置に全幅の水面帯を作る
#     3: 置かない場合は None を返す
#   ]
#   引数: [
#     rng: 乱数源（呼び出し側が シードで作った random.Random）
#     horizon_y: 地平線の縦位置
#   ]
#   戻り値: [
#     LandscapeElement | None: 水面の要素。置かない場合は None
#   ]
# }
def _build_water(rng: random.Random, horizon_y: float) -> LandscapeElement | None:
    has_water = rng.random() < WATER_PROBABILITY
    gap = 0.05 + 0.2 * rng.random()
    if not has_water:
        return None
    base_y = min(horizon_y + gap, 1.0)
    height = min(WATER_BAND_HEIGHT, 1.0 - base_y)
    return LandscapeElement(
        kind=ELEMENT_WATER,
        layer=LAYER_MIDDLE,
        center_x=0.5,
        base_y=base_y,
        width=1.0,
        height=height,
    )


# {
#   責務: [build_landscape_plan: シードから決定的に風景の構造配置計画を作る]
#   処理: [
#     1: シードとアスペクト比を検証する
#     2: シードで乱数源を作り、地平線の高さを決める
#     3: アスペクト比に応じた上限で山の要素を作る
#     4: 水面を置くかを決め、置く場合は要素を追加する
#     5: 山・水面を奥行き順（背景・中景）に並べて計画を返す
#   ]
#   引数: [
#     seed: 乱数シード。同じ値と同じアスペクト比からは常に同じ計画を作る
#     aspect_ratio: キャンバスの横/縦の比。既定は 16:9
#   ]
#   戻り値: [
#     LandscapePlan: 地平線・山・水面の配置計画
#   ]
#   エラー: [
#     TypeError: seed または aspect_ratio の型が不正な場合
#     ValueError: aspect_ratio が有限な正の値でない場合
#   ]
# }
def build_landscape_plan(seed: int, aspect_ratio: float = DEFAULT_ASPECT_RATIO) -> LandscapePlan:
    checked_seed = _validate_seed(seed)
    checked_ratio = _validate_aspect_ratio(aspect_ratio)
    rng = random.Random(checked_seed)
    horizon_y = HORIZON_Y_MIN + (HORIZON_Y_MAX - HORIZON_Y_MIN) * rng.random()
    mountains = _build_mountains(rng, horizon_y, _mountain_count_limit(checked_ratio))
    water = _build_water(rng, horizon_y)
    elements = list(mountains)
    if water is not None:
        elements.append(water)
    return LandscapePlan(
        seed=checked_seed,
        aspect_ratio=checked_ratio,
        horizon_y=horizon_y,
        elements=tuple(elements),
    )
