from __future__ import annotations

import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import context
from scripts.backend.local_model_evidence import _model_roots, classify_local_model_choice
from scripts.backend.model_choice_classification import classify_base_model_choice
from scripts.backend.prompt_lora_compatibility import validate_prompt_loras
from src.comfyui_support_tools.shared.model_identity import ModelFamily, ModelKind


# {
# 責務: [ _write_header: 指定系統のヘッダーを持つ模擬の safetensors ファイルを書き出す ]
# 処理: [ 1: ヘッダー内容を組み立てる, 2: ファイルへ書き出す ]
# 引数: [ path: 書き出し先, family: 模型の系統 ]
# 戻り値: [ ]
# }
def _write_header(path: Path, family: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = json.dumps({"__metadata__": {"ss_base_model_version": family}}).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(header)) + header)


# {
# 責務: [ _write_shapes: テンソル形状だけを持つ模擬の safetensors ファイルを書き出す ]
# 処理: [ 1: 形状の内容を組み立てる, 2: ファイルへ書き出す ]
# 引数: [ path: 書き出し先, shapes: テンソル形状一覧 ]
# 戻り値: [ ]
# }
def _write_shapes(path: Path, shapes: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = json.dumps({key: {"shape": list(shape)} for key, shape in shapes.items()}).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(header)) + header)


