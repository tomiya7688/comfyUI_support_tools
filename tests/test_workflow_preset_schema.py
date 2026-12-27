from __future__ import annotations

import unittest

from comfyui_support_tools.shared.workflow_preset.registry import WorkflowPresetRegistry
from comfyui_support_tools.shared.workflow_preset.schema import (
    CAPABILITY_IMAGE_EDIT,
    CAPABILITY_MULTI_REFERENCE_EDIT,
    CAPABILITY_TXT2IMG,
    COMMERCIAL_ALLOWED,
    COMMERCIAL_NON_COMMERCIAL_ONLY,
    KIND_ENUM,
    KIND_INT,
    KIND_TEXT,
    ROLE_DIFFUSION_MODEL,
    ExposedParameter,
    ModelComponent,
    ModelFamilySpec,
    WorkflowPresetError,
    WorkflowPresetSpec,
)


# {
#   責務: [
#     _family_spec: テスト用のモデル世代定義を作る
#   ]
#   処理: [
#     1: 引数の能力と商用区分で ModelFamilySpec を作る
#   ]
#   引数: [
#     capabilities: 対応する能力の集合
#     commercial_use: 商用区分
#     weights_bundled: 重みを同梱するか
#   ]
#   戻り値: [
#     spec: テスト用のモデル世代定義
#   ]
# }
def _family_spec(
    capabilities: frozenset[str] = frozenset({CAPABILITY_TXT2IMG}),
    commercial_use: str = COMMERCIAL_ALLOWED,
    weights_bundled: bool = False,
) -> ModelFamilySpec:
    return ModelFamilySpec(
        family="test-family",
        display_name="Test",
        capabilities=capabilities,
        license_name="Apache-2.0",
        license_url="https://example.invalid/license",
        commercial_use=commercial_use,
        weights_bundled=weights_bundled,
    )


# {
#   責務: [
#     _preset_spec: テスト用の Preset 定義を作る
#   ]
#   処理: [
#     1: 既定で txt2img の最小構成（prompt と拡散モデル）を作る
#     2: 引数で上書きされた項目を反映する
#   ]
#   引数: [
#     preset_id: Preset の識別子
#     capabilities: 提供する能力
#     parameters: 露出パラメータ
#     components: 必要な部品
#     workflow_file: workflow ファイル名
#   ]
#   戻り値: [
#     spec: テスト用の Preset 定義
#   ]
# }
def _preset_spec(
    preset_id: str = "test-preset",
    capabilities: frozenset[str] = frozenset({CAPABILITY_TXT2IMG}),
    parameters: tuple[ExposedParameter, ...] | None = None,
    components: tuple[ModelComponent, ...] | None = None,
    workflow_file: str | None = None,
) -> WorkflowPresetSpec:
    if parameters is None:
        parameters = (
            ExposedParameter(id="prompt", kind=KIND_TEXT, label="プロンプト", required=True),
        )
    if components is None:
        components = (ModelComponent(role=ROLE_DIFFUSION_MODEL, filename="model.safetensors"),)
    return WorkflowPresetSpec(
        preset_id=preset_id,
        title="テスト",
        family="test-family",
        capabilities=capabilities,
        components=components,
        parameters=parameters,
        workflow_file=workflow_file,
    )


