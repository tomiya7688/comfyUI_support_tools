"""データ枚数からLoRA学習戦略名を決める純粋関数を提供するモジュール。"""

# {
#   責務: [
#     STRATEGY_BANDS: 枚数の区間と戦略名の対応表を保持する
#   ]
#   処理: [
#     1: 下限と上限は両端を含む閉区間として扱う, 2: 上限がNoneの区間は上限なしとして扱う
#   ]
#   フィールド: [
#     (下限, 上限, 戦略名) の組の並び。下限の昇順で、区間は重ならず隙間もない
#   ]
#   補足: [
#     20枚・100枚・1000枚は隣接する区間の境界で、下側の区間に含める。
#     1000枚を超える値は very_large に含める。
#   ]
# }
STRATEGY_BANDS: tuple[tuple[int, int | None, str], ...] = (
    (1, 1, "one_shot"),
    (2, 5, "low_shot"),
    (6, 20, "few_shot"),
    (21, 100, "standard"),
    (101, 1000, "large"),
    (1001, None, "very_large"),
)


# {
#   責務: [
#     resolve_strategy_name: 画像枚数から、対応する学習戦略名を決める
#   ]
#   処理: [
#     1: 引数がintであることを確認する（boolは除外）, 2: 1未満ならValueErrorにする,
#     3: STRATEGY_BANDSを先頭から順に調べ、下限以上かつ上限以下（上限なしは無制限）の区間の戦略名を返す
#   ]
#   引数: [
#     image_count: 学習に使う画像の枚数（1以上の整数）
#   ]
#   戻り値: [
#     strategy_name: "one_shot", "low_shot", "few_shot", "standard", "large", "very_large" のいずれか
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: intでない場合（boolを含む）,
#     ValueError: 1未満の場合
#   ]
#   補足: [ 同じ入力には常に同じ結果を返す。枚数以外の品質情報は使わない（第1段階） ]
# }
def resolve_strategy_name(image_count: int) -> str:
    if isinstance(image_count, bool) or not isinstance(image_count, int):
        raise TypeError("image_count は int で指定してください")
    if image_count < 1:
        raise ValueError("image_count は 1 以上で指定してください")
    for lower, upper, strategy_name in STRATEGY_BANDS:
        if image_count >= lower and (upper is None or image_count <= upper):
            return strategy_name
    # 区間表は1以上を全て覆うため、ここには到達しない
    raise ValueError(f"対応する区間がありません: {image_count}")
