from __future__ import annotations

import unittest

from comfyui_support_tools.shared.hard_case.clustering import (
    UNTAGGED,
    build_failure_clusters,
    cluster_signature,
)
from comfyui_support_tools.shared.hard_case.failure_record import FailureRecord
from comfyui_support_tools.shared.hard_case.hardness import HardnessSignals, compute_hardness
from comfyui_support_tools.shared.hard_case.sampling import (
    find_rare_materials,
    sample_priority,
    select_training_samples,
)

_HASH = "a" * 64


# {
#   責務: [build_record: テスト用の有効な失敗記録を作る]
#   処理: [
#     1: 既定値の記録を組み立てる
#     2: 上書き指定の項目を反映する
#   ]
#   引数: [record_id: 記録ID, overrides: 上書きする項目]
#   戻り値: [record: 失敗記録]
# }
def build_record(record_id: str, **overrides: object) -> FailureRecord:
    values: dict[str, object] = {
        "record_id": record_id,
        "input_hash": _HASH,
        "dataset_id": "real-v1",
        "media_kind": "image",
        "material": "glass",
        "selected_generators": ("touka",),
        "candidate_scores": {"c1": 0.7, "c2": 0.4},
        "selected_candidate": "c1",
        "rejected_candidates": ("c2",),
        "confidence": 0.5,
        "failure_tags": ("lighting",),
        "runtime_seconds": 1.5,
        "vram_mb": 4096.0,
        "model_version": "touka-0.1",
        "config_id": "cfg-a",
        "local_ref": "real/cases/0001.png",
    }
    values.update(overrides)
    return FailureRecord(**values)  # type: ignore[arg-type]


# {
#   責務: [RecordSchemaTests: 失敗記録のスキーマ検証と往復変換を確認する]
#   フィールド: [なし: 各testが独立に記録を作る]
# }
class RecordSchemaTests(unittest.TestCase):
    # {
    #   責務: [test_valid_record_round_trips_through_dict: 有効な記録が辞書経由で同じ内容に戻ることを確認する]
    #   処理: [
    #     1: 信号付きの記録を作る
    #     2: to_dict と from_dict で往復させる
    #     3: 往復後の記録が元と等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_record_round_trips_through_dict(self) -> None:
        record = build_record(
            "r1",
            signals=HardnessSignals(residual=0.2, candidate_disagreement=0.9),
            gt_source="user_feedback",
        )
        restored = FailureRecord.from_dict(record.to_dict())
        self.assertEqual(restored, record)

    # {
    #   責務: [test_rejects_invalid_schema_values: 不正な項目がValueErrorになることを確認する]
    #   処理: [
    #     1: 入力ハッシュの形式違い、未知のタグ、絶対パス、親参照、選択候補の却下を試す
    #     2: 各場合でValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_schema_values(self) -> None:
        invalid_cases = [
            {"input_hash": "xyz"},
            {"input_hash": "A" * 64},
            {"failure_tags": ("unknown_tag",)},
            {"local_ref": "/abs/path/img.png"},
            {"local_ref": "C:/images/img.png"},
            {"local_ref": "cases/../../secret.png"},
            {"rejected_candidates": ("c1",)},
            {"confidence": 1.2},
            {"media_kind": "audio"},
            {"gt_source": "guess"},
            {"candidate_scores": {"c1": float("nan")}},
        ]
        for overrides in invalid_cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    build_record("r2", **overrides)

    # {
    #   責務: [test_tags_are_sorted_and_deduplicated: タグが重複除去・並べ替えされることを確認する]
    #   処理: [
    #     1: 重複と順序の揺れがあるタグで記録を作る
    #     2: タグが重複なしの昇順になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tags_are_sorted_and_deduplicated(self) -> None:
        record = build_record("r3", failure_tags=("reflection", "lighting", "reflection"))
        self.assertEqual(record.failure_tags, ("lighting", "reflection"))


# {
#   責務: [HardnessTests: 難しさ信号の統合スコアを確認する]
#   フィールド: [なし: 各testが独立に信号を作る]
# }
class HardnessTests(unittest.TestCase):
    # {
    #   責務: [test_missing_signals_are_skipped_and_weighted: 未計測を除いて重み付き平均になることを確認する]
    #   処理: [
    #     1: residual=0.2 と candidate_disagreement=0.8 だけを計測する
    #     2: 重み（1.0 と 1.5）の加重平均が得られることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_signals_are_skipped_and_weighted(self) -> None:
        score = compute_hardness(HardnessSignals(residual=0.2, candidate_disagreement=0.8))
        self.assertAlmostEqual(score, (0.2 * 1.0 + 0.8 * 1.5) / 2.5)

    # {
    #   責務: [test_no_signal_returns_none: 信号が1つも無い場合にNoneになることを確認する]
    #   処理: [
    #     1: 全信号が未計測の HardnessSignals を作る
    #     2: 統合スコアが None であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_signal_returns_none(self) -> None:
        self.assertIsNone(compute_hardness(HardnessSignals()))


