"""モデル学習の計画・専用環境の印・装置選択を確かめる。ネットワークは使わない。"""

import importlib.util
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from scripts.backend import model_training_env as env
from scripts.backend.model_training_plan import (
    TrainingInputs,
    build_plan,
    check_data_folder,
    family_for_model,
    validate_inputs,
    write_plan,
)

TRAINER_PATH = Path(__file__).resolve().parents[1] / "tools" / "model_training" / "lora_trainer.py"


# {
#   責務: [make_dataset: 試験用の画像とキャプションのフォルダを作る]
#   処理: [1: 画像を2枚作る, 2: 1枚にだけキャプションを付ける]
#   引数: [root: 作成先のフォルダ]
#   戻り値: [Path: 作成したフォルダ]
# }
def make_dataset(root: Path) -> Path:
    data = root / "data"
    data.mkdir()
    Image.new("RGB", (32, 32), (200, 40, 40)).save(data / "a.png")
    Image.new("RGB", (32, 32), (40, 200, 40)).save(data / "b.png")
    (data / "a.txt").write_text("a red square", encoding="utf-8")
    return data


# {
#   責務: [ModelTrainingPlanTests: 学習の入力検証と計画の作成を試験する]
#   処理: [一時フォルダに学習データを作り、入力の正誤と計画の内容を確かめる]
#   引数: []
#   戻り値: []
#   フィールド: [なし。各試験が一時フォルダを個別に作る]
# }


# {
#   責務: [write_safetensors_header: テンソル本体を含まないsafetensorsのヘッダだけを書く（テスト用）]
#   処理: [1: UNetのcross-attentionとconv_inの形を並べる, 2: ヘッダ長とJSONを書く]
#   引数: [path: 保存先, cross_attention: cross-attentionの次元（768ならSD1.5、2048ならSDXL）]
#   戻り値: [Path: 保存したファイル]
#   副作用: [ファイルを1つ書く]
# }
def write_safetensors_header(path: Path, cross_attention: int) -> Path:
    header = {
        "model.diffusion_model.input_blocks.0.0.weight": {
            "dtype": "F16",
            "shape": [320, 4, 3, 3],
            "data_offsets": [0, 0],
        },
        "model.diffusion_model.input_blocks.1.1.transformer_blocks.0.attn2.to_k.weight": {
            "dtype": "F16",
            "shape": [320, cross_attention],
            "data_offsets": [0, 0],
        },
    }
    body = json.dumps(header).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(body)) + body)
    return path


