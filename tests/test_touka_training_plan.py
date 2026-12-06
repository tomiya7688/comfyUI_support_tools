from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.backend.touka_training_plan import (
    KIND_CLOTHING,
    KIND_SYNTHETIC,
    TrainingRequest,
    build_plan,
    inspect_material_folder,
    inspect_source_folder,
    validate_request,
    write_plan,
)


# {
#   責務: [試験用のFashionpedia形式フォルダを作る]
#   処理: [1: 画像を作る, 2: 注釈を作る（指定時のみ）]
#   引数: [root: 作成先, images: 画像件数, annotation: 注釈を作るか]
#   戻り値: [Path: 作成したフォルダ]
# }
def make_source(root: Path, images: int = 2, annotation: bool = True) -> Path:
    (root / "images" / "train2020").mkdir(parents=True)
    for index in range(images):
        (root / "images" / "train2020" / f"img{index}.jpg").write_bytes(b"x")
    if annotation:
        (root / "annotations").mkdir()
        (root / "annotations" / "instances_attributes_train2020.json").write_text(
            "{}", encoding="utf-8"
        )
    return root


# {
#   責務: [試験用の学習条件を作る]
#   処理: [1: 既定値を作る, 2: 指定された値で上書きする]
#   引数: [overrides: 上書きする項目]
#   戻り値: [TrainingRequest: 学習条件]
# }
def request(**overrides) -> TrainingRequest:
    values = dict(
        use_clothing=True,
        use_synthetic=True,
        source_dir="",
        material_dir="",
    )
    values.update(overrides)
    return TrainingRequest(**values)


# {
#   責務: [学習計画の作成・検証・保存を試験する]
#   フィールド: [なし。各試験が一時フォルダを個別に作る]
# }
class TrainingPlanTests(unittest.TestCase):
    # {
    #   責務: [TrainingPlanTests.setUp: 一時フォルダを用意する]
    #   処理: [1: 一時フォルダを作る, 2: 試験で使う保存先を決める]
    #   引数: []
    #   戻り値: []
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    # {
    #   責務: [TrainingPlanTests.tearDown: 一時フォルダを削除する]
    #   処理: [1: 一時フォルダを片付ける]
    #   引数: []
    #   戻り値: []
    # }
    def tearDown(self):
        self.tmp.cleanup()

    # {
    #   責務: [test_source_folder_reports_missing_annotation: 注釈が無い透過させる画像フォルダを不備として報告することを確認する]
    #   処理: [1: 注釈の無いフォルダを検査する, 2: 注釈が無いという理由が出ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_source_folder_reports_missing_annotation(self):
        source = make_source(self.root / "src", annotation=False)
        check = inspect_source_folder(str(source))
        self.assertEqual(check.image_count, 2)
        self.assertFalse(check.annotation_found)
        self.assertIn("注釈JSON", check.error)

    # {
    #   責務: [test_source_folder_accepts_complete_layout: 注釈と画像が揃うフォルダを問題なしとすることを確認する]
    #   処理: [1: 揃ったフォルダを検査する, 2: 件数と注釈の有無、エラーが空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_source_folder_accepts_complete_layout(self):
        check = inspect_source_folder(str(make_source(self.root / "src")))
        self.assertEqual((check.image_count, check.annotation_found, check.error), (2, True, ""))

    # {
    #   責務: [test_missing_folders_are_reported: 存在しないフォルダを不備として報告することを確認する]
    #   処理: [1: 存在しない透過させる画像フォルダと透過素材フォルダを検査する, 2: 両方でエラーが出ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_folders_are_reported(self):
        self.assertIn("見つかりません", inspect_source_folder(str(self.root / "none")).error)
        self.assertIn("見つかりません", inspect_material_folder(str(self.root / "none")).error)

    # {
    #   責務: [test_material_folder_is_optional: 透過素材の参考フォルダが未指定でも不備にならないことを確認する]
    #   処理: [1: 空のパスを検査する, 2: エラーが空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_material_folder_is_optional(self):
        self.assertEqual(inspect_material_folder("").error, "")

    # {
    #   責務: [test_validate_collects_every_problem: 不備が複数あれば全部を文言として返すことを確認する]
    #   処理: [1: 種類なし・フォルダ未指定の入力を検証する, 2: 種類とフォルダの2件の文言が返ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_collects_every_problem(self):
        errors = validate_request(
            request(use_clothing=False, use_synthetic=False, source_dir=""),
            inspect_source_folder(""),
            inspect_material_folder(""),
        )
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("種類" in message for message in errors))
        self.assertTrue(any("透過させる画像フォルダ" in message for message in errors))

    # {
    #   責務: [test_validate_requires_source_folder: 透過させる画像フォルダが空なら開始を止めることを確認する]
    #   処理: [1: フォルダ未指定で検証する, 2: 指定を促す文言が出ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_requires_source_folder(self):
        source = inspect_source_folder("")
        errors = validate_request(request(), source, inspect_material_folder(""))
        self.assertTrue(any("透過させる画像フォルダを指定" in message for message in errors))

    # {
    #   責務: [test_plan_round_trip_keeps_choices: 計画を保存して読み直しても種類・フォルダ・確認の値が残ることを確認する]
    #   処理: [1: 計画を作って保存する, 2: JSONを読み直し、値を比べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_round_trip_keeps_choices(self):
        source = make_source(self.root / "src")
        material = self.root / "material"
        material.mkdir()
        plan = build_plan(
            request(use_clothing=False, source_dir=str(source), material_dir=str(material))
        )
        saved = write_plan(plan, self.root / "out" / "training_plan.json")
        loaded = json.loads(saved.read_text(encoding="utf-8"))
        self.assertEqual(loaded["kinds"], {KIND_CLOTHING: False, KIND_SYNTHETIC: True})
        self.assertEqual(loaded["source_dir"], str(source.resolve()))
        self.assertEqual(loaded["material_dir"], str(material.resolve()))
        self.assertNotIn("consent_confirmed", loaded)


if __name__ == "__main__":
    unittest.main()
