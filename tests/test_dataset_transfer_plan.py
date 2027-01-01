"""dataset_transfer_plan の copy / move 計画生成を検証するテスト。"""

import dataclasses
import unittest
from pathlib import Path

from comfyui_support_tools.shared.dataset_transfer_plan import (
    TRANSFER_OPERATION_COPY,
    TRANSFER_OPERATION_MOVE,
    build_transfer_plan,
)

OUTPUT_ROOT = Path("out")


# {
#   責務: [
#     DatasetTransferPlanTest: build_transfer_plan の決定性・操作種別・衝突・入力検証を確認する
#   ]
#   フィールド: []
#   処理: [
#     1: 空入力、順序、copy/moveの区別を検証する
#     2: 同一移動先の衝突と重複、不正な操作種別・ラベルの拒否を検証する
#   ]
# }
class DatasetTransferPlanTest(unittest.TestCase):
    # {
    #   責務: [test_empty_input_returns_empty_plan: 空入力で空の計画を返すことを確認する]
    #   処理: [
    #     1: copy と move のそれぞれで空の入力を渡す
    #     2: 空タプルが返ることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_empty_input_returns_empty_plan(self) -> None:
        self.assertEqual(build_transfer_plan([], TRANSFER_OPERATION_COPY, OUTPUT_ROOT), ())
        self.assertEqual(build_transfer_plan([], TRANSFER_OPERATION_MOVE, OUTPUT_ROOT), ())

    # {
    #   責務: [test_plan_is_sorted_by_destination_regardless_of_input_order: 入力順に関係なく移動先順で並ぶことを確認する]
    #   処理: [
    #     1: 順序を変えた2通りの入力を用意する
    #     2: 両方から同じ計画が得られ、移動先の昇順になることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_plan_is_sorted_by_destination_regardless_of_input_order(self) -> None:
        items = [
            ("src/b.png", "cat"),
            ("src/a.png", "dog"),
            ("src/c.png", "cat"),
        ]
        forward = build_transfer_plan(items, TRANSFER_OPERATION_COPY, OUTPUT_ROOT)
        backward = build_transfer_plan(list(reversed(items)), TRANSFER_OPERATION_COPY, OUTPUT_ROOT)

        self.assertEqual(forward, backward)
        destinations = [entry.destination for entry in forward]
        self.assertEqual(destinations, sorted(destinations, key=str))
        self.assertEqual(
            [entry.destination for entry in forward],
            [
                OUTPUT_ROOT / "cat" / "b.png",
                OUTPUT_ROOT / "cat" / "c.png",
                OUTPUT_ROOT / "dog" / "a.png",
            ],
        )

    # {
    #   責務: [test_copy_and_move_differ_only_in_operation: copy と move で操作種別以外が同じ計画になることを確認する]
    #   処理: [
    #     1: 同じ入力を copy と move で計画する
    #     2: 操作種別だけが異なり、移動元と移動先は一致することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_copy_and_move_differ_only_in_operation(self) -> None:
        items = [("src/a.png", "cat")]
        copied = build_transfer_plan(items, TRANSFER_OPERATION_COPY, OUTPUT_ROOT)
        moved = build_transfer_plan(items, TRANSFER_OPERATION_MOVE, OUTPUT_ROOT)

        self.assertEqual(copied[0].operation, "copy")
        self.assertEqual(moved[0].operation, "move")
        self.assertEqual(copied[0].source, moved[0].source)
        self.assertEqual(copied[0].destination, moved[0].destination)
        self.assertEqual(copied[0].source, Path("src/a.png"))
        self.assertEqual(copied[0].destination, OUTPUT_ROOT / "cat" / "a.png")

    # {
    #   責務: [test_conflicting_destination_is_rejected: 同じ移動先に別の移動元が向かう場合に拒否することを確認する]
    #   処理: [
    #     1: 同じファイル名・同じラベルで別フォルダの2件を渡す
    #     2: ValueError が発生することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_conflicting_destination_is_rejected(self) -> None:
        items = [("src/one/a.png", "cat"), ("src/two/a.png", "cat")]
        with self.assertRaises(ValueError):
            build_transfer_plan(items, TRANSFER_OPERATION_MOVE, OUTPUT_ROOT)

    # {
    #   責務: [test_identical_pair_is_merged_into_one_entry: 同じ移動元と移動先の重複を1件にまとめることを確認する]
    #   処理: [
    #     1: 同じ(パス, ラベル)を2回渡す
    #     2: 計画が1件だけになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_identical_pair_is_merged_into_one_entry(self) -> None:
        items = [("src/a.png", "cat"), ("src/a.png", "cat")]
        plan = build_transfer_plan(items, TRANSFER_OPERATION_COPY, OUTPUT_ROOT)
        self.assertEqual(len(plan), 1)

    # {
    #   責務: [test_unsupported_operation_is_rejected: copy / move 以外の操作種別を拒否することを確認する]
    #   処理: [
    #     1: 未対応の操作種別を複数渡す
    #     2: それぞれ ValueError が発生することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_unsupported_operation_is_rejected(self) -> None:
        for operation in ("link", "COPY", "", "delete"):
            with self.subTest(operation=operation):
                with self.assertRaises(ValueError):
                    build_transfer_plan([("src/a.png", "cat")], operation, OUTPUT_ROOT)

    # {
    #   責務: [test_unsafe_label_is_rejected: 出力ルート外へ出るラベルを拒否することを確認する]
    #   処理: [
    #     1: 空、"."、".."、区切り文字を含むラベルを渡す
    #     2: それぞれ ValueError が発生することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_unsafe_label_is_rejected(self) -> None:
        for label in ("", ".", "..", "a/b", "a\\b"):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    build_transfer_plan(
                        [("src/a.png", label)], TRANSFER_OPERATION_COPY, OUTPUT_ROOT
                    )

    # {
    #   責務: [test_empty_output_root_is_rejected: 空の出力ルートを拒否することを確認する]
    #   処理: [
    #     1: 空文字の出力ルートで計画を作る
    #     2: ValueError が発生することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_empty_output_root_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_transfer_plan([("src/a.png", "cat")], TRANSFER_OPERATION_COPY, "")

    # {
    #   責務: [test_entry_is_immutable: 計画の要素が書き換えられないことを確認する]
    #   処理: [
    #     1: 計画の先頭要素の操作種別へ代入を試みる
    #     2: FrozenInstanceError が発生することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_entry_is_immutable(self) -> None:
        plan = build_transfer_plan([("src/a.png", "cat")], TRANSFER_OPERATION_COPY, OUTPUT_ROOT)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            plan[0].operation = "move"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
