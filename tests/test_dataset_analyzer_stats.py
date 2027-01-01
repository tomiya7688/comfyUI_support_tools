import unittest

from src.comfyui_support_tools.shared.dataset_analyzer_stats import (
    DatasetImageMeta,
    summarize_dataset_meta,
)


# {
#   責務: [DatasetAnalyzerStatsTests: データセット分布集計の件数・順序・検証を確認する]
#   フィールド: [unittest assertions]
# }
class DatasetAnalyzerStatsTests(unittest.TestCase):
    # {
    #   責務: [test_empty_input_returns_zero_count_and_empty_distributions: 入力が空なら枚数0と空の分布を返す]
    #   処理: [空の列を渡し、枚数0と空の分布であることを確認する]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_empty_input_returns_zero_count_and_empty_distributions(self) -> None:
        summary = summarize_dataset_meta([])
        self.assertEqual(summary.image_count, 0)
        self.assertEqual(summary.resolution_distribution, {})
        self.assertEqual(summary.aspect_ratio_distribution, {})

    # {
    #   責務: [test_counts_resolution_and_reduced_aspect_ratio: 解像度と約分済みアスペクト比をそれぞれ数える]
    #   処理: [
    #     1: 同一解像度・同一比率の画像を含む列を集計する
    #     2: 解像度ラベルと "幅:高さ" の件数を確認する
    #   ]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_counts_resolution_and_reduced_aspect_ratio(self) -> None:
        metas = [
            DatasetImageMeta(width=512, height=768),
            DatasetImageMeta(width=512, height=768),
            DatasetImageMeta(width=1024, height=1536),
            DatasetImageMeta(width=1024, height=1024),
        ]
        summary = summarize_dataset_meta(metas)
        self.assertEqual(summary.image_count, 4)
        self.assertEqual(
            summary.resolution_distribution,
            {"512x768": 2, "1024x1536": 1, "1024x1024": 1},
        )
        self.assertEqual(
            summary.aspect_ratio_distribution,
            {"2:3": 3, "1:1": 1},
        )

    # {
    #   責務: [test_distribution_order_is_count_desc_then_label_asc: 分布を件数の多い順、同数はラベル順に並べる]
    #   処理: [同数のラベルを混在させ、並び順を確認する]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_distribution_order_is_count_desc_then_label_asc(self) -> None:
        metas = [
            DatasetImageMeta(width=900, height=600),
            DatasetImageMeta(width=600, height=900),
            DatasetImageMeta(width=640, height=480),
            DatasetImageMeta(width=512, height=512),
        ]
        summary = summarize_dataset_meta(metas)
        self.assertEqual(
            list(summary.resolution_distribution.keys()),
            ["512x512", "600x900", "640x480", "900x600"],
        )
        self.assertEqual(
            list(summary.aspect_ratio_distribution.items()),
            [("1:1", 1), ("2:3", 1), ("3:2", 1), ("4:3", 1)],
        )

    # {
    #   責務: [test_accepts_generator_and_counts_each_item_once: ジェネレータ入力を1回だけ走査して集計する]
    #   処理: [ジェネレータを渡し、件数が入力数と一致することを確認する]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_accepts_generator_and_counts_each_item_once(self) -> None:
        summary = summarize_dataset_meta(
            DatasetImageMeta(width=512, height=512) for _ in range(10000)
        )
        self.assertEqual(summary.image_count, 10000)
        self.assertEqual(summary.resolution_distribution, {"512x512": 10000})
        self.assertEqual(summary.aspect_ratio_distribution, {"1:1": 10000})

    # {
    #   責務: [test_to_dict_returns_json_ready_schema: to_dict が後続Resolver向けのキーを返す]
    #   処理: [集計結果を辞書化し、キー名と値を確認する]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_to_dict_returns_json_ready_schema(self) -> None:
        summary = summarize_dataset_meta([DatasetImageMeta(width=512, height=768)])
        self.assertEqual(
            summary.to_dict(),
            {
                "image_count": 1,
                "resolution_distribution": {"512x768": 1},
                "aspect_ratio_distribution": {"2:3": 1},
            },
        )

    # {
    #   責務: [test_invalid_dimensions_raise_value_error: 0以下・非整数・bool の寸法を拒否する]
    #   処理: [不正な寸法を1件ずつ渡し、ValueError になることを確認する]
    #   引数: [self: unittest.TestCase]
    #   戻り値: []
    # }
    def test_invalid_dimensions_raise_value_error(self) -> None:
        invalid_metas = [
            DatasetImageMeta(width=0, height=512),
            DatasetImageMeta(width=512, height=-1),
            DatasetImageMeta(width=512.5, height=512),  # type: ignore[arg-type]
            DatasetImageMeta(width=True, height=512),  # type: ignore[arg-type]
        ]
        for meta in invalid_metas:
            with self.subTest(meta=meta):
                with self.assertRaises(ValueError):
                    summarize_dataset_meta([meta])


if __name__ == "__main__":
    unittest.main()
