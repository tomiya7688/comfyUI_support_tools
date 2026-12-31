"""Face Style Retouch の複数顔・バッチの適用範囲を正規化し、同じ目標の共有可否を判定する純粋ロジック。

複数の選択元から集めた顔番号を、画像ごとに重複なし・昇順・範囲内の形へそろえる。
同じ描画スタイル目標と編集モードを持つ編集範囲なら、複数顔や複数画像で目標を共有できると判定する。
画像や顔検出には触れず、番号の整理と比較だけを行う。
"""

from __future__ import annotations

from collections.abc import Iterable

from .edit_scope import ResolvedFaceEdit


# {
#   責務: [normalize_face_scope: 複数の選択元の顔番号を、重複なし・昇順・範囲内の1組にまとめる]
#   処理: [
#     1: 顔の数が1以上の整数か確認する
#     2: 各選択元の番号が整数で、0以上かつ顔の数未満か確認する
#     3: 全選択元の和集合をとり、昇順のtupleにする
#     4: 和集合が空なら対象がないため拒否する
#   ]
#   引数: [
#     face_sets: 選択元ごとの顔番号の集まり（main・selected・all の結果など）
#     face_count: 検出された顔の数
#   ]
#   戻り値: [正規化した顔番号のtuple（昇順・重複なし）]
#   エラー: [ValueError: 顔の数が不正、番号が不正・範囲外、または対象が空の場合]
# }
def normalize_face_scope(face_sets: Iterable[Iterable[int]], face_count: int) -> tuple[int, ...]:
    if isinstance(face_count, bool) or not isinstance(face_count, int) or face_count < 1:
        raise ValueError("face_count は1以上の整数で指定してください")
    merged: set[int] = set()
    for face_set in face_sets:
        for face_id in face_set:
            if isinstance(face_id, bool) or not isinstance(face_id, int):
                raise ValueError("顔番号は整数で指定してください")
            if not 0 <= face_id < face_count:
                raise ValueError(f"顔番号 {face_id} は範囲外です（顔の数 {face_count}）")
            merged.add(face_id)
    if not merged:
        raise ValueError("適用する顔が1つも選ばれていません")
    return tuple(sorted(merged))


# {
#   責務: [can_share_style_target: 2つの編集範囲が同じ描画スタイル目標と編集モードを持つか判定する]
#   処理: [
#     1: 編集モードが一致するか比較する
#     2: 描画スタイル目標（値と保持方針すべて）が一致するか比較する
#     3: 両方が一致した時だけ共有可能とする
#   ]
#   引数: [
#     first: 比較元の検証済み編集範囲
#     second: 比較先の検証済み編集範囲
#   ]
#   戻り値: [共有できるなら True、違えば False]
# }
def can_share_style_target(first: ResolvedFaceEdit, second: ResolvedFaceEdit) -> bool:
    return first.mode == second.mode and first.target == second.target
