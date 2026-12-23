from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from scripts import context
from scripts.backend.a1111_backend_catalog import A1111BackendCatalog
from scripts.backend.comfyui_backend_catalog import ComfyUIBackendCatalog
from scripts.backend.generation_backend_catalog_factory import create_generation_backend_catalog


# {
# 責務: [ FakeResponse: HTTP 応答を模擬し、固定の JSON を返す ]
# フィールド: [ payload: 応答 JSON, status_checked: ステータス確認済みか ]
# }
class FakeResponse:
    # {
    # 責務: [ __init__: 模擬応答に返す JSON を保持する ]
    # 処理: [ 1: payload を保持する, 2: ステータス未確認に設定する ]
    # 引数: [ payload: 応答 JSON ]
    # 戻り値: [ ]
    # }
    def __init__(self, payload):
        self.payload = payload

    # {
    # 責務: [ raise_for_status: ステータス確認を模擬し、確認済みに設定する ]
    # 処理: [ 1: status_checked を True にする ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def raise_for_status(self):
        return None

    # {
    # 責務: [ json: 保持している JSON を返す ]
    # 処理: [ 1: 保持している payload を返す ]
    # 引数: [ ]
    # 戻り値: [ payload: 応答 JSON ]
    # }
    def json(self):
        return self.payload


