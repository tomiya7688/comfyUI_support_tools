"""シードから決定的にオブジェクト出現計画を作る純粋関数を提供するモジュール（Issue #25 第1段階）。"""

import random
from collections.abc import Sequence
from dataclasses import dataclass

# {
#   責務: [
#     DEFAULT_PLACEMENTS: 配置候補の既定の一覧を保持する
#   ]
#   処理: [
#     1: 配置名は英語の固定文字列とし、呼び出し側の表示用語に依存しない
#   ]
#   フィールド: [
#     配置名の並び。抽選の母集団として使い、順序を変えると同じシードの結果が変わる
#   ]
# }
DEFAULT_PLACEMENTS: tuple[str, ...] = (
    "center",
    "left",
    "right",
    "top",
    "bottom",
)


# {
#   責務: [
#     ObjectPlanItem: 計画の1件分として、オブジェクト名と配置候補を保持する
#   ]
#   処理: [
#     1: 生成後に変更されないよう frozen で保持する
#   ]
#   フィールド: [
#     object_name: 候補一覧から抽選したオブジェクト名
#     placement: 配置候補から抽選した配置名
#   ]
# }
@dataclass(frozen=True)
class ObjectPlanItem:
    object_name: str
    placement: str


# {
#   責務: [
#     ObjectPlan: 1回分のオブジェクト出現計画と、その計画を作ったシードを保持する
#   ]
#   処理: [
#     1: 同じシードと同じ入力から作られた計画は同じ内容になる
#   ]
#   フィールド: [
#     seed: 計画の抽選に使ったシード
#     items: 出現するオブジェクトと配置の組の並び（抽選順）
#   ]
# }
@dataclass(frozen=True)
class ObjectPlan:
    seed: int
    items: tuple[ObjectPlanItem, ...]


# {
#   責務: [
#     _validate_candidates: 候補オブジェクト群が空でなく、重複がない非空文字列の並びであることを確認する
#   ]
#   処理: [
#     1: 候補が文字列そのものでないことを確認する, 2: 候補が空ならValueErrorにする,
#     3: 各要素が空でない文字列であることを確認する, 4: 重複があればValueErrorにする
#   ]
#   引数: [
#     candidates: 出現させる候補オブジェクト名の並び
#   ]
#   戻り値: [
#     candidates: 検証を通った候補の tuple
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 候補が文字列そのもの、または要素が文字列でない場合,
#     ValueError: 候補が空、要素が空文字、または重複がある場合
#   ]
# }
def _validate_candidates(candidates: Sequence[str]) -> tuple[str, ...]:
    if isinstance(candidates, str):
        raise TypeError("candidates は文字列の並びで指定してください")
    names = tuple(candidates)
    if not names:
        raise ValueError("候補オブジェクトが空です")
    for name in names:
        if not isinstance(name, str):
            raise TypeError("候補オブジェクト名は str で指定してください")
        if not name.strip():
            raise ValueError("空の候補オブジェクト名は指定できません")
    if len(set(names)) != len(names):
        raise ValueError("候補オブジェクト名が重複しています")
    return names


# {
#   責務: [
#     build_object_plan: シードで固定した乱数から、候補オブジェクトの出現数と配置を決めた計画を作る
#   ]
#   処理: [
#     1: 引数の型と範囲を検証する, 2: 候補が空、または重複があればエラーにする,
#     3: min_count と候補数から上限を決め、min_count が候補数を超えるならエラーにする,
#     4: random.Random(seed) で出現数を抽選する, 5: 候補から重複なしで出現数分を抽選する,
#     6: 抽選した各オブジェクトに配置候補から配置を1つずつ抽選する, 7: 抽選順のまま ObjectPlan を返す
#   ]
#   引数: [
#     candidates: 出現させる候補オブジェクト名の並び（空不可、重複不可）
#     seed: 抽選に使う整数シード（bool は不可）
#     min_count: 出現させる最少数（1以上）
#     max_count: 出現させる最多数（min_count以上。候補数を超えた分は候補数に丸める）
#     placements: 配置候補の並び（空不可）
#   ]
#   戻り値: [
#     plan: 同じ入力には常に同じ内容を返す ObjectPlan
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 引数の型が不正な場合（bool のシードを含む）,
#     ValueError: 候補が空・重複、範囲が不正、配置候補が空、または min_count が候補数を超える場合
#   ]
#   補足: [ 画像生成・GUI・外部モデルは使わない（第1段階）。乱数は Random インスタンスに閉じ、グローバル状態は変えない ]
# }
def build_object_plan(
    candidates: Sequence[str],
    seed: int,
    *,
    min_count: int = 1,
    max_count: int = 3,
    placements: Sequence[str] = DEFAULT_PLACEMENTS,
) -> ObjectPlan:
    names = _validate_candidates(candidates)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed は int で指定してください")
    for label, value in (("min_count", min_count), ("max_count", max_count)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{label} は int で指定してください")
    if min_count < 1:
        raise ValueError("min_count は 1 以上で指定してください")
    if max_count < min_count:
        raise ValueError("max_count は min_count 以上で指定してください")
    if min_count > len(names):
        raise ValueError("min_count が候補オブジェクト数を超えています")
    placement_names = tuple(placements)
    if not placement_names:
        raise ValueError("配置候補が空です")
    if not all(isinstance(p, str) and p.strip() for p in placement_names):
        raise ValueError("配置候補は空でない文字列で指定してください")

    rng = random.Random(seed)
    # 候補数を超える出現数は指定できないため、上限を候補数に丸める
    upper = min(max_count, len(names))
    count = rng.randint(min_count, upper)
    chosen_names = rng.sample(names, count)
    items = tuple(
        ObjectPlanItem(object_name=name, placement=rng.choice(placement_names))
        for name in chosen_names
    )
    return ObjectPlan(seed=seed, items=items)
