"""cancel 伝播の純粋ロジック（shared/cancel_propagation.py）を検証するテスト。"""

import unittest

from comfyui_support_tools.shared.cancel_propagation import (
    CancelPropagationCycleError,
    propagate_cancel,
)


# {
#   責務: [
#     CancelPropagationTest: cancel 伝播の子・孫への伝播、終端除外、循環拒否、決定性を検証する
#   ]
#   処理: [
#     1: 親子関係と状態を不変の辞書として組み立てる
#     2: propagate_cancel の戻り値と例外を照合する
#   ]
#   フィールド: [
#     なし: 状態を持たず、各テストメソッドが独立して入力を組み立てる
#   ]
# }
class CancelPropagationTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_propagates_to_children: 直接の子へ cancel が伝播することを検証する
    #   ]
    #   処理: [
    #     1: ルート a と子 b, c を含む親子関係を用意する
    #     2: ルートから伝播させる
    #     3: ルートと子が文字列順で返ることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_propagates_to_children(self) -> None:
        parent_by_child = {"b": "a", "c": "a"}
        statuses = {"a": "running", "b": "queued", "c": "running"}

        result = propagate_cancel("a", parent_by_child, statuses)

        self.assertEqual(result, ("a", "b", "c"))

    # {
    #   責務: [
    #     test_propagates_recursively_to_grandchildren: 孫以降へ再帰的に伝播することを検証する
    #   ]
    #   処理: [
    #     1: a -> b -> c -> d の鎖を用意する
    #     2: ルート a から伝播させる
    #     3: 全孫までの ID が返ることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_propagates_recursively_to_grandchildren(self) -> None:
        parent_by_child = {"b": "a", "c": "b", "d": "c"}
        statuses = {"a": "running", "b": "running", "c": "queued", "d": "queued"}

        result = propagate_cancel("a", parent_by_child, statuses)

        self.assertEqual(result, ("a", "b", "c", "d"))

    # {
    #   責務: [
    #     test_excludes_terminal_jobs: 終端状態のジョブを対象から外すことを検証する
    #   ]
    #   処理: [
    #     1: done, cancelled, failed の子を含む親子関係を用意する
    #     2: ルートから伝播させる
    #     3: 終端ジョブが結果に含まれないことを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_excludes_terminal_jobs(self) -> None:
        parent_by_child = {"b": "a", "c": "a", "d": "a", "e": "a"}
        statuses = {
            "a": "running",
            "b": "done",
            "c": "cancelled",
            "d": "failed",
            "e": "queued",
        }

        result = propagate_cancel("a", parent_by_child, statuses)

        self.assertEqual(result, ("a", "e"))

    # {
    #   責務: [
    #     test_terminal_intermediate_still_propagates: 終端の中間ジョブの先の子孫へも伝播することを検証する
    #   ]
    #   処理: [
    #     1: 終端状態の子 b の下に非終端の孫 c を置く
    #     2: ルートから伝播させる
    #     3: b を除いて c が対象になることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_terminal_intermediate_still_propagates(self) -> None:
        parent_by_child = {"b": "a", "c": "b"}
        statuses = {"a": "running", "b": "done", "c": "running"}

        result = propagate_cancel("a", parent_by_child, statuses)

        self.assertEqual(result, ("a", "c"))

    # {
    #   責務: [
    #     test_root_terminal_without_children_yields_empty: 終端のルートで対象が無い場合に空を返すことを検証する
    #   ]
    #   処理: [
    #     1: 終端状態で子を持たないルートを用意する
    #     2: 伝播させる
    #     3: 空のタプルが返ることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_root_terminal_without_children_yields_empty(self) -> None:
        result = propagate_cancel("a", {}, {"a": "done"})

        self.assertEqual(result, ())

    # {
    #   責務: [
    #     test_unrelated_jobs_are_not_cancelled: ルートと無関係なジョブが対象に入らないことを検証する
    #   ]
    #   処理: [
    #     1: ルート a の木と無関係な木 x -> y を用意する
    #     2: ルート a から伝播させる
    #     3: x, y が結果に含まれないことを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unrelated_jobs_are_not_cancelled(self) -> None:
        parent_by_child = {"b": "a", "y": "x"}
        statuses = {"a": "running", "b": "queued", "x": "running", "y": "running"}

        result = propagate_cancel("a", parent_by_child, statuses)

        self.assertEqual(result, ("a", "b"))

    # {
    #   責務: [
    #     test_rejects_two_job_cycle: 2ジョブの循環を例外で拒否することを検証する
    #   ]
    #   処理: [
    #     1: a と b が互いを親とする辞書を用意する
    #     2: 伝播させる
    #     3: CancelPropagationCycleError が送出されることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_two_job_cycle(self) -> None:
        parent_by_child = {"a": "b", "b": "a"}
        statuses = {"a": "running", "b": "running"}

        with self.assertRaises(CancelPropagationCycleError):
            propagate_cancel("a", parent_by_child, statuses)

    # {
    #   責務: [
    #     test_rejects_self_parent: 自分自身を親とするジョブを循環として拒否することを検証する
    #   ]
    #   処理: [
    #     1: 親が自分自身のジョブを用意する
    #     2: 伝播させる
    #     3: CancelPropagationCycleError が送出されることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_self_parent(self) -> None:
        parent_by_child = {"a": "a"}
        statuses = {"a": "running"}

        with self.assertRaises(CancelPropagationCycleError):
            propagate_cancel("a", parent_by_child, statuses)

    # {
    #   責務: [
    #     test_rejects_cycle_outside_root_subtree: ルートの木の外にある循環も拒否することを検証する
    #   ]
    #   処理: [
    #     1: ルート a の木と、無関係な循環 x <-> y を用意する
    #     2: ルート a から伝播させる
    #     3: CancelPropagationCycleError が送出されることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_cycle_outside_root_subtree(self) -> None:
        parent_by_child = {"b": "a", "x": "y", "y": "x"}
        statuses = {"a": "running", "b": "queued", "x": "running", "y": "running"}

        with self.assertRaises(CancelPropagationCycleError):
            propagate_cancel("a", parent_by_child, statuses)

    # {
    #   責務: [
    #     test_result_is_deterministic: 入力の挿入順に依らず同じ並びが返ることを検証する
    #   ]
    #   処理: [
    #     1: 同じ親子関係・状態を異なる挿入順で2通り組み立てる
    #     2: それぞれで伝播させる
    #     3: 両方が同じ文字列順のタプルであることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_result_is_deterministic(self) -> None:
        forward_parents = {"c": "a", "b": "a", "e": "c", "d": "b"}
        reverse_parents = {"d": "b", "e": "c", "b": "a", "c": "a"}
        forward_statuses = {
            "a": "running",
            "b": "queued",
            "c": "queued",
            "d": "queued",
            "e": "queued",
        }
        reverse_statuses = {
            "e": "queued",
            "d": "queued",
            "c": "queued",
            "b": "queued",
            "a": "running",
        }

        first = propagate_cancel("a", forward_parents, forward_statuses)
        second = propagate_cancel("a", reverse_parents, reverse_statuses)

        self.assertEqual(first, ("a", "b", "c", "d", "e"))
        self.assertEqual(first, second)

    # {
    #   責務: [
    #     test_missing_root_status_raises: ルートの状態が無い場合に KeyError になることを検証する
    #   ]
    #   処理: [
    #     1: 状態辞書にルートが無い入力を用意する
    #     2: 伝播させる
    #     3: KeyError が送出されることを照合する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_root_status_raises(self) -> None:
        with self.assertRaises(KeyError):
            propagate_cancel("a", {}, {})


if __name__ == "__main__":
    unittest.main()
