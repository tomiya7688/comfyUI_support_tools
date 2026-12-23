from __future__ import annotations

import unittest

from comfyui_support_tools.shared.pseudo_dataset.expansion_plan import (
    ORIGIN_ORIGINAL,
    ORIGIN_SYNTHETIC,
    PseudoExpansionPolicy,
    SyntheticCandidate,
    assemble_pseudo_dataset,
    original_share_percent,
    plan_pseudo_expansion,
)


# {
#   責務: [PseudoDatasetExpansionPlanTests: 擬似データ拡張の計画・上限・組み立てを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PseudoDatasetExpansionPlanTests(unittest.TestCase):
    # {
    #   責務: [test_disabled_policy_plans_nothing: 拡張OFFでは擬似サンプルを計画しないことを確認する]
    #   処理: [
    #     1: enabled=Falseの方針で1枚の元画像を計画する
    #     2: 擬似サンプルが0件であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_disabled_policy_plans_nothing(self) -> None:
        candidates = plan_pseudo_expansion(["a"], PseudoExpansionPolicy(enabled=False))
        self.assertEqual(candidates, ())

    # {
    #   責務: [test_single_original_produces_candidates: 1枚入力から補助データ候補を作れることを確認する]
    #   処理: [
    #     1: 1枚の元画像で既定の方針（ON）を使って計画する
    #     2: 既定の上限3件の擬似サンプルができることを確認する
    #     3: 全件の生成元が元画像で、変動軸が既定の順序になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_single_original_produces_candidates(self) -> None:
        candidates = plan_pseudo_expansion(["a"], PseudoExpansionPolicy(enabled=True))
        self.assertEqual(len(candidates), 3)
        self.assertTrue(all(c.source_sample_id == "a" for c in candidates))
        self.assertEqual(
            [c.variation_axis for c in candidates],
            ["composition", "pose", "background"],
        )

    # {
    #   責務: [test_total_cap_limits_candidates: 総数上限が擬似サンプル数を制限することを確認する]
    #   処理: [
    #     1: 5枚の元画像・元画像ごとの上限3・総数上限4で計画する
    #     2: 擬似サンプルが総数上限の4件になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_total_cap_limits_candidates(self) -> None:
        policy = PseudoExpansionPolicy(enabled=True, max_per_original=3, max_total_synthetic=4)
        candidates = plan_pseudo_expansion(["a", "b", "c", "d", "e"], policy)
        self.assertEqual(len(candidates), 4)

    # {
    #   責務: [test_ratio_percent_limits_candidates: 比率制御が元画像の最低割合を守る擬似数に制限することを確認する]
    #   処理: [
    #     1: 2枚の元画像・最低割合50%で計画する（擬似は最大2件）
    #     2: 擬似サンプルが2件になることを確認する
    #     3: 組み立て後の元画像の割合が50%以上であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ratio_percent_limits_candidates(self) -> None:
        policy = PseudoExpansionPolicy(enabled=True, min_original_percent=50)
        candidates = plan_pseudo_expansion(["a", "b"], policy)
        self.assertEqual(len(candidates), 2)
        entries = assemble_pseudo_dataset(["a", "b"], candidates)
        self.assertGreaterEqual(original_share_percent(entries), 50)

    # {
    #   責務: [test_round_robin_order_is_deterministic: 同じ入力で同じ計画順になることを確認する]
    #   処理: [
    #     1: 2枚の元画像で同じ方針を2回計画する
    #     2: 結果が完全に一致することを確認する
    #     3: 連番を外側にした巡回順（a, b, a）になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_round_robin_order_is_deterministic(self) -> None:
        policy = PseudoExpansionPolicy(enabled=True, max_total_synthetic=3)
        first = plan_pseudo_expansion(["a", "b"], policy)
        second = plan_pseudo_expansion(["a", "b"], policy)
        self.assertEqual(first, second)
        self.assertEqual([c.source_sample_id for c in first], ["a", "b", "a"])
        self.assertEqual([c.variation_round for c in first], [0, 0, 1])

    # {
    #   責務: [test_seed_is_stable_and_unique: seedが決定的で、候補ごとに異なり、32bit内に収まることを確認する]
    #   処理: [
    #     1: 同じ元画像で2回計画し、seedが一致することを確認する
    #     2: 候補間でseedが重複しないことを確認する
    #     3: 全seedが0以上2^32未満であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_seed_is_stable_and_unique(self) -> None:
        policy = PseudoExpansionPolicy(enabled=True)
        first = plan_pseudo_expansion(["a", "b"], policy)
        second = plan_pseudo_expansion(["a", "b"], policy)
        self.assertEqual([c.seed for c in first], [c.seed for c in second])
        seeds = [c.seed for c in first]
        self.assertEqual(len(set(seeds)), len(seeds))
        self.assertTrue(all(0 <= seed < 2**32 for seed in seeds))

    # {
    #   責務: [test_invalid_original_sample_ids_are_rejected: 元画像IDの件数・形式・重複の不正を拒否することを確認する]
    #   処理: [
    #     1: 空の列・6枚・空文字・重複・文字列そのものを順に計画する
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_original_sample_ids_are_rejected(self) -> None:
        policy = PseudoExpansionPolicy(enabled=True)
        invalid_inputs = [
            [],
            ["a", "b", "c", "d", "e", "f"],
            [""],
            ["a", "a"],
            "abc",
        ]
        for original_ids in invalid_inputs:
            with self.subTest(original_ids=original_ids):
                with self.assertRaises(ValueError):
                    plan_pseudo_expansion(original_ids, policy)

    # {
    #   責務: [test_invalid_policy_is_rejected: 方針の型・範囲・変動軸の不正を拒否することを確認する]
    #   処理: [
    #     1: bool値・0件の上限・割合0%・未知の軸・重複軸・空の軸を順に生成する
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_policy_is_rejected(self) -> None:
        invalid_policies = [
            lambda: PseudoExpansionPolicy(enabled=1),  # type: ignore[arg-type]
            lambda: PseudoExpansionPolicy(max_per_original=True),  # type: ignore[arg-type]
            lambda: PseudoExpansionPolicy(max_per_original=0),
            lambda: PseudoExpansionPolicy(min_original_percent=0),
            lambda: PseudoExpansionPolicy(variation_axes=("unknown",)),
            lambda: PseudoExpansionPolicy(variation_axes=("pose", "pose")),
            lambda: PseudoExpansionPolicy(variation_axes=()),
        ]
        for build in invalid_policies:
            with self.subTest():
                with self.assertRaises(ValueError):
                    build()

    # {
    #   責務: [test_assemble_marks_origin_and_keeps_order: 元画像と擬似サンプルを出自付きで元画像→擬似の順に並べることを確認する]
    #   処理: [
    #     1: 2枚の元画像から擬似サンプルを計画して組み立てる
    #     2: 先頭2件が original、残りが synthetic であることを確認する
    #     3: 擬似サンプルの生成元と seed が候補から引き継がれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_assemble_marks_origin_and_keeps_order(self) -> None:
        originals = ["a", "b"]
        candidates = plan_pseudo_expansion(originals, PseudoExpansionPolicy(enabled=True))
        entries = assemble_pseudo_dataset(originals, candidates)
        origins = [entry.origin for entry in entries]
        self.assertEqual(origins[:2], [ORIGIN_ORIGINAL, ORIGIN_ORIGINAL])
        self.assertTrue(all(origin == ORIGIN_SYNTHETIC for origin in origins[2:]))
        synthetic = entries[2]
        self.assertEqual(synthetic.source_sample_id, candidates[0].source_sample_id)
        self.assertEqual(synthetic.seed, candidates[0].seed)
        self.assertIsNone(entries[0].seed)

    # {
    #   責務: [test_assemble_rejects_unknown_source: 元画像に無い生成元を持つ擬似サンプルを拒否することを確認する]
    #   処理: [
    #     1: 元画像 a の計画結果を、元画像 x だけの入力で組み立てる
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_assemble_rejects_unknown_source(self) -> None:
        candidates = plan_pseudo_expansion(["a"], PseudoExpansionPolicy(enabled=True))
        with self.assertRaises(ValueError):
            assemble_pseudo_dataset(["x"], candidates)

    # {
    #   責務: [test_original_share_percent_counts_originals: 元画像の割合の計算が切り捨てで正しいことを確認する]
    #   処理: [
    #     1: 元画像1枚と擬似3件で割合を求め、25%になることを確認する
    #     2: 項目0件のとき0%になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_original_share_percent_counts_originals(self) -> None:
        candidates = plan_pseudo_expansion(["a"], PseudoExpansionPolicy(enabled=True))
        entries = assemble_pseudo_dataset(["a"], candidates)
        self.assertEqual(original_share_percent(entries), 25)
        self.assertEqual(original_share_percent(()), 0)

    # {
    #   責務: [test_synthetic_ids_do_not_collide_with_originals: 元IDに「<id>-syn-00」を含んでも全entry_idが一意で決定的なことを確認する]
    #   処理: [
    #     1: 元画像 a と a-syn-00 で擬似サンプルを計画し、2回計画して結果が一致することを確認する
    #     2: 組み立て結果の全 entry_id が一意で、元画像IDと擬似IDが衝突しないことを確認する
    #     3: 元画像 a 由来の擬似IDが a-syn-00 と衝突せず、接尾辞で区別されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_synthetic_ids_do_not_collide_with_originals(self) -> None:
        originals = ["a", "a-syn-00"]
        policy = PseudoExpansionPolicy(enabled=True)
        first = plan_pseudo_expansion(originals, policy)
        second = plan_pseudo_expansion(originals, policy)
        self.assertEqual(first, second)
        entries = assemble_pseudo_dataset(originals, first)
        entry_ids = [entry.entry_id for entry in entries]
        self.assertEqual(len(set(entry_ids)), len(entry_ids))
        synthetic_ids = [entry.entry_id for entry in entries if entry.origin == ORIGIN_SYNTHETIC]
        self.assertTrue(set(synthetic_ids).isdisjoint(originals))
        self.assertEqual(first[0].candidate_id, "a-syn-00-1")

    # {
    #   責務: [test_assemble_rejects_duplicate_entry_ids: 外部から渡された擬似IDが元IDと重複する場合に拒否することを確認する]
    #   処理: [
    #     1: 元画像 a と a-syn-00 に、元画像 a-syn-00 と同じIDの擬似サンプルを組み合わせる
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_assemble_rejects_duplicate_entry_ids(self) -> None:
        candidate = SyntheticCandidate(
            candidate_id="a-syn-00",
            source_sample_id="a",
            variation_axis="composition",
            variation_round=0,
            seed=1,
        )
        with self.assertRaises(ValueError):
            assemble_pseudo_dataset(["a", "a-syn-00"], [candidate])
