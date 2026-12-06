"""モデル学習の実行経路と画面の登録を確かめる。ネットワークや導入は行わない。"""

import ast
import unittest
from pathlib import Path

from scripts.backend.model_training_plan import TrainingInputs
from scripts.backend.model_training_runner import run_training, trainer_command
from scripts.tab_catalog import TAB_CATALOG

ROOT = Path(__file__).resolve().parents[1]


# {
#   責務: [TrainerCommandTests: 学習本体を起動するコマンドの組み立てを確かめる]
#   フィールド: []
# }
class TrainerCommandTests(unittest.TestCase):
    # {
    #   責務: [test_command_runs_trainer_with_plan_and_device: コマンドが学習本体・計画・装置を正しく並べることを確かめる]
    #   処理: [1: 専用環境の Python と計画の場所を渡す, 2: 学習本体のパスと引数を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_command_runs_trainer_with_plan_and_device(self):
        command = trainer_command(ROOT, Path("/env/python"), Path("/plans/plan.json"), "cpu")
        # Windows では区切りが \ になるため、文字列ではなくパスとして比べる
        self.assertEqual(Path(command[0]), Path("/env/python"))
        self.assertEqual(
            Path(command[1]).parts[-3:], ("tools", "model_training", "lora_trainer.py")
        )
        self.assertEqual(command[2], "--plan")
        self.assertEqual(Path(command[3]), Path("/plans/plan.json"))
        self.assertEqual(command[4:], ["--device", "cpu"])


# {
#   責務: [RunTrainingTests: 入力が不備の時に学習を始めないことを確かめる]
#   フィールド: []
# }
class RunTrainingTests(unittest.TestCase):
    # {
    #   責務: [test_invalid_inputs_stop_before_any_setup: 不備があれば理由を出して 1 を返し、環境の用意へ進まないことを確かめる]
    #   処理: [1: 存在しないモデルと空のフォルダを渡す, 2: 戻り値が1で、理由が1件以上出ることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_stop_before_any_setup(self):
        messages = []
        inputs = TrainingInputs(
            base_model="missing.safetensors", data_dir="/no/such", output_dir="/tmp/x"
        )
        code = run_training(ROOT, inputs, messages.append)
        self.assertEqual(code, 1)
        self.assertTrue(messages)
        self.assertTrue(all(message.startswith("・") for message in messages))


# {
#   責務: [TabRegistrationTests: 画面が既存の一覧と同じ順序で登録されていることを確かめる]
#   フィールド: []
# }
class TabRegistrationTests(unittest.TestCase):
    # {
    #   責務: [test_model_training_tab_is_in_catalog_and_app: 画面がカタログと app.py の両方に、同じ名前で登録されていることを確かめる]
    #   処理: [1: カタログに ModelTrainingTab がある, 2: app.py の一覧に同じ名前の登録がある]
    #   引数: []
    #   戻り値: []
    # }
    def test_model_training_tab_is_in_catalog_and_app(self):
        names = [entry[0] for entry in TAB_CATALOG]
        self.assertIn("ModelTrainingTab", names)
        app_source = (ROOT / "scripts" / "app.py").read_text(encoding="utf-8")
        tree = ast.parse(app_source)
        registered = [
            node.elts[1].id
            for node in ast.walk(tree)
            if isinstance(node, ast.Tuple)
            and len(node.elts) == 2
            and isinstance(node.elts[1], ast.Name)
        ]
        self.assertIn("ModelTrainingTab", registered)
        self.assertEqual(names[-1], "ModelTrainingTab")


if __name__ == "__main__":
    unittest.main()
