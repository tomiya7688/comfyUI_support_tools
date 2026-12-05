"""Fashionpedia学習パイプラインの変換・分割・保存読込を確認する。

torch未導入の環境ではテストを飛ばす。データはテスト内で一時フォルダに生成し、リポジトリへ置かない。
"""

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

try:
    import torch  # noqa: F401

    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False


# {
#   責務: [DatasetFixtureCase: 一時フォルダに小さなFashionpedia形式のデータを作る共通の土台]
#   処理: [setUpで画像3枚と注釈を作り、tearDownで片付ける]
#   引数: []
#   戻り値: []
#   フィールド: [root: 作成したデータのフォルダ, tmp: 一時フォルダの管理対象]
# }
class DatasetFixtureCase(unittest.TestCase):
    """一時フォルダに小さなFashionpedia形式のデータを作る共通の土台。"""

    # {
    #   責務: [テスト用の一時データセットを作る]
    #   処理: [一時フォルダと3枚の画像・注釈を作成する]
    #   引数: []
    #   戻り値: []
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "images" / "train2020").mkdir(parents=True)
        (root / "annotations").mkdir()
        images, annotations = [], []
        for index in range(3):
            name = f"img{index}.jpg"
            Image.new("RGB", (64, 80), (90, 90, 90)).save(root / "images" / "train2020" / name)
            images.append({"id": index, "file_name": name})
            # 分類IDは0始まりで、学習時は1始まりのラベルへ変換される
            annotations.append(
                {
                    "id": index,
                    "image_id": index,
                    "category_id": index,
                    "area": 400.0,
                    "segmentation": [[4.0, 4.0, 30.0, 4.0, 30.0, 30.0, 4.0, 30.0]],
                }
            )
        (root / "annotations" / "instances_attributes_train2020.json").write_text(
            json.dumps({"images": images, "annotations": annotations}), encoding="utf-8"
        )
        self.root = root

    # {
    #   責務: [一時フォルダを削除する]
    #   処理: [作成した一時データを片付ける]
    #   引数: []
    #   戻り値: []
    # }
    def tearDown(self):
        self.tmp.cleanup()


# {
#   責務: [FashionpediaPipelineTests: Fashionpedia学習パイプラインの変換・分割・保存読込を検証する]
#   処理: [共通の土台で作ったデータを使い、各関数の結果を確認する]
#   引数: []
#   戻り値: []
#   フィールド: [なし。各試験が必要なデータを個別に作る]
# }
@unittest.skipUnless(HAS_TORCH, "torch が無いため学習パイプラインの試験を飛ばす")
class FashionpediaPipelineTests(DatasetFixtureCase):
    # {
    #   責務: [分類IDを1始まりのラベルへ変換し、背景を0にすることを確認する]
    #   処理: [データセットから1サンプルを取り出し、ラベルの集合を調べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_dataset_maps_category_to_one_based_label_and_background_zero(self):
        from fashionpedia_training_dataset import FashionpediaTrainingDataset

        dataset = FashionpediaTrainingDataset(self.root, image_size=64)
        self.assertEqual(len(dataset), 3)
        sample = dataset[0]
        self.assertEqual(tuple(sample["pixel_values"].shape), (3, 64, 64))
        labels = set(sample["labels"].unique().tolist())
        self.assertEqual(labels, {0, 1})  # 分類0 → ラベル1、背景 → 0

    # {
    #   責務: [学習と検証の分割で、全サンプルが片方だけに入ることを確認する]
    #   処理: [10件を0.2の比率で分割し、重複と欠落が無いことを調べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_split_keeps_every_sample_in_exactly_one_side(self):
        from train_fashionpedia_segmentation import split_indices

        train, validation = split_indices(10, 0.2)
        self.assertEqual(sorted(train + validation), list(range(10)))
        self.assertTrue(validation)

    # {
    #   責務: [サンプルが2件未満の時に分割を拒否することを確認する]
    #   処理: [1件で分割し、ValueErrorが出ることを調べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_split_rejects_too_few_samples(self):
        from train_fashionpedia_segmentation import split_indices

        with self.assertRaises(ValueError):
            split_indices(1, 0.2)

    # {
    #   責務: [保存したモデルを読み込み、分類数どおりの出力になることを確認する]
    #   処理: [未学習モデルを保存して読み込み、ロジットの次元を調べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_saved_model_loads_and_predicts_clothing_label_map(self):
        from fashionpedia_segmentation_model import (
            CLASS_COUNT,
            create_model,
            load_model,
            save_model,
        )

        model_dir = self.root / "model"
        model = create_model(pretrained=False)
        save_model(model, model_dir, {"name": "test"})
        loaded = load_model(model_dir, torch.device("cpu"))
        with torch.no_grad():
            logits = loaded(torch.zeros(1, 3, 64, 64))["out"]
        self.assertEqual(logits.shape[1], CLASS_COUNT)

    # {
    #   責務: [保存された分類数が違う時に読み込みを拒否することを確認する]
    #   処理: [分類数を書き換えたチェックポイントを読み込み、ValueErrorを調べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_load_rejects_mismatched_class_count(self):
        from fashionpedia_segmentation_model import create_model, load_model, save_model

        model_dir = self.root / "model"
        save_model(create_model(pretrained=False), model_dir, {"name": "test"})
        checkpoint = torch.load(model_dir / "model.pt", weights_only=True)
        checkpoint["class_count"] = 3
        torch.save(checkpoint, model_dir / "model.pt")
        with self.assertRaises(ValueError):
            load_model(model_dir, torch.device("cpu"))


