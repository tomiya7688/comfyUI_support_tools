"""Tests for threshold tag selection from PixAI-style probability vectors."""

import unittest

from src.comfyui_support_tools.shared.contracts.inspector_contracts import ScoredLabel
from src.comfyui_support_tools.shared.pixai_tag_selection import select_threshold_tags

# テスト用のラベル表と確率列（同確率のラベルを含む）
_LABELS = ["1girl", "solo", "smile", "outdoors", "blue_hair"]
_PROBS = [0.9, 0.35, 0.9, 0.1, 0.5]


# {
#   責務: [_names: ScoredLabelのtupleからラベル名だけを順に取り出す]
#   処理: [各ScoredLabelのnameを同じ順序で並べる]
#   引数: [tags: ScoredLabelのtuple]
#   戻り値: [list[str]: ラベル名の一覧]
# }
def _names(tags: tuple[ScoredLabel, ...]) -> list[str]:
    return [tag.name for tag in tags]


# {
#   責務: [SelectThresholdTagsTest: select_threshold_tagsの閾値選択と検証を単体で確認する]
#   処理: [
#     1: 閾値以上の抽出と並び順を確認する
#     2: 境界値と空入力を確認する
#     3: 不正な入力の拒否を確認する
#   ]
#   フィールド: []
# }
class SelectThresholdTagsTest(unittest.TestCase):
    # {
    #   責務: [test_selects_at_or_above_threshold: 閾値以上のタグだけを採用することを確認する]
    #   処理: [閾値0.5で抽出し、閾値ちょうどのタグも含まれることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_selects_at_or_above_threshold(self) -> None:
        tags = select_threshold_tags(_LABELS, _PROBS, 0.5)
        self.assertEqual(_names(tags), ["1girl", "smile", "blue_hair"])
        self.assertEqual([tag.score for tag in tags], [0.9, 0.9, 0.5])

    # {
    #   責務: [test_orders_by_score_then_name: 同確率はラベル名の昇順になることを確認する]
    #   処理: [同確率0.9の2件が名前順で並ぶことを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_orders_by_score_then_name(self) -> None:
        tags = select_threshold_tags(["zeta", "alpha", "mid"], [0.7, 0.7, 0.8], 0.5)
        self.assertEqual(_names(tags), ["mid", "alpha", "zeta"])

    # {
    #   責務: [test_is_deterministic_regardless_of_tie_input_order: 入力順が変わっても同確率の並びが変わらないことを確認する]
    #   処理: [同じ候補を逆順で渡し、結果が一致することを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_is_deterministic_regardless_of_tie_input_order(self) -> None:
        first = select_threshold_tags(["b", "a", "c"], [0.6, 0.6, 0.6], 0.6)
        second = select_threshold_tags(["c", "a", "b"], [0.6, 0.6, 0.6], 0.6)
        self.assertEqual(_names(first), ["a", "b", "c"])
        self.assertEqual(_names(second), ["a", "b", "c"])
        self.assertEqual(select_threshold_tags(["b", "a", "c"], [0.6, 0.6, 0.6], 0.6), first)

    # {
    #   責務: [test_threshold_bounds: 閾値0と1の境界で全件と確率1.0のみが選ばれることを確認する]
    #   処理: [閾値0では全件、閾値1では確率1.0のみを抽出する]
    #   引数: []
    #   戻り値: []
    # }
    def test_threshold_bounds(self) -> None:
        all_tags = select_threshold_tags(_LABELS, _PROBS, 0)
        self.assertEqual(len(all_tags), len(_LABELS))
        self.assertEqual(
            select_threshold_tags(["x", "y"], [1.0, 0.99], 1), (ScoredLabel("x", 1.0),)
        )

    # {
    #   責務: [test_empty_input_returns_empty: 入力が空なら空のtupleを返すことを確認する]
    #   処理: [空のラベル表と空の確率列を渡す]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_input_returns_empty(self) -> None:
        self.assertEqual(select_threshold_tags([], [], 0.5), ())

    # {
    #   責務: [test_strips_label_names: ラベル名の前後の空白を除いて返すことを確認する]
    #   処理: [空白付きのラベルを渡し、除去後の名前を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_strips_label_names(self) -> None:
        tags = select_threshold_tags(["  1girl  "], [0.8], 0.5)
        self.assertEqual(tags, (ScoredLabel("1girl", 0.8),))

    # {
    #   責務: [test_rejects_length_mismatch: ラベル数と確率数が違う場合に拒否することを確認する]
    #   処理: [ラベルより確率が1件多い入力を渡す]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 件数が一致しない場合]
    # }
    def test_rejects_length_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            select_threshold_tags(["a"], [0.5, 0.6], 0.5)

    # {
    #   責務: [test_rejects_invalid_probability: 非数・無限大・範囲外・bool・文字列の確率値を拒否することを確認する]
    #   処理: [不正な確率値を1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 確率値が不正な場合]
    # }
    def test_rejects_invalid_probability(self) -> None:
        for bad in (float("nan"), float("inf"), -0.1, 1.1, True, "0.5", None):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    select_threshold_tags(["a"], [bad], 0.5)

    # {
    #   責務: [test_rejects_invalid_threshold: 範囲外・非数・bool・無限大の閾値を拒否することを確認する]
    #   処理: [不正な閾値を1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 閾値が不正な場合]
    # }
    def test_rejects_invalid_threshold(self) -> None:
        for bad in (float("nan"), float("inf"), -0.01, 1.01, True, "0.5", None):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    select_threshold_tags(["a"], [0.5], bad)

    # {
    #   責務: [test_rejects_invalid_label: 空文字・空白のみ・非文字列・制御文字のラベルを拒否することを確認する]
    #   処理: [不正なラベルを1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: ラベルが不正な場合]
    # }
    def test_rejects_invalid_label(self) -> None:
        for bad in ("", "   ", 3, "tag\nname"):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    select_threshold_tags([bad], [0.5], 0.5)


if __name__ == "__main__":
    unittest.main()