# {
# 責務: [ ModelTrainingPlanTests: 学習計画の作成と検証を行う ]
# フィールド: [ ]
# }
class ModelTrainingPlanTests(unittest.TestCase):
    # {
    #   責務: [setUp: 試験用の一時フォルダと学習データを用意する]
    #   処理: [一時フォルダを作り、学習データを置く]
    #   引数: []
    #   戻り値: []
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = make_dataset(self.root)

    # {
    #   責務: [tearDown: 一時フォルダを片付ける]
    #   処理: [一時フォルダを削除する]
    #   引数: []
    #   戻り値: []
    # }
    def tearDown(self):
        self.tmp.cleanup()

    # {
    #   責務: [inputs: 試験用の正しい入力を作る]
    #   処理: [既定値の入力を作り、指定された値で上書きする]
    #   引数: [overrides: 上書きする項目]
    #   戻り値: [TrainingInputs: 学習の入力]
    # }
    def inputs(self, **overrides) -> TrainingInputs:
        model = write_safetensors_header(
            self.root / "stable-diffusion-v1-5.safetensors", cross_attention=768
        )
        values = {
            "base_model": str(model),
            "data_dir": str(self.data),
            "output_dir": str(self.root / "out"),
        }
        values.update(overrides)
        return TrainingInputs(**values)

    # {
    #   責務: [test_family_detection: SD1.5 と SDXL を判定し、対象外の系統は拒否することを確かめる]
    #   処理: [1: 系統名の付いた名前を渡す, 2: 略号と例外を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_family_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd15 = write_safetensors_header(
                root / "stable-diffusion-v1-5.safetensors", cross_attention=768
            )
            sdxl = write_safetensors_header(
                root / "sd_xl_base_1.0.safetensors", cross_attention=2048
            )
            self.assertEqual(family_for_model(str(sd15)), "sd15")
            self.assertEqual(family_for_model(str(sdxl)), "sdxl")

    # {
    #   責務: [test_family_comes_from_tensor_layout_not_file_name: ファイル名に目印が無くても、テンソルの形から系統を判定できることを確かめる]
    #   処理: [1: 目印の無い名前でSD1.5・SDXLの形のヘッダを書く, 2: それぞれの系統を判定する]
    #   引数: []
    #   戻り値: []
    # }
    def test_family_comes_from_tensor_layout_not_file_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain15 = write_safetensors_header(root / "model_a.safetensors", cross_attention=768)
            plain_xl = write_safetensors_header(root / "model_b.safetensors", cross_attention=2048)
            self.assertEqual(family_for_model(str(plain15)), "sd15")
            self.assertEqual(family_for_model(str(plain_xl)), "sdxl")

    # {
    #   責務: [test_unreadable_model_is_refused: safetensorsとして読めないファイルを理由付きで拒否することを確かめる]
    #   処理: [1: 壊れたファイルを書く, 2: family_for_modelがValueErrorを出すことを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_unreadable_model_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.safetensors"
            broken.write_bytes(b"not a safetensors file")
            with self.assertRaises(ValueError):
                family_for_model(str(broken))
            with self.assertRaises(ValueError):
                family_for_model(str(Path(tmp) / "missing.safetensors"))

    # {
    #   責務: [test_data_folder_counts_captions: 画像とキャプションの件数を数えることを確かめる]
    #   処理: [1: 画像2枚・キャプション1件のフォルダを調べる, 2: 件数を比べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_data_folder_counts_captions(self):
        check = check_data_folder(str(self.data))
        self.assertEqual((check.image_count, check.caption_count, check.error), (2, 1, ""))

    # {
    #   責務: [test_validate_accepts_good_inputs: 正しい入力では不備が出ないことを確かめる]
    #   処理: [正しい入力で検証し、不備の一覧が空であることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_accepts_good_inputs(self):
        self.assertEqual(validate_inputs(self.inputs()), [])

    # {
    #   責務: [test_validate_reports_each_bad_value: 数値や方式の誤りを理由付きで報告することを確かめる]
    #   処理: [1: 解像度・ステップ・方式を誤った入力を検証する, 2: 不備が3件以上出ることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_reports_each_bad_value(self):
        errors = validate_inputs(self.inputs(resolution=100, steps=0, engine="unknown"))
        self.assertGreaterEqual(len(errors), 3)

    # {
    #   責務: [test_validate_rejects_empty_folder: 画像の無いフォルダを開始させないことを確かめる]
    #   処理: [空のフォルダで検証し、学習フォルダの不備が出ることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_validate_rejects_empty_folder(self):
        empty = self.root / "empty"
        empty.mkdir()
        errors = validate_inputs(self.inputs(data_dir=str(empty)))
        self.assertTrue(any("画像" in message for message in errors))

    # {
    #   責務: [test_build_and_write_plan: 計画の内容と保存を確かめる]
    #   処理: [1: 計画を作る, 2: 保存して読み直し、系統と版を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_and_write_plan(self):
        plan = build_plan(self.inputs())
        saved = write_plan(plan, self.root / "plan" / "plan.json")
        loaded = json.loads(saved.read_text(encoding="utf-8"))
        self.assertEqual(loaded["version"], 1)
        self.assertEqual(loaded["family"], "sd15")
        self.assertEqual(loaded["engine"], "in_app")