# {
# 責務: [ LocalModelEvidenceTests: ローカルモデルの根拠情報から系統と互換性を判定する振る舞いを検証する ]
# フィールド: [ ]
# }
class LocalModelEvidenceTests(unittest.TestCase):
    # {
    # 責務: [ test_structure_only_checkpoint_and_lora_mismatch_stops_generation: 形状だけのチェックポイントと LoRA の系統が合わない時に生成を止めることを確認する ]
    # 処理: [ 1: 形状だけのモデルを用意する, 2: LoRA と組み合わせて判定する, 3: 生成が止まることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_structure_only_checkpoint_and_lora_mismatch_stops_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _write_shapes(root / "base.safetensors", {
                "model.diffusion_model.input_blocks.0.0.weight": (320, 4, 3, 3),
                "model.diffusion_model.input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight": (640, 768),
            })
            name = "lora_unet_input_blocks_4_1_transformer_blocks_0_attn2_to_k"
            _write_shapes(root / "style.safetensors", {
                name + ".lora_down.weight": (16, 2048), name + ".lora_up.weight": (640, 16),
            })
            with patch("scripts.backend.local_model_evidence._model_roots", return_value=[root]):
                logs = []
                with self.assertRaisesRegex(ValueError, "生成を中止"):
                    validate_prompt_loras(
                        "<lora:style:1>", "base.safetensors",
                        {"checkpoints": ["base.safetensors"], "loras": ["style.safetensors"]}, logs.append,
                    )
                self.assertIn("tensor", logs[0])

    # {
    # 責務: [ test_replaced_structure_only_model_invalidates_cached_classification: 形状だけのモデルを差し替えると、キャッシュされた分類が無効になることを確認する ]
    # 処理: [ 1: モデルを分類して結果をキャッシュする, 2: モデルを差し替える, 3: 分類が更新されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_replaced_structure_only_model_invalidates_cached_classification(self):
        path = self.root / "base.safetensors"
        shapes = {
            "model.diffusion_model.input_blocks.0.0.weight": (320, 4, 3, 3),
            "model.diffusion_model.input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight": (640, 768),
        }
        _write_shapes(path, shapes)
        self.assertEqual(classify_local_model_choice(path.name, ModelKind.CHECKPOINT).family, ModelFamily.SD_1_5)
        before = path.stat()
        shapes["model.diffusion_model.input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight"] = (640, 2048)
        _write_shapes(path, shapes)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
        self.assertEqual(classify_local_model_choice(path.name, ModelKind.CHECKPOINT).family, ModelFamily.SDXL)

    # {
    # 責務: [ setUp: 各テストの前に一時ディレクトリとモデルの根を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        roots = patch("scripts.backend.local_model_evidence._model_roots", return_value=[self.root])
        self.roots = roots.start()
        self.addCleanup(roots.stop)

    # {
    # 責務: [ test_catalog_classifier_uses_metadata_for_generic_filename: 汎用的なファイル名でもメタデータから系統が判定されることを確認する ]
    # 処理: [ 1: 汎用名のモデルを用意する, 2: カタログの分類器で判定する, 3: メタデータによる系統を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_catalog_classifier_uses_metadata_for_generic_filename(self):
        _write_header(self.root / "base.safetensors", "sdxl_base_v1-0")
        result = classify_base_model_choice("base.safetensors", {"checkpoints": ["base.safetensors"]})
        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertIn("metadata ss_base_model_version", result.family_reason)

    # {
    #   責務: [test_checkpoint_roots_follow_selected_catalog: checkpoint分類が選択中catalogのruntime配置先を使うことを検証する]
    #   処理: [各backend設定でruntime checkpoint rootがcatalogの宣言と一致することを確認する]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_checkpoint_roots_follow_selected_catalog: チェックポイントの探索先が選択中のカタログに従うことを確認する ]
    # 処理: [ 1: カタログを切り替える, 2: 探索先を取得する, 3: 選択中のカタログの根を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_checkpoint_roots_follow_selected_catalog(self):
        runtime = self.root / "runtime"
        with patch.object(context, "RUNTIME_DIR", runtime):
            with patch.object(context, "RUNTIME_BACKEND", "a1111"):
                a1111_roots = _model_roots(ModelKind.CHECKPOINT)
            with patch.object(context, "RUNTIME_BACKEND", "comfyui"):
                comfyui_roots = _model_roots(ModelKind.CHECKPOINT)

        self.assertIn(runtime / "models" / "Stable-diffusion", a1111_roots)
        self.assertNotIn(runtime / "models" / "checkpoints", a1111_roots)
        self.assertIn(runtime / "models" / "checkpoints", comfyui_roots)
        self.assertNotIn(runtime / "models" / "Stable-diffusion", comfyui_roots)

    # {
    # 責務: [ test_a1111_checkpoint_display_hash_resolves_local_header: A1111 の表示ハッシュからローカルのヘッダーが解決されることを確認する ]
    # 処理: [ 1: 表示ハッシュを指定する, 2: ローカルのヘッダーを解決する, 3: 一致するファイルを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_checkpoint_display_hash_resolves_local_header(self):
        _write_header(self.root / "base.safetensors", "sdxl")
        name = "base.safetensors [012345abcd]"
        result = classify_base_model_choice(name, {"checkpoints": [name]})
        self.assertEqual(result.family, ModelFamily.SDXL)

    # {
    # 責務: [ test_a1111_lora_stem_finds_unique_nested_file_and_metadata: A1111 の LoRA 名から一意の入れ子ファイルとメタデータが見つかることを確認する ]
    # 処理: [ 1: 入れ子のディレクトリに LoRA を置く, 2: 名前から検索する, 3: 一意のファイルとメタデータを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_lora_stem_finds_unique_nested_file_and_metadata(self):
        _write_header(self.root / "base.safetensors", "flux1")
        _write_header(self.root / "nested" / "style.safetensors", "sdxl")
        with self.assertRaisesRegex(ValueError, "生成を中止"):
            validate_prompt_loras(
                "<lora:style:1>", "base.safetensors",
                {"checkpoints": ["base.safetensors"], "loras": ["style", "nested/style.safetensors"]},
                lambda _message: None,
            )

    # {
    # 責務: [ test_a1111_stem_with_multiple_local_matches_remains_unknown: A1111 の名前に複数の一致がある時、系統が不明のまま残ることを確認する ]
    # 処理: [ 1: 同名の複数ファイルを置く, 2: 検索して系統を判定する, 3: 不明のままであることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_stem_with_multiple_local_matches_remains_unknown(self):
        _write_header(self.root / "sdxl" / "style.safetensors", "sdxl")
        _write_header(self.root / "flux" / "style.safetensors", "flux1")
        result = classify_local_model_choice("style", ModelKind.LORA)
        self.assertEqual(result.family, ModelFamily.UNKNOWN)

    # {
    # 責務: [ test_dotted_lora_api_name_is_an_alias_not_a_file_extension: ドットを含む LoRA の API 名が拡張子ではなく別名として扱われることを確認する ]
    # 処理: [ 1: ドットを含む API 名を解決する, 2: 別名として扱われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_dotted_lora_api_name_is_an_alias_not_a_file_extension(self):
        _write_header(self.root / "base.safetensors", "flux1")
        _write_header(self.root / "style.v1.2.safetensors", "sdxl")
        with self.assertRaisesRegex(ValueError, "生成を中止"):
            validate_prompt_loras(
                "<lora:style.v1.2:1>", "base.safetensors",
                {"checkpoints": ["base.safetensors"], "loras": ["style.v1.2", "style.v1.2.safetensors"]},
                lambda _message: None,
            )

    # {
    # 責務: [ test_api_alias_and_local_filename_use_same_metadata_for_compatibility: API の別名とローカルのファイル名が互換性判定で同じメタデータを使うことを確認する ]
    # 処理: [ 1: API 別名とファイル名を解決する, 2: 同じメタデータが使われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_api_alias_and_local_filename_use_same_metadata_for_compatibility(self):
        _write_header(self.root / "base.safetensors", "flux1")
        _write_header(self.root / "style.safetensors", "sdxl")
        logs = []
        with self.assertRaisesRegex(ValueError, "生成を中止"):
            validate_prompt_loras(
                "<lora:style:1>", "base.safetensors",
                {"checkpoints": ["base.safetensors"], "loras": ["style", "style.safetensors"]}, logs.append,
            )
        self.assertIn("extensionless API alias", logs[0])

    # {
    # 責務: [ test_metadata_mismatch_stops_prompt_generation_for_generic_names: 汎用名でメタデータが一致しない時、プロンプト生成が止まることを確認する ]
    # 処理: [ 1: 汎用名のモデルとメタデータの不一致を用意する, 2: プロンプト生成を試す, 3: 生成が止まることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_metadata_mismatch_stops_prompt_generation_for_generic_names(self):
        _write_header(self.root / "base.safetensors", "flux1")
        _write_header(self.root / "style.safetensors", "sdxl_base_v1-0")
        logs = []
        with self.assertRaisesRegex(ValueError, "生成を中止"):
            validate_prompt_loras(
                "<lora:style:1>", "base.safetensors",
                {"checkpoints": ["base.safetensors"], "loras": ["style.safetensors"]}, logs.append,
            )
        self.assertIn("[incompatible]", logs[0])
        self.assertIn("metadata", logs[0])

    # {
    # 責務: [ test_duplicate_distinct_local_files_keep_family_unknown: 同名だが内容の異なるローカルファイルがあると系統が不明のままになることを確認する ]
    # 処理: [ 1: 内容の異なる重複ファイルを置く, 2: 系統を判定する, 3: 不明のままであることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_duplicate_distinct_local_files_keep_family_unknown(self):
        other = self.root / "other"
        self.roots.return_value = [self.root, other]
        _write_header(self.root / "base.safetensors", "sdxl")
        _write_header(other / "base.safetensors", "flux1")
        result = classify_local_model_choice("base.safetensors", ModelKind.CHECKPOINT)
        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertIn("ambiguous", result.family_reason)

    # {
    # 責務: [ test_duplicate_roots_do_not_make_one_file_ambiguous: 同じファイルを指す重複した根があっても一つのファイルが曖昧にならないことを確認する ]
    # 処理: [ 1: 重複した根を設定する, 2: ファイルを検索する, 3: 一意に解決されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_duplicate_roots_do_not_make_one_file_ambiguous(self):
        self.roots.return_value = [self.root, self.root / "."]
        _write_header(self.root / "base.safetensors", "sdxl")
        self.assertEqual(classify_local_model_choice("base.safetensors", ModelKind.CHECKPOINT).family, ModelFamily.SDXL)

    # {
    # 責務: [ test_broken_header_keeps_path_evidence_and_reports_problem: 壊れたヘッダーでもパスの根拠を残し、問題を報告することを確認する ]
    # 処理: [ 1: 壊れたヘッダーのファイルを用意する, 2: 根拠を取得する, 3: パスの根拠と問題の報告を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_broken_header_keeps_path_evidence_and_reports_problem(self):
        path = self.root / "sdxl" / "base.safetensors"
        path.parent.mkdir()
        path.write_bytes(b"broken")
        result = classify_local_model_choice("sdxl/base.safetensors", ModelKind.CHECKPOINT)
        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertIn("metadata unavailable", result.family_reason)

    # {
    # 責務: [ test_replacing_model_invalidates_header_cache: モデルを差し替えるとヘッダーのキャッシュが無効になることを確認する ]
    # 処理: [ 1: ヘッダーをキャッシュする, 2: モデルを差し替える, 3: 新しいヘッダーが読まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_replacing_model_invalidates_header_cache(self):
        path = self.root / "base.safetensors"
        _write_header(path, "flux1")
        self.assertEqual(classify_local_model_choice(path.name, ModelKind.CHECKPOINT).family, ModelFamily.FLUX)
        before = path.stat()
        _write_header(path, "sdxl_base_v1-0")
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
        self.assertEqual(classify_local_model_choice(path.name, ModelKind.CHECKPOINT).family, ModelFamily.SDXL)

    # {
    # 責務: [ test_catalog_name_cannot_read_metadata_outside_model_roots: カタログの名前から、モデルの根の外のメタデータを読めないことを確認する ]
    # 処理: [ 1: 根の外を指す名前を指定する, 2: メタデータが読まれないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_catalog_name_cannot_read_metadata_outside_model_roots(self):
        _write_header(self.root / "base.safetensors", "sdxl")
        self.roots.return_value = [self.root / "sub"]
        result = classify_local_model_choice("../base.safetensors", ModelKind.CHECKPOINT)
        self.assertEqual(result.family, ModelFamily.UNKNOWN)

    # {
    # 責務: [ test_legacy_lora_root_is_resolved_from_configuration: 旧形式の LoRA 根が設定から解決されることを確認する ]
    # 処理: [ 1: 旧形式の設定を用意する, 2: LoRA の根を解決する, 3: 設定どおりの根であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_legacy_lora_root_is_resolved_from_configuration(self):
        _write_header(self.root / "legacy" / "Lora" / "style.safetensors", "sdxl")
        self.roots.side_effect = _model_roots
        with (
            patch.object(context, "MODELS_DIR", self.root / "shared"),
            patch.object(context, "LEGACY_MODELS_DIR", self.root / "legacy"),
            patch.object(context, "RUNTIME_DIR", self.root / "backend"),
        ):
            result = classify_local_model_choice("style.safetensors", ModelKind.LORA)
        self.assertEqual(result.family, ModelFamily.SDXL)


if __name__ == "__main__":
    unittest.main()
