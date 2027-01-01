from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import scripts.context as app_context


# {
# 責務: [ _Catalog: モデル候補の問い合わせを模擬するカタログを表す ]
# フィールド: [ ]
# }
class _Catalog:
    # {
    # 責務: [ query_choices: API からのモデル候補の問い合わせを模擬し、固定の候補を返す ]
    # 処理: [ 1: 模擬の候補を返す ]
    # 引数: [ _base_url: 接続先 URL（未使用）, _request_get: 取得関数（未使用） ]
    # 戻り値: [ choices: 模擬のモデル候補 ]
    # }
    def query_choices(self, _base_url, _request_get):
        return {
            "checkpoints": ["sdxl/api-checkpoint.safetensors"],
            "unets": ["flux/api-unet.safetensors"],
            "loras": ["sdxl/api-style.safetensors"],
            "vaes": ["sdxl/api-vae.safetensors"],
            "upscalers": [],
            "samplers": [],
        }, []


# {
# 責務: [ _write_file: テスト用のモデルファイルを指定パスに書き出す ]
# 処理: [ 1: 指定パスにファイルを書き出す ]
# 引数: [ path: 書き出し先 ]
# 戻り値: [ ]
# }
def _write_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("model", encoding="utf-8")


# {
# 責務: [ ModelChoiceCatalogTests: モデル候補のカタログで、ワークフロー、既定の根、ローカルと API の統合を検証する ]
# フィールド: [ ]
# }
class ModelChoiceCatalogTests(unittest.TestCase):
    # {
    #   責務: [test_legacy_workflow_is_loadable_after_root_change: 旧workflow配置からモデル候補をcatalog経由で読み込めることを検証する]
    #   処理: [1: 旧配置のworkflowを作る, 2: flow解決とcatalogモデル入力取得の互換性を確認する]
    #   引数: [self: ModelChoiceCatalogTests instance]
    #   戻り値: []
    # }
    def test_legacy_workflow_is_loadable_after_root_change(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            legacy = root / "models" / "flows" / "old.json"
            legacy.parent.mkdir(parents=True)
            legacy.write_text(
                '{"1": {"class_type": "UNETLoader", "inputs": {"unet_name": "anima/model.safetensors"}}}',
                encoding="utf-8",
            )
            with (
                patch.object(app_context, "COMFY_FLOWS_DIR", root / "shared" / "flows"),
                patch.object(app_context, "LEGACY_MODELS_DIR", root / "models"),
                patch.object(app_context, "RUNTIME_BACKEND", "comfyui"),
            ):
                self.assertEqual(app_context.resolve_comfy_flow_path("old.json"), legacy)
                self.assertEqual(app_context.flow_checkpoint_choices("old.json"), ["anima/model.safetensors"])
                fields = app_context.create_configured_generation_backend_catalog().workflow_model_inputs(legacy)
                self.assertEqual(fields, [{
                    "id": "1:unet_name",
                    "label": "UNETLoader / unet_name",
                    "value": "anima/model.safetensors",
                }])

    # {
    # 責務: [ test_a1111_workflow_catalog_returns_no_model_inputs: A1111 のワークフローのカタログがモデル入力を返さないことを確認する ]
    # 処理: [ 1: A1111 のカタログを取得する, 2: モデル入力が無いことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_workflow_catalog_returns_no_model_inputs(self):
        with patch.object(app_context, "RUNTIME_BACKEND", "a1111"):
            catalog = app_context.create_configured_generation_backend_catalog()

        self.assertEqual(catalog.workflow_model_inputs(Path("unused.json")), [])

    # {
    # 責務: [ test_configured_workflow_takes_precedence_over_legacy_copy: 設定されたワークフローが旧版の複製より優先されることを確認する ]
    # 処理: [ 1: 設定と旧版を用意する, 2: 候補を取得する, 3: 設定の内容が使われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_configured_workflow_takes_precedence_over_legacy_copy(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            for folder in [root / "shared" / "flows", root / "models" / "flows"]:
                folder.mkdir(parents=True)
                (folder / "default.json").write_text("{}", encoding="utf-8")
            with (
                patch.object(app_context, "COMFY_FLOWS_DIR", root / "shared" / "flows"),
                patch.object(app_context, "LEGACY_MODELS_DIR", root / "models"),
            ):
                self.assertEqual(app_context.resolve_comfy_flow_path("default.json"), root / "shared" / "flows" / "default.json")

    # {
    # 責務: [ test_load_backend_choices_merges_local_and_api_per_model_kind: モデルの種類ごとに、ローカルと API の候補が統合されることを確認する ]
    # 処理: [ 1: ローカルと API の候補を用意する, 2: 種類ごとに統合する, 3: 統合結果を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_load_backend_choices_merges_local_and_api_per_model_kind(self):
        local = {
            "checkpoints": ["sdxl/local-checkpoint.safetensors"],
            "unets": ["flux/local-unet.safetensors"],
            "loras": ["sdxl/local-style.safetensors"],
            "vaes": ["sdxl/local-vae.safetensors"],
            "upscalers": [],
            "samplers": [],
            "flows": [],
        }
        with (
            patch.object(app_context, "_local_backend_choices", return_value=local),
            patch.object(app_context, "RUNTIME_BACKEND", "comfyui"),
            patch.object(app_context, "requests", SimpleNamespace(get=lambda *_a, **_kw: None)),
            patch.object(app_context, "create_configured_generation_backend_catalog", return_value=_Catalog()),
        ):
            choices, warnings = app_context.load_backend_choices("http://localhost:8188", query_api=True)

        self.assertEqual(choices["checkpoints"], [
            "sdxl/api-checkpoint.safetensors", "sdxl/local-checkpoint.safetensors",
        ])
        self.assertEqual(choices["unets"], ["flux/api-unet.safetensors", "flux/local-unet.safetensors"])
        self.assertEqual(choices["loras"], ["sdxl/api-style.safetensors", "sdxl/local-style.safetensors"])
        self.assertEqual(warnings, [])

    # {
    # 責務: [ test_default_models_root_is_user_data_input_and_legacy_input_models_is_preserved: 既定のモデル根がユーザーデータの入力になり、旧版の入力モデルが保たれることを確認する ]
    # 処理: [ 1: 既定の根を取得する, 2: 旧版の設定を用意する, 3: 両方が期待どおりであることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_default_models_root_is_user_data_input_and_legacy_input_models_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with (
                patch.object(app_context, "APP_DIR", root),
                patch.object(app_context, "USER_DATA_FILE", root / "missing" / "paths.json"),
                patch.object(app_context, "LEGACY_USER_DATA_FILE", root / "missing-legacy.json"),
            ):
                defaults = app_context._load_user_paths()

            self.assertEqual(Path(defaults["models_root"]), root / "user_data" / "input" / "models")
            self.assertEqual(Path(defaults["checkpoints"]), root / "user_data" / "input" / "models" / "checkpoints")

            config = root / "paths.json"
            config.write_text('{"input_models": "D:/models/shared"}', encoding="utf-8")
            with (
                patch.object(app_context, "USER_DATA_FILE", config),
                patch.object(app_context, "LEGACY_USER_DATA_FILE", root / "missing-legacy.json"),
            ):
                migrated = app_context._load_user_paths()
            self.assertEqual(migrated["models_root"], "D:/models/shared")
            self.assertEqual(Path(migrated["checkpoints"]), Path("D:/models/shared") / "checkpoints")


    # {
    # 責務: [ test_a1111_catalog_includes_legacy_model_directories: A1111 のカタログに旧版のモデルフォルダが含まれることを確認する ]
    # 処理: [ 1: 旧版のフォルダを用意する, 2: A1111 のカタログを取得する, 3: 旧版のフォルダが含まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_catalog_includes_legacy_model_directories(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            legacy_models = root / "models"
            legacy_checkpoints = root / "checkpoints"
            _write_file(legacy_checkpoints / "sd15" / "old.safetensors")
            _write_file(legacy_models / "Lora" / "sdxl" / "style.safetensors")
            _write_file(legacy_models / "VAE" / "sdxl" / "vae.safetensors")
            with (
                patch.object(app_context, "RUNTIME_BACKEND", "a1111"),
                patch.object(app_context, "MODELS_DIR", root / "new_models"),
                patch.object(app_context, "CHECKPOINTS_DIR", root / "new_models" / "checkpoints"),
                patch.object(app_context, "LEGACY_MODELS_DIR", legacy_models),
                patch.object(app_context, "LEGACY_CHECKPOINTS_DIRS", (legacy_models / "checkpoints", legacy_checkpoints)),
                patch.object(app_context, "A1111_DIR", root / "webui"),
                patch.object(app_context, "RUNTIME_DIR", root / "webui"),
            ):
                choices = app_context._local_backend_choices()

        self.assertEqual(choices["checkpoints"], ["sd15/old.safetensors"])
        self.assertEqual(choices["loras"], ["sdxl/style.safetensors"])
        self.assertEqual(choices["vaes"], ["sdxl/vae.safetensors"])


    # {
    # 責務: [ test_primary_base_choices_include_unets_only_for_comfyui: 基本モデルの候補に UNet が含まれるのは ComfyUI の場合だけであることを確認する ]
    # 処理: [ 1: 各バックエンドの候補を取得する, 2: UNet の有無を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_primary_base_choices_include_unets_only_for_comfyui(self):
        choices = {"checkpoints": ["checkpoint.safetensors"], "unets": ["unet.safetensors"]}
        with patch.object(app_context, "RUNTIME_BACKEND", "comfyui"):
            comfy_choices = app_context.base_model_choices(choices)
        with patch.object(app_context, "RUNTIME_BACKEND", "a1111"):
            a1111_choices = app_context.base_model_choices(choices)

        self.assertEqual(comfy_choices, ["checkpoint.safetensors", "unet.safetensors"])
        self.assertEqual(a1111_choices, ["checkpoint.safetensors"])

    # {
    # 責務: [ test_local_model_folders_are_kept_in_separate_categories: ローカルのモデルフォルダが種類ごとに別のカテゴリに保たれることを確認する ]
    # 処理: [ 1: 種類の異なるフォルダを用意する, 2: カテゴリを取得する, 3: 別々に保たれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_local_model_folders_are_kept_in_separate_categories(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            models_root = root / "shared_models"
            runtime_root = root / "ComfyUI"
            checkpoints_root = models_root / "checkpoints"
            _write_file(checkpoints_root / "sdxl" / "base.safetensors")
            _write_file(models_root / "diffusion_models" / "flux" / "dev.safetensors")
            _write_file(models_root / "Lora" / "sdxl" / "style.safetensors")
            _write_file(models_root / "VAE" / "sdxl" / "vae.safetensors")
            legacy_models_root = root / "models"
            _write_file(legacy_models_root / "checkpoints" / "sd15" / "old.safetensors")
            _write_file(legacy_models_root / "Lora" / "sd15" / "old_style.safetensors")
            (legacy_models_root / "flows").mkdir(parents=True)
            (legacy_models_root / "flows" / "old.json").write_text("{}", encoding="utf-8")
            _write_file(runtime_root / "models" / "loras" / "flux" / "style.safetensors")

            with (
                patch.object(app_context, "MODELS_DIR", models_root),
                patch.object(app_context, "CHECKPOINTS_DIR", checkpoints_root),
                patch.object(app_context, "LEGACY_MODELS_DIR", legacy_models_root),
                patch.object(app_context, "LEGACY_CHECKPOINTS_DIRS", (legacy_models_root / "checkpoints", root / "old_checkpoints")),
                patch.object(app_context, "RUNTIME_DIR", runtime_root),
                patch.object(app_context, "COMFY_FLOWS_DIR", root / "flows"),
                patch.object(app_context, "RUNTIME_BACKEND", "comfyui"),
            ):
                choices = app_context._local_backend_choices()

        self.assertEqual(choices["checkpoints"], ["sdxl/base.safetensors", "sd15/old.safetensors"])
        self.assertEqual(choices["unets"], ["flux/dev.safetensors"])
        self.assertEqual(choices["loras"], ["sdxl/style.safetensors", "sd15/old_style.safetensors", "flux/style.safetensors"])
        self.assertEqual(choices["vaes"], ["sdxl/vae.safetensors"])
        self.assertEqual(choices["flows"], ["old.json"])


if __name__ == "__main__":
    unittest.main()
