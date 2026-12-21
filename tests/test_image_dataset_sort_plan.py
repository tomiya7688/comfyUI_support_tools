"""Tests for the image dataset sort plan (copy/move planning from classification results)."""

import unittest

from src.comfyui_support_tools.shared.image_dataset_sort_plan import (
    ImageClassification,
    apply_manual_corrections,
    build_sort_plan,
    confirm_sort_plan,
)


# {
#   責務: [ImageDatasetSortPlanTests: 分類結果からのcopy/move計画・衝突解決・隔離・手動修正・確認要否を検証する]
#   フィールド: []
#   処理: [複数軸のnested/flatレイアウトを確かめる, 不確実画像を強制分類せず隔離することを確かめる, 同名衝突で上書きせず連番を付けることを確かめる, sidecarが画像と同じ先stemで移動されることを確かめる, moveの計画は確認を要求することを確かめる, 手動修正がmanifestへ反映されることを確かめる, 不正なlabelを拒否することを確かめる]
# }
class ImageDatasetSortPlanTests(unittest.TestCase):
    # {
    #   責務: [_sample: テスト用の分類結果の列を作る]
    #   処理: [キャラ・シチュエーションを持つ画像と不確実な画像を並べる]
    #   引数: []
    #   戻り値: [list[ImageClassification]: テスト用の分類結果]
    # }
    def _sample(self) -> list[ImageClassification]:
        return [
            ImageClassification(
                source_path="in/a/001.png",
                labels={"character": ("character_a",), "situation": ("school", "sitting")},
                sidecar_paths=("in/a/001.txt",),
            ),
            ImageClassification(
                source_path="in/b/002.webp",
                labels={"character": ("character_b",), "situation": ("beach",)},
            ),
            ImageClassification(
                source_path="in/c/003.png",
                labels={"character": ("character_a",)},
                uncertain=True,
            ),
        ]

    # {
    #   責務: [test_nested_layout_uses_axis_label_pairs: nestedレイアウトが軸名とlabelの組でフォルダを作ることを検証する]
    #   処理: [2軸で計画を作る, 1枚目の先パスを確認する, 不確実な画像は全軸が隔離labelへ入り、強制分類されないことを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_nested_layout_uses_axis_label_pairs(self) -> None:
        plan = build_sort_plan(
            self._sample(), output_root="out", axis_order=("character", "situation")
        )
        image_actions = [a for a in plan.actions if a.kind == "image"]
        self.assertEqual(
            image_actions[0].destination, "character/character_a/situation/school/001.png"
        )
        self.assertEqual(
            image_actions[2].destination, "character/uncertain/situation/uncertain/003.png"
        )

    # {
    #   責務: [test_flat_layout_joins_labels: flatレイアウトがlabelを「__」で連結することを検証する]
    #   処理: [flatで計画を作る, 1枚目の先名を確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_flat_layout_joins_labels(self) -> None:
        plan = build_sort_plan(
            self._sample(),
            output_root="out",
            axis_order=("character", "situation"),
            layout="flat",
        )
        self.assertEqual(plan.actions[0].destination, "character_a__school/001.png")

    # {
    #   責務: [test_uncertain_is_not_forced_into_a_label: 不確実な画像を既定の軸labelへ強制分類しないことを検証する]
    #   処理: [不確実フラグ付きの画像だけで計画を作る, 先が隔離labelのみを含むことを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_uncertain_is_not_forced_into_a_label(self) -> None:
        plan = build_sort_plan(
            [ImageClassification("x/1.png", labels={"style": ("clean_lineart",)}, uncertain=True)],
            output_root="out",
            axis_order=("style",),
        )
        self.assertEqual(plan.actions[0].destination, "style/uncertain/1.png")
        self.assertTrue(plan.manifest[0].uncertain)

    # {
    #   責務: [test_collision_gets_suffix_and_never_overwrites: 同名衝突で既存先を上書きせず連番を付けることを検証する]
    #   処理: [既存の先を指定して計画を作る, 連番付きの先になることを確認する, 同じ計画内の重複も連番になることを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_collision_gets_suffix_and_never_overwrites(self) -> None:
        items = [
            ImageClassification("in/p/1.png", labels={"c": ("a",)}),
            ImageClassification("in/q/1.png", labels={"c": ("a",)}),
        ]
        plan = build_sort_plan(
            items,
            output_root="out",
            axis_order=("c",),
            existing_destinations=("c/a/1.png",),
        )
        destinations = [a.destination for a in plan.actions]
        self.assertEqual(destinations, ["c/a/1_2.png", "c/a/1_3.png"])

    # {
    #   責務: [test_collision_skip_excludes_conflicting_image: skip指定で衝突画像を計画から除外することを検証する]
    #   処理: [既存の先と衝突する画像を含めてskipで計画を作る, 除外されmanifestにskippedとして残ることを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_collision_skip_excludes_conflicting_image(self) -> None:
        plan = build_sort_plan(
            [ImageClassification("in/p/1.png", labels={"c": ("a",)})],
            output_root="out",
            axis_order=("c",),
            existing_destinations=("c/a/1.png",),
            collision="skip",
        )
        self.assertEqual(plan.actions, ())
        self.assertTrue(plan.manifest[0].skipped)
        self.assertIsNone(plan.manifest[0].destination)

    # {
    #   責務: [test_sidecar_follows_image_stem: sidecarが画像と同じ先stemで移動または複写されることを検証する]
    #   処理: [sidecar付きの画像で計画を作る, 画像と同じ連番stemのsidecar操作になることを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_sidecar_follows_image_stem(self) -> None:
        items = [
            ImageClassification("in/p/1.png", labels={"c": ("a",)}),
            ImageClassification("in/q/1.png", labels={"c": ("a",)}, sidecar_paths=("in/q/1.txt",)),
        ]
        plan = build_sort_plan(items, output_root="out", axis_order=("c",), mode="move")
        sidecar = [a for a in plan.actions if a.kind == "sidecar"][0]
        image = [a for a in plan.actions if a.kind == "image"][1]
        self.assertEqual(sidecar.destination, "c/a/1_2.txt")
        self.assertEqual(image.destination, "c/a/1_2.png")
        self.assertEqual(sidecar.operation, "move")

    # {
    #   責務: [test_move_plan_requires_confirmation: moveの計画が確認なしでは適用できないことを検証する]
    #   処理: [copyの計画は確認なしで通ることを確かめる, moveの計画は確認なしでPermissionErrorになり確認済みなら通ることを確かめる, 既定でdry-runになることを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_move_plan_requires_confirmation(self) -> None:
        copy_plan = build_sort_plan(self._sample(), output_root="out", axis_order=("character",))
        self.assertTrue(copy_plan.dry_run)
        confirm_sort_plan(copy_plan, confirmed=False)

        move_plan = build_sort_plan(
            self._sample(), output_root="out", axis_order=("character",), mode="move"
        )
        with self.assertRaises(PermissionError):
            confirm_sort_plan(move_plan, confirmed=False)
        confirm_sort_plan(move_plan, confirmed=True)

    # {
    #   責務: [test_manual_corrections_are_reflected_in_manifest: 手動修正がmanifestと先パスへ反映されることを検証する]
    #   処理: [手動修正を適用する, 修正後の先パスとmanually_correctedの記録を確認する, 元の分類結果が変更されないことを確認する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_manual_corrections_are_reflected_in_manifest(self) -> None:
        original = self._sample()
        corrected = apply_manual_corrections(
            original,
            {"in/b/002.webp": {"character": ("character_c",)}},
        )
        plan = build_sort_plan(corrected, output_root="out", axis_order=("character",))
        images = [a for a in plan.actions if a.kind == "image"]
        self.assertEqual(images[1].destination, "character/character_c/002.webp")
        self.assertTrue(plan.manifest[1].manually_corrected)
        self.assertEqual(original[1].labels["character"], ("character_b",))

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な入力（重複元・不正label・未知の修正対象）を拒否することを検証する]
    #   処理: [重複した元パスを拒否する, パス区切りを含むlabelを拒否する, 分類結果に無い修正対象を拒否する]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        duplicated = [
            ImageClassification("in/1.png", labels={"c": ("a",)}),
            ImageClassification("in/1.png", labels={"c": ("a",)}),
        ]
        with self.assertRaises(ValueError):
            build_sort_plan(duplicated, output_root="out", axis_order=("c",))
        with self.assertRaises(ValueError):
            build_sort_plan(
                [ImageClassification("in/1.png", labels={"c": ("a/../b",)})],
                output_root="out",
                axis_order=("c",),
            )
        with self.assertRaises(ValueError):
            apply_manual_corrections(self._sample(), {"unknown.png": {"character": ("x",)}})


if __name__ == "__main__":
    unittest.main()
