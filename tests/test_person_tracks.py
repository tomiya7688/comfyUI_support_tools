from __future__ import annotations

import unittest

from comfyui_support_tools.shared.motion.person_tracks import (
    PersonKeyframe,
    PersonTrack,
    merge_person_tracks,
    sort_keyframes,
    split_by_person,
    validate_keyframes,
)
from comfyui_support_tools.shared.motion.vmd_format import VMD_UINT32_MAX, VmdBoneFrame


# {
#   責務: [PersonTrackTests: 人物ごとのキーフレームの検証・分離・結合を確認する]
#   フィールド: [なし: 各testで入力を作る]
# }
class PersonTrackTests(unittest.TestCase):
    # {
    #   責務: [_frame: 検証用の骨キーフレームを1件作る]
    #   処理: [1: 骨名とフレーム番号から骨キーフレームを組み立てる 2: 数値は固定値を使う]
    #   引数: [name: 骨名, frame: フレーム番号]
    #   戻り値: [VmdBoneFrame]
    # }
    def _frame(self, name: str, frame: int, x: float = 0.0) -> VmdBoneFrame:
        return VmdBoneFrame(
            name=name,
            frame=frame,
            position=(x, 0.0, 0.0),
            rotation=(0.0, 0.0, 0.0, 1.0),
        )

    # {
    #   責務: [test_sort_keyframes_orders_by_frame_then_name: フレーム番号順、同一フレームは骨名順に並ぶことを確認する]
    #   処理: [1: 順不同の骨キーフレームを並べる 2: 期待する順序と一致するか確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_sort_keyframes_orders_by_frame_then_name(self) -> None:
        frames = [self._frame("右足", 10), self._frame("左足", 10), self._frame("頭", 2)]
        result = sort_keyframes(frames)
        self.assertEqual(
            [(f.frame, f.name) for f in result], [(2, "頭"), (10, "右足"), (10, "左足")]
        )

    # {
    #   責務: [test_duplicate_keyframe_is_rejected: 同じ骨・同じフレームの重複をエラーにすることを確認する]
    #   処理: [1: 同一内容の重複を検証する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_duplicate_keyframe_is_rejected(self) -> None:
        frames = [self._frame("頭", 1), self._frame("頭", 1)]
        with self.assertRaises(ValueError):
            validate_keyframes(frames)

    # {
    #   責務: [test_invalid_frame_index_is_rejected: フレーム番号の型・範囲の不正をエラーにすることを確認する]
    #   処理: [1: 負数、uint32超過、bool、小数を順に検証する 2: 各々ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_invalid_frame_index_is_rejected(self) -> None:
        for bad in (-1, VMD_UINT32_MAX + 1, True, 1.5):
            with self.subTest(frame=bad):
                with self.assertRaises(ValueError):
                    validate_keyframes([self._frame("頭", bad)])  # type: ignore[arg-type]

    # {
    #   責務: [test_non_finite_value_is_rejected: NaNや無限大の数値をエラーにすることを確認する]
    #   処理: [1: NaNを含む移動量を検証する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_non_finite_value_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_keyframes([self._frame("頭", 0, x=float("nan"))])

    # {
    #   責務: [test_split_by_person_separates_and_sorts: 人物IDごとに分け、人物IDの昇順・フレーム順に並ぶことを確認する]
    #   処理: [1: 2人分の入力を混ぜて分離する 2: 人物順と各トラックのフレーム順を確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_split_by_person_separates_and_sorts(self) -> None:
        keyframes = [
            PersonKeyframe("p2", self._frame("頭", 5)),
            PersonKeyframe("p1", self._frame("頭", 9)),
            PersonKeyframe("p2", self._frame("頭", 1)),
            PersonKeyframe("p1", self._frame("頭", 3)),
        ]
        tracks = split_by_person(keyframes)
        self.assertEqual([t.person_id for t in tracks], ["p1", "p2"])
        self.assertEqual([f.frame for f in tracks[0].bone_frames], [3, 9])
        self.assertEqual([f.frame for f in tracks[1].bone_frames], [1, 5])

    # {
    #   責務: [test_split_by_person_rejects_empty_person_id: 空の人物IDをエラーにすることを確認する]
    #   処理: [1: 空文字の人物IDで分離する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_split_by_person_rejects_empty_person_id(self) -> None:
        with self.assertRaises(ValueError):
            split_by_person([PersonKeyframe("", self._frame("頭", 0))])

    # {
    #   責務: [test_merge_person_tracks_combines_segments: 同一人物の区間を結合し、同じ値の重複を1件にまとめることを確認する]
    #   処理: [1: 重なりを持つ2区間を結合する 2: 重複が1件になり、フレーム順に並ぶことを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_merge_person_tracks_combines_segments(self) -> None:
        first = PersonTrack("p1", (self._frame("頭", 0), self._frame("頭", 2)))
        second = PersonTrack("p1", (self._frame("頭", 2), self._frame("頭", 4)))
        merged = merge_person_tracks([second, first])
        self.assertEqual(merged.person_id, "p1")
        self.assertEqual([f.frame for f in merged.bone_frames], [0, 2, 4])

    # {
    #   責務: [test_merge_person_tracks_rejects_conflict: 同じ骨・フレームで値が違う場合をエラーにすることを確認する]
    #   処理: [1: 同じ骨・フレームで位置の違う2区間を結合する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_merge_person_tracks_rejects_conflict(self) -> None:
        first = PersonTrack("p1", (self._frame("頭", 2, x=1.0),))
        second = PersonTrack("p1", (self._frame("頭", 2, x=2.0),))
        with self.assertRaises(ValueError):
            merge_person_tracks([first, second])

    # {
    #   責務: [test_merge_person_tracks_rejects_mixed_persons: 人物IDの違うトラックの結合をエラーにすることを確認する]
    #   処理: [1: 異なる人物IDの2トラックを結合する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_merge_person_tracks_rejects_mixed_persons(self) -> None:
        with self.assertRaises(ValueError):
            merge_person_tracks([PersonTrack("p1", ()), PersonTrack("p2", ())])

    # {
    #   責務: [test_merge_person_tracks_rejects_empty_input: 空の入力をエラーにすることを確認する]
    #   処理: [1: 空のリストを結合する 2: ValueErrorになることを確認する]
    #   引数: [なし]
    #   戻り値: []
    # }
    def test_merge_person_tracks_rejects_empty_input(self) -> None:
        with self.assertRaises(ValueError):
            merge_person_tracks([])


if __name__ == "__main__":
    unittest.main()
