"""データセット解析 analyze_dataset の重複・多様性・キャプション・入力検証を確認するテスト。"""

import random
import unittest

from comfyui_support_tools.shared.dataset_analysis import ImageFact, analyze_dataset


# {
#   責務: [
#     DatasetAnalysisTest: データセット解析の集計と入力検証を検証する
#   ]
#   処理: [
#     1: 重複と近似重複の数を確認する, 2: 構図・背景・クラス・キャプションの集計を確認する,
#     3: 解像度帯と不正な入力を確認する, 4: 1万枚規模の入力を解析できることを確認する
#   ]
#   フィールド: [ なし ]
# }
class DatasetAnalysisTest(unittest.TestCase):
    # {
    #   責務: [ test_empty_dataset_raises: 0枚の入力を拒否することを確認する ]
    #   処理: [ 1: 空の列を渡す, 2: ValueError になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_empty_dataset_raises(self) -> None:
        with self.assertRaises(ValueError):
            analyze_dataset([])

    # {
    #   責務: [ test_exact_duplicates_are_counted: 同一の署名の画像を重複として数えることを確認する ]
    #   処理: [ 1: 同じ署名の4枚を解析する, 2: 重複率が3/4になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_exact_duplicates_are_counted(self) -> None:
        facts = [ImageFact(512, 512, signature=0x1234) for _ in range(4)]
        analysis = analyze_dataset(facts)
        self.assertAlmostEqual(analysis.duplicate_ratio, 0.75)

    # {
    #   責務: [ test_near_duplicate_threshold: ハミング距離3までを近似重複とし、4以上は別画像とすることを確認する ]
    #   処理: [ 1: 3ビット違う組と4ビット違う組を解析する, 2: 重複率がそれぞれ1/2と0になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_near_duplicate_threshold(self) -> None:
        base = 0xABCDEF0123456789
        near = [ImageFact(512, 512, signature=base), ImageFact(512, 512, signature=base ^ 0b111)]
        far = [ImageFact(512, 512, signature=base), ImageFact(512, 512, signature=base ^ 0b1111)]
        self.assertAlmostEqual(analyze_dataset(near).duplicate_ratio, 0.5)
        self.assertAlmostEqual(analyze_dataset(far).duplicate_ratio, 0.0)

    # {
    #   責務: [ test_composition_and_background_shares: 構図・背景・クラスの占有率と多様性を確認する ]
    #   処理: [
    #     1: 構図が4種・背景が3枚同じ・クラスが2種の入力を解析する,
    #     2: 構図係数が4/8、背景の占有率が3/4、クラス不均衡が3/4になることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_composition_and_background_shares(self) -> None:
        facts = [
            ImageFact(512, 512, composition_key="a", background_key="bg", class_key="x"),
            ImageFact(512, 512, composition_key="b", background_key="bg", class_key="x"),
            ImageFact(512, 512, composition_key="c", background_key="bg", class_key="x"),
            ImageFact(512, 512, composition_key="d", background_key="other", class_key="y"),
        ]
        analysis = analyze_dataset(facts)
        self.assertAlmostEqual(analysis.composition_factor, 4 / 4)
        self.assertAlmostEqual(analysis.background_bias, 0.75)
        self.assertAlmostEqual(analysis.class_imbalance, 0.75)

    # {
    #   責務: [ test_single_class_has_no_imbalance: クラスが1種だけの時はクラス不均衡を0とすることを確認する ]
    #   処理: [ 1: 全枚が同じクラスの入力を解析する, 2: クラス不均衡が0になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_single_class_has_no_imbalance(self) -> None:
        facts = [ImageFact(512, 512, class_key="x") for _ in range(3)]
        self.assertEqual(analyze_dataset(facts).class_imbalance, 0.0)

    # {
    #   責務: [ test_caption_quality_and_coverage: キャプションの被覆と品質を確認する ]
    #   処理: [ 1: 半数に5タグずつ付いた入力を解析する, 2: 被覆が0.5、品質が0.5になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_caption_quality_and_coverage(self) -> None:
        tags = ("a", "b", "c", "d", "e")
        facts = [ImageFact(512, 512, caption_tags=tags), ImageFact(512, 512)]
        analysis = analyze_dataset(facts)
        self.assertAlmostEqual(analysis.caption_coverage, 0.5)
        self.assertAlmostEqual(analysis.caption_quality, 0.5)

    # {
    #   責務: [ test_resolution_bands_and_median: 最短辺による解像度帯と中央値を確認する ]
    #   処理: [ 1: 最短辺が256・768・1024の画像を解析する, 2: 帯の件数と中央値を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_resolution_bands_and_median(self) -> None:
        facts = [ImageFact(256, 400), ImageFact(768, 900), ImageFact(1024, 1024)]
        analysis = analyze_dataset(facts)
        self.assertEqual(
            analysis.resolution_counts,
            (("small_lt512", 1), ("medium_512_1023", 1), ("large_ge1024", 1)),
        )
        self.assertEqual(analysis.median_min_side, 768)

    # {
    #   責務: [ test_invalid_image_fact_inputs: ImageFact の不正な値を拒否することを確認する ]
    #   処理: [ 1: 幅0・署名の範囲外・タグの型不正をそれぞれ生成する, 2: 例外になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_invalid_image_fact_inputs(self) -> None:
        with self.assertRaises(ValueError):
            ImageFact(0, 512)
        with self.assertRaises(ValueError):
            ImageFact(512, 512, signature=1 << 64)
        with self.assertRaises(TypeError):
            ImageFact(512, 512, caption_tags=("ok", 1))  # type: ignore[arg-type]

    # {
    #   責務: [ test_ten_thousand_images_stress: 1万枚規模の入力を解析し、結果が範囲内に収まることを確認する ]
    #   処理: [
    #     1: 乱数の署名と構図キーを持つ1万枚を作る, 2: 解析して重複率と効果的サンプル数の範囲を確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_ten_thousand_images_stress(self) -> None:
        rng = random.Random(274)
        facts = [
            ImageFact(
                1024,
                1024,
                signature=rng.getrandbits(64),
                composition_key=f"c{index % 20}",
                caption_tags=("tag",),
            )
            for index in range(10000)
        ]
        analysis = analyze_dataset(facts)
        self.assertEqual(analysis.image_count, 10000)
        self.assertEqual(analysis.duplicate_ratio, 0.0)
        self.assertGreater(analysis.effective_sample_count, 0)
        self.assertLessEqual(analysis.effective_sample_count, 10000)


if __name__ == "__main__":
    unittest.main()