# {
#   責務: [ManagedEnvironmentTests: 専用環境の印・指紋・コマンドを、実際の導入を使わずに試験する]
#   処理: [偽の実行関数で導入の呼び出しを数え、印の有無による判定を確かめる]
#   引数: []
#   戻り値: []
#   フィールド: [なし。各試験が一時フォルダを個別に作る]
# }
class ManagedEnvironmentTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダと偽の実行関数を用意する]
    #   処理: [一時フォルダを作り、呼び出し回数を数える実行関数を作る]
    #   引数: []
    #   戻り値: []
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.calls = []

    # {
    #   責務: [tearDown: 一時フォルダを片付ける]
    #   処理: [一時フォルダを削除する]
    #   引数: []
    #   戻り値: []
    # }
    def tearDown(self):
        self.tmp.cleanup()

    # {
    #   責務: [fake_runner: 実際には導入せず、呼び出されたコマンドを記録する]
    #   処理: [コマンドを記録し、成功の結果を返す]
    #   引数: [command: 実行されるコマンド]
    #   戻り値: [SimpleNamespace: 成功を示す結果]
    # }
    def fake_runner(self, command, **kwargs):
        self.calls.append(command)
        # venv 作成のコマンドでは venv の Python が存在する状態を作る
        if command[1:3] == ["-m", "venv"]:
            python = env.venv_python(Path(command[-1]).parent)
            python.parent.mkdir(parents=True, exist_ok=True)
            python.write_text("", encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    # {
    #   責務: [test_first_run_installs_and_second_run_skips: 初回だけ導入し、同じ条件の再実行では導入しないことを確かめる]
    #   処理: [1: 1回目で導入する, 2: 2回目の呼び出し数が増えないことを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_first_run_installs_and_second_run_skips(self):
        logs = []
        self.assertTrue(
            env.ensure_environment(self.root, "python3", self.fake_runner, logs.append, gpu=False)
        )
        first = len(self.calls)
        self.assertGreater(first, 0)
        self.assertTrue(
            env.ensure_environment(self.root, "python3", self.fake_runner, logs.append, gpu=False)
        )
        self.assertEqual(len(self.calls), first)

    # {
    #   責務: [test_gpu_change_triggers_reinstall: GPUの有無が変わると導入し直すことを確かめる]
    #   処理: [CPUで導入後、GPU指定で再実行し、導入コマンドが増えることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_gpu_change_triggers_reinstall(self):
        env.ensure_environment(self.root, "python3", self.fake_runner, lambda _: None, gpu=False)
        before = len(self.calls)
        env.ensure_environment(self.root, "python3", self.fake_runner, lambda _: None, gpu=True)
        self.assertGreater(len(self.calls), before)
        torch_install = [c for c in self.calls if "--index-url" in c]
        self.assertIn(env.TORCH_INDEX_CUDA, torch_install[-1])

    # {
    #   責務: [test_failed_install_leaves_no_marker: 導入が失敗したら印を書かず、次回やり直せることを確かめる]
    #   処理: [失敗する実行関数で導入し、印が無いことと戻り値がFalseであることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_failed_install_leaves_no_marker(self):
        # {
        #   責務: [failing: 常に失敗する導入コマンドの結果を返す]
        #   処理: [失敗の結果（終了コード1）を返す]
        #   引数: [command: 実行されるコマンド, kwargs: 実行時の追加指定]
        #   戻り値: [SimpleNamespace: 失敗を示す結果]
        # }
        def failing(command, **kwargs):
            return SimpleNamespace(returncode=1, stderr="network down")

        ok = env.ensure_environment(self.root, "python3", failing, lambda _: None, gpu=False)
        self.assertFalse(ok)
        self.assertFalse((env.environment_dir(self.root) / env.MARKER_NAME).exists())

    # {
    #   責務: [test_choose_torch_index: GPUの有無で配布元が変わることを確かめる]
    #   処理: [GPUあり・なしの配布元を比べる]
    #   引数: []
    #   戻り値: []
    # }
    def test_choose_torch_index(self):
        self.assertEqual(env.choose_torch_index(True), env.TORCH_INDEX_CUDA)
        self.assertEqual(env.choose_torch_index(False), env.TORCH_INDEX_CPU)


# {
#   責務: [TrainerDeviceTests: 学習本体の装置選択を試験する（torch が無い環境では飛ばす）]
#   処理: [学習本体を読み込み、指定と自動選択の結果を確かめる]
#   引数: []
#   戻り値: []
#   フィールド: [なし。読み込みは試験内で行う]
# }
@unittest.skipUnless(
    importlib.util.find_spec("torch") is not None, "torch が無いため装置選択の試験を飛ばす"
)
class TrainerDeviceTests(unittest.TestCase):
    # {
    #   責務: [test_auto_prefers_available_gpu_else_cpu: 自動選択がGPUを優先し、無ければCPUになることを確かめる]
    #   処理: [学習本体を読み込み、CUDAの有無を偽装して選択結果を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_auto_prefers_available_gpu_else_cpu(self):
        spec = importlib.util.spec_from_file_location("lora_trainer", TRAINER_PATH)
        trainer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(trainer)
        import torch

        original = torch.cuda.is_available
        try:
            torch.cuda.is_available = lambda: True
            self.assertEqual(trainer.choose_device("auto"), "cuda")
            torch.cuda.is_available = lambda: False
            self.assertEqual(trainer.choose_device("auto"), "cpu")
            with self.assertRaises(RuntimeError):
                trainer.choose_device("cuda")
        finally:
            torch.cuda.is_available = original


# {
#   責務: [FullFineTuneTests: 全重みの学習の計画・メモリ見積もり・保存の検証を確かめる]
# }
# {
# 責務: [ FullFineTuneTests: フルファインチューニングのメモリ見積もり、検証、保存の振る舞いを検証する ]
# フィールド: [ ]
# }
class FullFineTuneTests(unittest.TestCase):
    # {
    #   責務: [test_estimate_matches_measured_unet: 実測（SD1.5 UNet、fp32 3.44GB）に見積もりが近いことを確かめる]
    #   処理: [1: 8bit と標準 AdamW の見積もりを求める, 2: 実測の 9.4GB と 13.9GB に近いかを見る]
    # }
    # {
    # 責務: [ test_estimate_matches_measured_unet: フルファインチューニングの見積もりが計測された UNet と一致することを確認する ]
    # 処理: [ 1: UNet の計測値を用意する, 2: 見積もりを算出する, 3: 計測値と一致することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_estimate_matches_measured_unet(self):
        from scripts.backend.model_training_memory import fp32_model_bytes, required_training_bytes

        # 実測は UNet だけを学習した時の値なので、全体も学習する部分も UNet の大きさにする
        fp32 = 860_000_000 * 4
        eight_bit = required_training_bytes(fp32, fp32, 256, 1, True) / 1024**3
        standard = required_training_bytes(fp32, fp32, 256, 1, False) / 1024**3
        self.assertLess(abs(eight_bit - 9.4) / 9.4, 0.1)
        self.assertLess(abs(standard - 13.9) / 13.9, 0.1)
        self.assertEqual(fp32_model_bytes({"a": (2, 3), "b": (4,)}), (6 + 4) * 4)

    # {
    #   責務: [test_frozen_parts_cost_only_their_weights: 凍結する VAE・文章モデルは重みだけ数えることを確かめる]
    #   処理: [1: 同じ全体サイズで学習部分を減らし、差が凍結分の重みだけになるかを見る]
    # }
    # {
    # 責務: [ test_frozen_parts_cost_only_their_weights: 凍結された部分は重みの分だけメモリを消費することを確認する ]
    # 処理: [ 1: 凍結部分を含む構成を用意する, 2: 見積もりを算出する, 3: 重みの分だけ計上されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_frozen_parts_cost_only_their_weights(self):
        import math

        from scripts.backend.model_training_memory import (
            ACTIVATION_RATIO_AT_256,
            OPTIMIZER_STATE_RATIO_8BIT,
            required_training_bytes,
        )

        total = 4_000_000_000
        unet = 3_000_000_000
        frozen = total - unet
        actual = required_training_bytes(total, unet, 256, 1, True)
        # 学習する部分は重み・勾配・状態、凍結分は重みだけ、活性化は学習部分から
        expected = math.ceil(
            unet * (2.0 + OPTIMIZER_STATE_RATIO_8BIT) + frozen + unet * ACTIVATION_RATIO_AT_256
        )
        self.assertEqual(actual, expected)

    # {
    #   責務: [test_unet_bytes_are_selected_by_prefix: UNet の重みだけを接頭辞で選ぶことを確かめる]
    # }
    # {
    # 責務: [ test_unet_bytes_are_selected_by_prefix: UNet のバイト数が接頭辞によって選ばれることを確認する ]
    # 処理: [ 1: 接頭辞付きのパラメータを用意する, 2: バイト数を算出する, 3: 接頭辞に一致する分が選ばれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unet_bytes_are_selected_by_prefix(self):
        from scripts.backend.model_training_memory import unet_fp32_bytes

        shapes = {
            "model.diffusion_model.a.weight": (2, 3),
            "first_stage_model.b.weight": (4, 4),
            "cond_stage_model.c.weight": (8,),
        }
        self.assertEqual(unet_fp32_bytes(shapes), 6 * 4)
        self.assertEqual(unet_fp32_bytes({"x": (1,)}), 0)

    # {
    #   責務: [test_memory_problem_explains_each_case: 空きが不明・足りない・足りる の3通りを確かめる]
    # }
    # {
    # 責務: [ test_memory_problem_explains_each_case: メモリ問題の各ケースで理由が説明されることを確認する ]
    # 処理: [ 1: 各ケースの構成を用意する, 2: 問題の説明を取得する, 3: 各ケースの理由が含まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_memory_problem_explains_each_case(self):
        from scripts.backend.model_training_memory import memory_problem

        gib = 1024**3
        self.assertIn("確かめられない", memory_problem(gib, None))
        self.assertIn("要ります", memory_problem(11 * gib, 12 * gib))
        self.assertEqual(memory_problem(5 * gib, 12 * gib), "")

    # {
    #   責務: [test_full_validation_uses_memory_budget: 全重みの計画は空きメモリで止められることを確かめる]
    #   処理: [1: 試験用の元モデルと画像を作る, 2: 空きが小さい時は止まる, 3: 十分な空きなら通る]
    # }
    # {
    # 責務: [ test_full_validation_uses_memory_budget: フルファインチューニングの検証がメモリ予算を使うことを確認する ]
    # 処理: [ 1: 予算を指定する, 2: 検証を実行する, 3: 予算に基づいて判定されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_full_validation_uses_memory_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = write_safetensors_header(root / "base.safetensors", 768)
            data = make_dataset(root)
            inputs = TrainingInputs(
                str(base), str(data), str(root / "out"), method="full", device="cpu"
            )
            small = validate_inputs(inputs, available=1024)
            self.assertTrue(any("メモリ" in message for message in small))
            big = validate_inputs(inputs, available=1024**4)
            self.assertFalse(any("メモリ" in message for message in big))
            # CUDA は GPU の空きを学習側で確かめるので、ホストの空きでは止めない
            gpu = TrainingInputs(
                str(base), str(data), str(root / "out"), method="full", device="cuda"
            )
            self.assertFalse(
                any("メモリ" in message for message in validate_inputs(gpu, available=1024))
            )

    # {
    #   責務: [test_unknown_method_is_refused: 対応していない方法は不備として返すことを確かめる]
    # }
    # {
    # 責務: [ test_unknown_method_is_refused: 未知の学習方式が拒否されることを確認する ]
    # 処理: [ 1: 未知の方式を指定する, 2: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_method_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = write_safetensors_header(root / "base.safetensors", 768)
            data = make_dataset(root)
            inputs = TrainingInputs(str(base), str(data), str(root / "out"), method="qlora")
            self.assertTrue(any("学習の方法" in message for message in validate_inputs(inputs)))

    # {
    #   責務: [test_full_plan_records_method_and_memory: 全重みの計画に方式・学習率・必要メモリが入ることを確かめる]
    # }
    # {
    # 責務: [ test_full_plan_records_method_and_memory: フルファインチューニングの計画に方式とメモリ量が記録されることを確認する ]
    # 処理: [ 1: 計画を作成する, 2: 方式とメモリ量を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_full_plan_records_method_and_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = write_safetensors_header(root / "base.safetensors", 768)
            data = make_dataset(root)
            inputs = TrainingInputs(
                str(base), str(data), str(root / "out"), method="full", full_learning_rate=2e-6
            )
            plan = build_plan(inputs)
            self.assertEqual(plan["method"], "full")
            self.assertEqual(plan["full_learning_rate"], 2e-6)
            self.assertTrue(plan["use_8bit_optimizer"])
            self.assertGreater(plan["required_bytes"], 0)
            self.assertTrue(plan["output_name"].startswith("trained_unet_"))
            lora = build_plan(TrainingInputs(str(base), str(data), str(root / "out")))
            self.assertNotIn("required_bytes", lora)
            self.assertTrue(lora["output_name"].startswith("trained_lora_"))

    # {
    #   責務: [test_bitsandbytes_is_pinned: 8bit AdamW の固定版が学習環境の固定リストに入っていることを確かめる]
    # }
    # {
    # 責務: [ test_bitsandbytes_is_pinned: bitsandbytes が固定版で指定されていることを確認する ]
    # 処理: [ 1: 要件の指定を読み取る, 2: 固定版であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_bitsandbytes_is_pinned(self):
        self.assertIn("bitsandbytes==0.50.2", env.PINNED_PACKAGES)

    # {
    #   責務: [test_trainer_saves_unet_through_partial_name: 学習本体の保存が一時名を経て改名され、件数と有限性を確かめることを確かめる]
    #   処理: [1: 本体の関数を読み込む, 2: 小さな UNet 相当を保存して検証する, 3: 件数の不一致は止めて一時ファイルを残す]
    # }
    # {
    # 責務: [ test_trainer_saves_unet_through_partial_name: 部分名で指定された UNet が保存処理を通して保存されることを確認する ]
    # 処理: [ 1: 部分名付きの UNet を用意する, 2: 学習器で保存する, 3: 保存された内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_trainer_saves_unet_through_partial_name(self):
        if (
            importlib.util.find_spec("torch") is None
            or importlib.util.find_spec("safetensors") is None
        ):
            self.skipTest("torch と safetensors が必要です")
        import torch

        spec = importlib.util.spec_from_file_location("lora_trainer", TRAINER_PATH)
        trainer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(trainer)

        # {
        # 責務: [ TinyUnet: 保存テスト用の小さな UNet の代わりとなる模擬モデルを表す ]
        # フィールド: [ ]
        # }
        class TinyUnet:
            # {
            # 責務: [ state_dict: 模擬モデルの状態辞書を返す ]
            # 処理: [ 1: 模擬モデルの状態辞書を返す ]
            # 引数: [ ]
            # 戻り値: [ state: 状態辞書 ]
            # }
            def state_dict(self):
                return {"layer.weight": torch.ones(2, 2), "layer.bias": torch.zeros(2)}

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            partial = trainer.save_full_unet(TinyUnet(), output, "trained_unet_test.safetensors")
            self.assertTrue(partial.name.endswith(".partial"))
            count = trainer.verify_saved_unet(partial, 2)
            self.assertEqual(count, 2)
            self.assertFalse(partial.exists())
            self.assertTrue((output / "trained_unet_test.safetensors").is_file())
            with self.assertRaises(FileExistsError):
                trainer.save_full_unet(TinyUnet(), output, "trained_unet_test.safetensors")
            partial2 = trainer.save_full_unet(TinyUnet(), output, "trained_unet_second.safetensors")
            with self.assertRaises(ValueError):
                trainer.verify_saved_unet(partial2, 5)
            self.assertTrue(partial2.exists())


if __name__ == "__main__":
    unittest.main()


# {
#   責務: [ReviewFixTests: レビューで指摘された入力・環境・保存の不具合が直っていることを確かめる]
#   処理: [1: 出力名の安全性を確かめる, 2: 不正な計画を拒むことを確かめる, 3: 環境の印・時間切れ・起動失敗を確かめる]
#   フィールド: []
# }
class ReviewFixTests(unittest.TestCase):
    # {
    #   責務: [test_output_name_must_be_a_plain_safetensors_file: 出力名にフォルダ指定や別形式を使えないことを確かめる]
    #   処理: [1: 親フォルダ・区切り・.ckpt を拒む, 2: 普通の名前は通す]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_name_must_be_a_plain_safetensors_file(self):
        from tools.model_training.lora_trainer import validate_output_name

        for bad in ("../x.safetensors", "sub/x.safetensors", "x.ckpt", ""):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                validate_output_name(bad)
        validate_output_name("trained_lora_1.safetensors")

    # {
    #   責務: [test_checkpoint_files_are_refused: .ckpt を元モデルに使えないことを確かめる]
    #   処理: [1: 系統の判定で .ckpt を拒む]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_files_are_refused(self):
        with self.assertRaises(ValueError):
            family_for_model("old_model.ckpt")

    # {
    #   責務: [test_non_finite_learning_rate_is_refused: NaN の学習率を入力と計画の両方で拒むことを確かめる]
    #   処理: [1: 入力検証で NaN を拒む, 2: 計画の読み込みで NaN を拒む]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_finite_learning_rate_is_refused(self):
        from tools.model_training.lora_trainer import load_plan

        with tempfile.TemporaryDirectory() as tmp:
            data = make_dataset(Path(tmp))
            inputs = TrainingInputs(
                base_model="model.safetensors",
                data_dir=str(data),
                output_dir=str(Path(tmp) / "out"),
                learning_rate=float("nan"),
            )
            self.assertTrue(any("学習率" in error for error in validate_inputs(inputs)))
            plan = {
                "version": 1,
                "base_model": "model.safetensors",
                "family": "sd15",
                "engine": "in_app",
                "data_dir": str(data),
                "output_dir": str(Path(tmp) / "out"),
                "output_name": "x.safetensors",
                "steps": 1,
                "rank": 4,
                "learning_rate": float("nan"),
                "resolution": 512,
            }
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_plan(path)

    # {
    #   責務: [test_marker_that_is_not_an_object_means_setup_needed: 中身が辞書でない印を壊れた印として扱うことを確かめる]
    #   処理: [1: 配列の印を書く, 2: 用意が必要と判定されることを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_marker_that_is_not_an_object_means_setup_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp)
            env.venv_python(env_dir).parent.mkdir(parents=True)
            env.venv_python(env_dir).write_text("", encoding="utf-8")
            (env_dir / env.MARKER_NAME).write_text("[1, 2]", encoding="utf-8")
            self.assertTrue(env.needs_setup(env_dir, env.TORCH_INDEX_CPU))

    # {
    #   責務: [test_timeout_and_launch_errors_return_false: 導入コマンドの時間切れと起動失敗を例外にせず失敗として返すことを確かめる]
    #   処理: [1: 時間切れの runner で False を確かめる, 2: 起動失敗の runner で False を確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_timeout_and_launch_errors_return_false(self):
        import subprocess

        # {
        #   責務: [timeout_runner: 時間切れを起こすコマンド実行関数を作る]
        #   処理: [TimeoutExpired を投げる]
        #   引数: [command: 実行されるコマンド]
        #   戻り値: [なし、または失敗を示す結果]
        # }
        def timeout_runner(command, **kwargs):
            raise subprocess.TimeoutExpired(command, 1)

        # {
        #   責務: [launch_error_runner: 起動に失敗するコマンド実行関数を作る]
        #   処理: [OSError を投げる]
        #   引数: [command: 実行されるコマンド]
        #   戻り値: [なし、または失敗を示す結果]
        # }
        def launch_error_runner(command, **kwargs):
            raise OSError("no such file")

        with tempfile.TemporaryDirectory() as tmp:
            logs = []
            self.assertFalse(
                env.ensure_environment(Path(tmp), "python3", timeout_runner, logs.append, gpu=False)
            )
            self.assertFalse(
                env.ensure_environment(
                    Path(tmp), "python3", launch_error_runner, logs.append, gpu=False
                )
            )

    # {
    #   責務: [test_failed_reinstall_removes_old_marker: 入れ直しの途中で失敗した時、古い印を残さないことを確かめる]
    #   処理: [1: 1回目を成功させる, 2: GPU の有無を変えて2回目を失敗させる, 3: 印が無いことを確かめる]
    #   引数: []
    #   戻り値: []
    # }
    def test_failed_reinstall_removes_old_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []

            # {
            #   責務: [runner: 1回目は成功、2回目以降の pip 導入を失敗させる]
            #   処理: [呼び出しを記録し、条件に応じて結果を返す]
            #   引数: [command: 実行されるコマンド]
            #   戻り値: [なし、または失敗を示す結果]
            # }
            def runner(command, **kwargs):
                calls.append(command)
                if command[1:3] == ["-m", "venv"]:
                    env.venv_python(Path(command[-1]).parent).parent.mkdir(
                        parents=True, exist_ok=True
                    )
                    env.venv_python(Path(command[-1]).parent).write_text("", encoding="utf-8")
                # 2回目（GPU 版への入れ直し）の pip 導入だけ失敗させる
                failing = len(calls) > 4 and "pip" in command
                return SimpleNamespace(returncode=1 if failing else 0, stderr="boom")

            self.assertTrue(
                env.ensure_environment(root, "python3", runner, lambda _: None, gpu=False)
            )
            self.assertFalse(
                env.ensure_environment(root, "python3", runner, lambda _: None, gpu=True)
            )
            self.assertFalse((env.environment_dir(root) / env.MARKER_NAME).exists())