# {
# 責務: [ GenerationBackendCatalogTests: 生成バックエンドのカタログ、機能、モデル一覧の取得を検証する ]
# フィールド: [ ]
# }
class GenerationBackendCatalogTests(unittest.TestCase):
    # {
    #   責務: [GenerationBackendCatalogTests: backend catalog候補とcapabilityの共通契約を検証する]
    # }

    # {
    #   責務: [test_capabilities_are_shared_with_generation_adapters: UI catalogと生成adapterが同じ機能宣言を公開することを検証する]
    #   処理: [A1111とComfyUIのworkflow対応を各catalogのcapabilityから確認する]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_capabilities_are_shared_with_generation_adapters: 機能の宣言が生成アダプターと共有されていることを確認する ]
    # 処理: [ 1: カタログの機能を取得する, 2: アダプターの機能と比較する, 3: 同じ値であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_capabilities_are_shared_with_generation_adapters(self):
        a1111 = create_generation_backend_catalog("a1111")
        comfyui = create_generation_backend_catalog("comfyui")

        self.assertFalse(a1111.capabilities.supports("workflow"))
        self.assertTrue(comfyui.capabilities.supports("workflow"))
        self.assertFalse(a1111.capabilities.supports("model_overrides"))
        self.assertTrue(comfyui.capabilities.supports("model_overrides"))

    # {
    #   責務: [test_runtime_checkpoint_folders_are_backend_specific: 各catalogが従来のruntime checkpoint配置先を公開することを検証する]
    #   処理: [A1111とComfyUIのcatalogが異なるcheckpoint folder名を返すことを確認する]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_runtime_checkpoint_folders_are_backend_specific: チェックポイントのフォルダがバックエンドごとに分かれていることを確認する ]
    # 処理: [ 1: 各バックエンドのフォルダを取得する, 2: バックエンドごとに異なることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_runtime_checkpoint_folders_are_backend_specific(self):
        self.assertEqual(A1111BackendCatalog().runtime_checkpoint_folders, ("Stable-diffusion",))
        self.assertEqual(ComfyUIBackendCatalog().runtime_checkpoint_folders, ("checkpoints",))

    # {
    #   責務: [test_configured_catalog_is_selected_at_context_boundary: context境界が実行時設定に対応するcatalogを返すことを検証する]
    #   処理: [A1111とComfyUIの設定を順に適用し, 対応catalogのcapabilityを確認する]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_configured_catalog_is_selected_at_context_boundary: 設定されたカタログが文脈の境界で選ばれることを確認する ]
    # 処理: [ 1: 設定を切り替える, 2: 文脈を作る, 3: 選ばれたカタログを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_configured_catalog_is_selected_at_context_boundary(self):
        with patch.object(context, "RUNTIME_BACKEND", "a1111"):
            a1111 = context.create_configured_generation_backend_catalog()
        with patch.object(context, "RUNTIME_BACKEND", "comfyui"):
            comfyui = context.create_configured_generation_backend_catalog()

        self.assertFalse(a1111.capabilities.supports("workflow"))
        self.assertTrue(comfyui.capabilities.supports("workflow"))

    # {
    #   責務: [test_prompt_generate_workflow_value_uses_capability: Prompt Generateがworkflow値をcapabilityに応じて保持または除外することを検証する]
    #   処理: [同じworkflow入力に対しA1111では空値, ComfyUIでは選択値を返すことを確認する]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_prompt_generate_workflow_value_uses_capability: プロンプト生成のワークフロー値が機能の宣言に従うことを確認する ]
    # 処理: [ 1: 機能を指定して値を取得する, 2: 機能に従った値になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_prompt_generate_workflow_value_uses_capability(self):
        from scripts.tabs.prompt_generate import PromptGenerateTab

        tab = PromptGenerateTab.__new__(PromptGenerateTab)
        tab.comfy_flow = Mock()
        tab.comfy_flow.get.return_value = " default.json "

        tab.backend_capabilities = create_generation_backend_catalog("a1111").capabilities
        self.assertEqual(tab._workflow_value(), "")

        tab.backend_capabilities = create_generation_backend_catalog("comfyui").capabilities
        self.assertEqual(tab._workflow_value(), "default.json")

    # {
    #   責務: [test_primary_model_choices_are_backend_specific: 主モデル候補がbackend catalogごとに選ばれることを検証する]
    #   処理: [同じcheckpoint/UNet候補mappingを各catalogへ渡し, A1111とComfyUIの結果を比較する]
    #   引数: [self: test instance]
    #   戻り値: []
    # }
    def test_primary_model_choices_are_backend_specific(self):
        choices = {
            "checkpoints": ["checkpoint.safetensors", "checkpoint.safetensors"],
            "unets": ["unet.safetensors", "checkpoint.safetensors"],
        }

        self.assertEqual(
            A1111BackendCatalog().primary_model_choices(choices),
            ["checkpoint.safetensors"],
        )
        self.assertEqual(
            ComfyUIBackendCatalog().primary_model_choices(choices),
            ["checkpoint.safetensors", "unet.safetensors"],
        )

    # {
    # 責務: [ test_a1111_queries_all_catalogs_and_normalizes_api_url: A1111 がすべてのカタログを問い合わせ、API の URL を正規化することを確認する ]
    # 処理: [ 1: URL を指定して問い合わせる, 2: すべてのカタログが取得されることを確認する, 3: URL が正規化されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_queries_all_catalogs_and_normalizes_api_url(self):
        payloads = {
            "sd-models": [{"title": "checkpoint.safetensors"}],
            "loras": [{"name": "character/style"}],
            "sd-vae": [{"model_name": "vae.safetensors"}],
            "upscalers": [{"name": "4x-UltraSharp"}],
            "samplers": [{"name": "Euler a"}],
        }
        calls = []

        # {
        # 責務: [ get: A1111 の取得要求を模擬し、要求先を記録して模擬応答を返す ]
        # 処理: [ 1: url: 要求先, 2: timeout: タイムアウト秒数 ]
        # 引数: [ response: 模擬応答 ]
        # 戻り値: [ ]
        # }
        def get(url, timeout):
            calls.append((url, timeout))
            endpoint = url.rsplit("/", 1)[-1]
            return FakeResponse(payloads[endpoint])

        choices, warnings = A1111BackendCatalog().query_choices(
            "http://localhost:7860/sdapi/v1/txt2img", get
        )

        self.assertEqual(choices, {
            "checkpoints": ["checkpoint.safetensors"],
            "unets": [],
            "loras": ["character/style"],
            "vaes": ["vae.safetensors"],
            "upscalers": ["4x-UltraSharp"],
            "samplers": ["Euler a"],
        })
        self.assertEqual(warnings, [])
        self.assertEqual(calls[0], ("http://localhost:7860/sdapi/v1/sd-models", 5))

    # {
    # 責務: [ test_comfyui_reads_choices_from_object_info: ComfyUI の選択肢が object_info から読み取られることを確認する ]
    # 処理: [ 1: object_info を模擬して取得する, 2: 選択肢が読み取られることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_reads_choices_from_object_info(self):
        values = {
            "CheckpointLoaderSimple": ("ckpt_name", ["model.safetensors"]),
            "UNETLoader": ("unet_name", ["diffusion_models/flux-dev.safetensors"]),
            "LoraLoader": ("lora_name", ["style.safetensors"]),
            "VAELoader": ("vae_name", ["vae.safetensors"]),
            "UpscaleModelLoader": ("model_name", ["upscale.pth"]),
            "KSampler": ("sampler_name", ["euler"]),
        }

        # {
        # 責務: [ get: ComfyUI の取得要求を模擬し、要求先を記録して模擬応答を返す ]
        # 処理: [ 1: url: 要求先, 2: timeout: タイムアウト秒数 ]
        # 引数: [ response: 模擬応答 ]
        # 戻り値: [ ]
        # }
        def get(url, timeout):
            node_name = url.rsplit("/", 1)[-1]
            field, choices = values[node_name]
            return FakeResponse({node_name: {"input": {"required": {field: [choices, {}]}}}})

        choices, warnings = ComfyUIBackendCatalog().query_choices("http://localhost:8188/", get)

        self.assertEqual(choices, {
            "checkpoints": ["model.safetensors"],
            "unets": ["diffusion_models/flux-dev.safetensors"],
            "loras": ["style.safetensors"],
            "vaes": ["vae.safetensors"],
            "upscalers": ["upscale.pth"],
            "samplers": ["euler"],
        })
        self.assertEqual(warnings, [])

    # {
    # 責務: [ test_endpoint_failure_is_reported_without_losing_other_results: 一つの接続先の失敗が報告され、他の結果が失われないことを確認する ]
    # 処理: [ 1: 一部の接続先を失敗させる, 2: 失敗が報告されることを確認する, 3: 他の結果が残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_endpoint_failure_is_reported_without_losing_other_results(self):
        # {
        # 責務: [ get: 一部の接続先で失敗を起こす模擬の取得要求を行う ]
        # 処理: [ 1: url: 要求先, 2: timeout: タイムアウト秒数 ]
        # 引数: [ response: 模擬応答 ]
        # 戻り値: [ ]
        # }
        def get(url, timeout):
            if url.endswith("/samplers"):
                raise RuntimeError("offline")
            if url.endswith("/loras"):
                return FakeResponse([{"name": "style"}])
            if url.endswith("/sd-models"):
                return FakeResponse([{"model_name": "checkpoint"}])
            if url.endswith("/sd-vae"):
                return FakeResponse([{"model_name": "vae"}])
            return FakeResponse([{"name": "upscaler"}])

        choices, warnings = A1111BackendCatalog().query_choices("http://localhost:7860", get)

        self.assertEqual(choices["checkpoints"], ["checkpoint"])
        self.assertEqual(choices["loras"], ["style"])
        self.assertEqual(choices["upscalers"], ["upscaler"])
        self.assertEqual(choices["samplers"], [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("samplers", warnings[0])

    # {
    # 責務: [ test_factory_rejects_unknown_backend: 未知のバックエンド名をファクトリが拒否することを確認する ]
    # 処理: [ 1: 未知の名前でファクトリを呼ぶ, 2: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_factory_rejects_unknown_backend(self):
        with self.assertRaises(ValueError):
            create_generation_backend_catalog("unknown")


if __name__ == "__main__":
    unittest.main()