# {
#   責務: [ClusterTests: 複数軸の署名、代表例の選出、重複IDの拒否を確認する]
#   フィールド: [なし: 各testが独立に記録を作る]
# }
class ClusterTests(unittest.TestCase):
    # {
    #   責務: [test_multi_tag_record_is_not_flattened_to_one_label: 複数タグが1クラスタに全て残ることを確認する]
    #   処理: [
    #     1: 照明と反射の2タグを持つ記録の署名を求める
    #     2: 署名に両方のタグが含まれることを確認する
    #     3: タグが無い記録は untagged になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_multi_tag_record_is_not_flattened_to_one_label(self) -> None:
        record = build_record("r4", failure_tags=("lighting", "reflection"))
        self.assertEqual(cluster_signature(record), ("image", "glass", "lighting", "reflection"))
        untagged = build_record("r5", failure_tags=())
        self.assertEqual(cluster_signature(untagged)[-1], UNTAGGED)

    # {
    #   責務: [test_clusters_pick_highest_hardness_representative: 難しさが最も高い記録が代表になることを確認する]
    #   処理: [
    #     1: 同じ署名の記録を難しさの異なる3件で作る
    #     2: クラスタが1件にまとまり、代表が最も難しい記録になることを確認する
    #     3: 平均難しさが計測済みの平均になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_clusters_pick_highest_hardness_representative(self) -> None:
        records = [
            build_record("a", signals=HardnessSignals(residual=0.1)),
            build_record("b", signals=HardnessSignals(residual=0.9)),
            build_record("c", signals=HardnessSignals(residual=0.5)),
        ]
        clusters = build_failure_clusters(records)
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].representative_id, "b")
        self.assertEqual(clusters[0].record_ids, ("a", "b", "c"))
        self.assertAlmostEqual(clusters[0].mean_hardness, (0.1 + 0.9 + 0.5) / 3)

    # {
    #   責務: [test_duplicate_record_id_is_rejected: 記録IDの重複がValueErrorになることを確認する]
    #   処理: [
    #     1: 同じIDの記録を2件渡す
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_record_id_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_failure_clusters([build_record("dup"), build_record("dup")])


# {
#   責務: [SamplingTests: 優先度と予算内の多様なサンプル選択を確認する]
#   フィールド: [なし: 各testが独立に記録を作る]
# }
class SamplingTests(unittest.TestCase):
    # {
    #   責務: [test_priority_adds_disagreement_confident_failure_and_rare_bonus: 優先度の各加点を確認する]
    #   処理: [
    #     1: 不一致・高confidence・希少素材の全てを満たす記録を作る
    #     2: 優先度が各加点の合計になることを確認する
    #     3: 加点の無い記録は難しさだけになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_priority_adds_disagreement_confident_failure_and_rare_bonus(self) -> None:
        record = build_record(
            "p1",
            material="silk",
            confidence=0.95,
            signals=HardnessSignals(residual=0.4, candidate_disagreement=0.6),
        )
        hardness = compute_hardness(record.signals)
        expected = hardness + 0.5 * 0.6 + 1.0 + 0.5
        self.assertAlmostEqual(sample_priority(record, frozenset({"silk"})), expected)

        plain = build_record("p2", confidence=0.2, signals=HardnessSignals(residual=0.4))
        self.assertAlmostEqual(sample_priority(plain, frozenset()), 0.4)

    # {
    #   責務: [test_selection_respects_budget_and_interleaves_clusters: 予算を守り、クラスタを交互に選ぶことを確認する]
    #   処理: [
    #     1: 2つの署名のクラスタを作り、一方は3件、他方は1件にする
    #     2: 予算2で選ぶと、各クラスタの先頭が1件ずつ選ばれることを確認する
    #     3: 予算0で空になることを確認する
    #     4: 負の予算が ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_selection_respects_budget_and_interleaves_clusters(self) -> None:
        big = [
            build_record(
                f"big{i}", failure_tags=("motion",), signals=HardnessSignals(residual=0.9 - i * 0.1)
            )
            for i in range(3)
        ]
        small = [
            build_record("small", failure_tags=("noise",), signals=HardnessSignals(residual=0.3))
        ]
        selected = select_training_samples(big + small, budget=2)
        self.assertEqual([r.record_id for r in selected], ["big0", "small"])
        self.assertEqual(select_training_samples(big + small, budget=0), ())
        with self.assertRaises(ValueError):
            select_training_samples(big + small, budget=-1)

    # {
    #   責務: [test_rare_materials_use_share_threshold: 件数割合で希少素材を判定することを確認する]
    #   処理: [
    #     1: 素材が glass 9件・silk 1件の記録を作る
    #     2: 割合10%以下の素材として silk だけが選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rare_materials_use_share_threshold(self) -> None:
        records = [build_record(f"g{i}") for i in range(9)] + [build_record("s", material="silk")]
        self.assertEqual(find_rare_materials(records, 0.1), frozenset({"silk"}))


if __name__ == "__main__":
    unittest.main()