# {
#   責務: [WorkflowPresetSchemaTests: Preset スキーマと登録簿の検証規則を確認する]
#   フィールド: [なし: 各 test は独立して登録簿を作る]
# }
class WorkflowPresetSchemaTests(unittest.TestCase):
    # {
    #   責務: [test_valid_preset_registers_and_is_found: 正しい定義が登録でき、検索で取り出せることを確認する]
    #   処理: [
    #     1: 世代と Preset を登録する
    #     2: preset_id で取り出し、同じ定義が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_preset_registers_and_is_found(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec())
        registry.register_preset(_preset_spec())
        self.assertEqual(registry.get_preset("test-preset").preset_id, "test-preset")

    # {
    #   責務: [test_unknown_family_is_rejected: 未登録の世代を参照する Preset を拒否することを確認する]
    #   処理: [
    #     1: 世代を登録せずに Preset を登録しようとする
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_family_is_rejected(self) -> None:
        registry = WorkflowPresetRegistry()
        with self.assertRaises(WorkflowPresetError):
            registry.register_preset(_preset_spec())

    # {
    #   責務: [test_capability_outside_family_is_rejected: 世代が対応しない能力の Preset を拒否することを確認する]
    #   処理: [
    #     1: txt2img のみの世代を登録する
    #     2: image_edit を持つ Preset の登録が拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_capability_outside_family_is_rejected(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec(capabilities=frozenset({CAPABILITY_TXT2IMG})))
        edit_params = (
            ExposedParameter(id="prompt", kind=KIND_TEXT, label="指示", required=True),
            ExposedParameter(id="edit_image", kind="image", label="入力画像", required=True),
        )
        with self.assertRaises(WorkflowPresetError):
            registry.register_preset(
                _preset_spec(
                    capabilities=frozenset({CAPABILITY_IMAGE_EDIT}),
                    parameters=edit_params,
                )
            )

    # {
    #   責務: [test_duplicate_preset_id_is_rejected: 同じ preset_id の二重登録を拒否することを確認する]
    #   処理: [
    #     1: 同じ id の Preset を2回登録する
    #     2: 2回目で WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_preset_id_is_rejected(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec())
        registry.register_preset(_preset_spec())
        with self.assertRaises(WorkflowPresetError):
            registry.register_preset(_preset_spec())

    # {
    #   責務: [test_duplicate_family_is_rejected: 同じ family の二重登録を拒否することを確認する]
    #   処理: [
    #     1: 同じ世代を2回登録する
    #     2: 2回目で WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_family_is_rejected(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec())
        with self.assertRaises(WorkflowPresetError):
            registry.register_family(_family_spec())

    # {
    #   責務: [test_non_commercial_weights_cannot_be_bundled: 非商用ライセンスの重みを同梱できないことを確認する]
    #   処理: [
    #     1: 非商用かつ重み同梱の世代定義を作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_commercial_weights_cannot_be_bundled(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            _family_spec(
                commercial_use=COMMERCIAL_NON_COMMERCIAL_ONLY,
                weights_bundled=True,
            )

    # {
    #   責務: [test_non_commercial_without_bundle_is_accepted: 非商用でも重みを同梱しなければ受け入れることを確認する]
    #   処理: [
    #     1: 非商用・重み非同梱の世代定義を作る
    #     2: 例外が出ず、商用区分が保持されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_commercial_without_bundle_is_accepted(self) -> None:
        spec = _family_spec(commercial_use=COMMERCIAL_NON_COMMERCIAL_ONLY, weights_bundled=False)
        self.assertEqual(spec.commercial_use, COMMERCIAL_NON_COMMERCIAL_ONLY)

    # {
    #   責務: [test_unknown_parameter_id_is_rejected: 共通語彙に無いパラメータ id を拒否することを確認する]
    #   処理: [
    #     1: 語彙に無い id で露出パラメータを作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_parameter_id_is_rejected(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            ExposedParameter(id="unknown_knob", kind=KIND_TEXT, label="不明")

    # {
    #   責務: [test_parameter_kind_must_match_vocabulary: パラメータの種類が語彙と食い違う場合を拒否することを確認する]
    #   処理: [
    #     1: seed（整数）を text の種類で作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_parameter_kind_must_match_vocabulary(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            ExposedParameter(id="seed", kind=KIND_TEXT, label="シード")

    # {
    #   責務: [test_default_must_respect_range_and_choices: 既定値が範囲と選択肢に合うことを確認する]
    #   処理: [
    #     1: 下限より小さい整数の既定値を作る
    #     2: 選択肢にない enum の既定値を作る
    #     3: どちらも WorkflowPresetError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_default_must_respect_range_and_choices(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            ExposedParameter(id="steps", kind=KIND_INT, label="ステップ", default=0, minimum=1)
        with self.assertRaises(WorkflowPresetError):
            ExposedParameter(
                id="sampler",
                kind=KIND_ENUM,
                label="サンプラー",
                default="x",
                choices=("euler", "ddim"),
            )

    # {
    #   責務: [test_enum_requires_choices: enum に選択肢が無い場合を拒否することを確認する]
    #   処理: [
    #     1: 選択肢の無い enum を作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_enum_requires_choices(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            ExposedParameter(id="sampler", kind=KIND_ENUM, label="サンプラー")

    # {
    #   責務: [test_multi_reference_capability_requires_reference_images: 複数参照の能力に reference_images が必要なことを確認する]
    #   処理: [
    #     1: prompt だけを露出して multi_reference_edit の Preset を作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_multi_reference_capability_requires_reference_images(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            _preset_spec(capabilities=frozenset({CAPABILITY_MULTI_REFERENCE_EDIT}))

    # {
    #   責務: [test_workflow_file_must_be_safe_relative_json: workflow ファイル名の安全性と拡張子を確認する]
    #   処理: [
    #     1: 親ディレクトリを含む名前を拒否する
    #     2: 絶対パスを拒否する
    #     3: .json 以外の拡張子を拒否する
    #     4: 安全な相対 .json 名は受け入れる
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_workflow_file_must_be_safe_relative_json(self) -> None:
        for bad in ("../x.json", "/abs/x.json", "sub/x.json", "x.txt", "C:x.json"):
            with self.subTest(workflow_file=bad), self.assertRaises(WorkflowPresetError):
                _preset_spec(workflow_file=bad)
        self.assertEqual(_preset_spec(workflow_file="ok_name.json").workflow_file, "ok_name.json")

    # {
    #   責務: [test_preset_requires_diffusion_model: 拡散モデルの部品が無い Preset を拒否することを確認する]
    #   処理: [
    #     1: 拡散モデル以外の部品だけを持つ Preset を作る
    #     2: WorkflowPresetError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_requires_diffusion_model(self) -> None:
        with self.assertRaises(WorkflowPresetError):
            _preset_spec(components=(ModelComponent(role="vae", filename="vae.safetensors"),))

    # {
    #   責務: [test_missing_components_are_reported_and_unverified_separated: 不足と未確認の部品を分けて報告することを確認する]
    #   処理: [
    #     1: 必須の拡散モデル（一覧に無い）と未確認の VAE を持つ Preset を登録する
    #     2: 利用可能な一覧を空にして検査する
    #     3: 不足に拡散モデルが、未確認に VAE が入ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_components_are_reported_and_unverified_separated(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec())
        components = (
            ModelComponent(role=ROLE_DIFFUSION_MODEL, filename="model.safetensors"),
            ModelComponent(role="vae", filename=None),
        )
        registry.register_preset(_preset_spec(components=components))
        check = registry.find_missing_components("test-preset", available_filenames=[])
        self.assertEqual([c.filename for c in check.missing], ["model.safetensors"])
        self.assertEqual([c.role for c in check.unverified], ["vae"])

    # {
    #   責務: [test_optional_missing_component_is_not_reported: 任意の部品の不足は不足として報告しないことを確認する]
    #   処理: [
    #     1: 任意（required=False）の LoRA を持つ Preset を登録する
    #     2: その LoRA を含まない利用可能一覧で検査する
    #     3: 不足が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_optional_missing_component_is_not_reported(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(_family_spec())
        components = (
            ModelComponent(role=ROLE_DIFFUSION_MODEL, filename="model.safetensors"),
            ModelComponent(role="lora", filename="style.safetensors", required=False),
        )
        registry.register_preset(_preset_spec(components=components))
        check = registry.find_missing_components(
            "test-preset", available_filenames=["model.safetensors"]
        )
        self.assertEqual(check.missing, ())

    # {
    #   責務: [test_list_presets_filters_by_family_and_capability: 世代と能力で Preset を絞り込めることを確認する]
    #   処理: [
    #     1: 2 件の Preset を登録する（能力は txt2img と image_edit）
    #     2: 能力 image_edit で絞ると該当が無いことを確認する
    #     3: 能力 txt2img で絞ると1件だけ返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_list_presets_filters_by_family_and_capability(self) -> None:
        registry = WorkflowPresetRegistry()
        registry.register_family(
            _family_spec(capabilities=frozenset({CAPABILITY_TXT2IMG, CAPABILITY_IMAGE_EDIT}))
        )
        registry.register_preset(_preset_spec(preset_id="a-txt"))
        registry.register_preset(
            _preset_spec(
                preset_id="b-edit",
                capabilities=frozenset({CAPABILITY_IMAGE_EDIT}),
                parameters=(
                    ExposedParameter(id="prompt", kind=KIND_TEXT, label="指示", required=True),
                    ExposedParameter(
                        id="edit_image", kind="image", label="入力画像", required=True
                    ),
                ),
            )
        )
        self.assertEqual(
            [p.preset_id for p in registry.list_presets(capability=CAPABILITY_TXT2IMG)],
            ["a-txt"],
        )
        self.assertEqual(
            [p.preset_id for p in registry.list_presets(family="test-family")],
            ["a-txt", "b-edit"],
        )


if __name__ == "__main__":
    unittest.main()