# {
#   責務: [TranslucentSurfaceTests: 透過素材の参考画像を使った合成を検証する]
#   処理: [1: 参考画像を作る, 2: 参考画像あり・なしの合成結果の大きさと色を調べる]
#   引数: []
#   戻り値: []
#   フィールド: [なし。各試験が必要な画像を個別に作る]
# }
class TranslucentSurfaceTests(unittest.TestCase):
    # {
    #   責務: [test_material_changes_surface_and_keeps_size: 参考画像を渡すと表面の色が変わり、大きさは入力と同じになることを確認する]
    #   処理: [1: 単色の表面と参考画像の表面で合成する, 2: 大きさが同じで色が違うことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_material_changes_surface_and_keeps_size(self):
        from random import Random

        from PIL import Image
        from translucent_surface_augmenter import apply_translucent_surface

        image = Image.new("RGB", (48, 40), (30, 30, 30))
        material = Image.new("RGB", (100, 100), (250, 40, 40))
        plain = apply_translucent_surface(image, Random(3))
        textured = apply_translucent_surface(image, Random(3), material)
        self.assertEqual(textured.size, image.size)
        self.assertNotEqual(plain.getpixel((24, 20)), textured.getpixel((24, 20)))


# {
#   責務: [PlanRulesTests: 学習画面の計画を読む規則を検証する]
#   処理: [1: 種類ごとの透過合成割合を調べる, 2: 不正な計画を拒否することを確認する]
#   引数: []
#   戻り値: []
#   フィールド: [なし。各試験が一時データの土台を使う]
# }
@unittest.skipUnless(HAS_TORCH, "torch が無いため学習スクリプトの試験を飛ばす")
class PlanRulesTests(DatasetFixtureCase):
    # {
    #   責務: [test_translucent_ratio_follows_selected_kinds: 選んだ種類で透過合成の割合が決まることを確認する]
    #   処理: [1: 透過合成だけ・通常だけ・両方を渡す, 2: 1.0・0.0・0.5になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_translucent_ratio_follows_selected_kinds(self):
        from train_fashionpedia_segmentation import translucent_ratio_for

        self.assertEqual(translucent_ratio_for({"translucent_synthetic": True}), 1.0)
        self.assertEqual(translucent_ratio_for({"clothing_labels": True}), 0.0)
        self.assertEqual(
            translucent_ratio_for({"clothing_labels": True, "translucent_synthetic": True}), 0.5
        )

    # {
    #   責務: [test_load_plan_rejects_unknown_version: 対応していない版の計画を拒否することを確認する]
    #   処理: [1: 版が2の計画を書き出す, 2: load_planがValueErrorを出すことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_load_plan_rejects_unknown_version(self):
        from train_fashionpedia_segmentation import load_plan

        plan = {
            "version": 2,
            "kinds": {"clothing_labels": True},
            "source_dir": str(self.root),
            "material_dir": "",
        }
        path = self.root / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_plan(path)

    # {
    #   責務: [test_load_plan_rejects_missing_material_folder: 素材フォルダが消えた計画を学習前に拒否することを確認する]
    #   処理: [1: 存在しない素材フォルダを指す計画を書き出す, 2: load_planがValueErrorを出すことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_load_plan_rejects_missing_material_folder(self):
        from train_fashionpedia_segmentation import load_plan

        plan = {
            "version": 1,
            "kinds": {"translucent_synthetic": True},
            "source_dir": str(self.root),
            "material_dir": str(self.root / "moved_away"),
        }
        path = self.root / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_plan(path)

    # {
    #   責務: [test_dataset_applies_material_only_when_ratio_allows: 透過合成の割合が0なら画像を変えず、1なら変えることを確認する]
    #   処理: [1: 割合0と1のデータセットで同じサンプルを取り出す, 2: 画素が同じか違うかを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_dataset_applies_material_only_when_ratio_allows(self):
        from fashionpedia_training_dataset import FashionpediaTrainingDataset

        material = self.root / "material.png"
        Image.new("RGB", (32, 32), (250, 40, 40)).save(material)
        plain = FashionpediaTrainingDataset(
            self.root, image_size=64, material_files=[material], translucent_ratio=0.0
        )[0]
        overlaid = FashionpediaTrainingDataset(
            self.root, image_size=64, material_files=[material], translucent_ratio=1.0
        )[0]
        self.assertFalse(torch.equal(plain["pixel_values"], overlaid["pixel_values"]))
        self.assertTrue(torch.equal(plain["labels"], overlaid["labels"]))


if __name__ == "__main__":
    unittest.main()
