"""Tests for the workflow preset library (parse, validate, load, purpose search)."""

import json
import tempfile
import unittest
from pathlib import Path

from src.comfyui_support_tools.shared.workflow_preset_library import (
    BUNDLED_PRESET_PATH,
    WorkflowPreset,
    WorkflowPresetError,
    find_presets_by_purpose,
    load_workflow_presets,
    parse_workflow_presets,
)


# {
# 責務: [ _entry: テスト用に1件分のプリセットJSON辞書を作る ]
# 処理: [ 1: 有効な既定値の辞書を作る, 2: 指定されたid・用途で上書きする ]
# 引数: [ preset_id: プリセットid, purpose: 用途 ]
# 戻り値: [ dict: プリセット1件分の辞書 ]
# }
def _entry(preset_id: str = "p1", purpose: str = "キャラクター制作") -> dict:
    return {
        "id": preset_id,
        "purpose": purpose,
        "required_nodes": ["KSampler", "SaveImage"],
        "required_parameters": ["seed"],
    }


# {
# 責務: [ ParseWorkflowPresetsTest: parse_workflow_presetsの成功・失敗を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 正常な一覧を変換する, 2: 必須項目の欠落を検出する, 3: 重複idを検出する, 4: 不正な構造を検出する ]
# }
class ParseWorkflowPresetsTest(unittest.TestCase):
    # {
    # 責務: [ test_valid_presets_are_parsed_into_immutable_tuples: 正常な一覧が不変のプリセットに変換されることを検証する ]
    # 処理: [ 1: 2件の一覧を変換する, 2: idの順序と配列のtuple化を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_valid_presets_are_parsed_into_immutable_tuples(self) -> None:
        presets = parse_workflow_presets({"presets": [_entry("a"), _entry("b", "データセット")]})
        self.assertEqual([p.id for p in presets], ["a", "b"])
        self.assertIsInstance(presets[0], WorkflowPreset)
        self.assertEqual(presets[0].required_nodes, ("KSampler", "SaveImage"))
        self.assertEqual(presets[0].required_parameters, ("seed",))

    # {
    # 責務: [ test_empty_presets_list_is_valid: 空のpresets配列が有効で空の一覧になることを検証する ]
    # 処理: [ 1: 空配列を変換する, 2: 空のtupleが返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_presets_list_is_valid(self) -> None:
        self.assertEqual(parse_workflow_presets({"presets": []}), ())

    # {
    # 責務: [ test_missing_required_key_is_rejected: 必須項目の欠落が検出されることを検証する ]
    # 処理: [ 1: 項目を1つずつ削除する, 2: WorkflowPresetErrorと欠落項目名を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_required_key_is_rejected(self) -> None:
        for key in ("id", "purpose", "required_nodes", "required_parameters"):
            entry = _entry()
            del entry[key]
            with self.subTest(missing=key), self.assertRaises(WorkflowPresetError) as ctx:
                parse_workflow_presets({"presets": [entry]})
            self.assertIn(key, str(ctx.exception))

    # {
    # 責務: [ test_duplicate_id_is_rejected: 重複idが検出されることを検証する ]
    # 処理: [ 1: 同じidの2件を変換する, 2: WorkflowPresetErrorと重複idを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_id_is_rejected(self) -> None:
        with self.assertRaises(WorkflowPresetError) as ctx:
            parse_workflow_presets({"presets": [_entry("same"), _entry("same", "別の用途")]})
        self.assertIn("same", str(ctx.exception))

    # {
    # 責務: [ test_empty_id_or_purpose_is_rejected: 空のidと用途が検出されることを検証する ]
    # 処理: [ 1: idと用途を空白・空文字にして変換する, 2: WorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_id_or_purpose_is_rejected(self) -> None:
        for field, value in (("id", "  "), ("purpose", "")):
            entry = _entry()
            entry[field] = value
            with self.subTest(field=field), self.assertRaises(WorkflowPresetError):
                parse_workflow_presets({"presets": [entry]})

    # {
    # 責務: [ test_non_list_node_or_parameter_is_rejected: 配列でないノード一覧が検出されることを検証する ]
    # 処理: [ 1: required_nodesを文字列にして変換する, 2: WorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_list_node_or_parameter_is_rejected(self) -> None:
        entry = _entry()
        entry["required_nodes"] = "KSampler"
        with self.assertRaises(WorkflowPresetError):
            parse_workflow_presets({"presets": [entry]})

    # {
    # 責務: [ test_wrong_top_level_structure_is_rejected: 不正な最上位構造が検出されることを検証する ]
    # 処理: [ 1: 配列・presetsが配列でない辞書・別キー・Noneを変換する, 2: 各ケースでWorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_wrong_top_level_structure_is_rejected(self) -> None:
        for data in ([], {"presets": {}}, {"items": []}, None):
            with self.subTest(data=data), self.assertRaises(WorkflowPresetError):
                parse_workflow_presets(data)


# {
# 責務: [ LoadWorkflowPresetsTest: JSONファイルからの読込と検証を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 同梱の標準プリセットを読む, 2: 不正なJSONを検出する, 3: 存在しないファイルを検出する, 4: 重複idのファイルを検出する ]
# }
class LoadWorkflowPresetsTest(unittest.TestCase):
    # {
    # 責務: [ test_bundled_standard_preset_loads_with_expected_structure: 同梱の標準プリセットが期待する構造で読めることを検証する ]
    # 処理: [ 1: 同梱JSONを読む, 2: 先頭プリセットのidとノード・パラメータを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_bundled_standard_preset_loads_with_expected_structure(self) -> None:
        presets = load_workflow_presets(BUNDLED_PRESET_PATH)
        self.assertGreaterEqual(len(presets), 1)
        first = presets[0]
        self.assertEqual(first.id, "character-txt2img-basic")
        self.assertIn("CheckpointLoaderSimple", first.required_nodes)
        self.assertIn("checkpoint", first.required_parameters)

    # {
    # 責務: [ test_invalid_json_is_rejected: JSONとして読めないファイルが検出されることを検証する ]
    # 処理: [ 1: 壊れたJSONを一時ファイルに書く, 2: WorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_json_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{ not json", encoding="utf-8")
            with self.assertRaises(WorkflowPresetError):
                load_workflow_presets(path)

    # {
    # 責務: [ test_missing_file_is_rejected: 存在しないファイルが検出されることを検証する ]
    # 処理: [ 1: 存在しないパスを読む, 2: WorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_missing_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(WorkflowPresetError):
                load_workflow_presets(Path(tmp) / "none.json")

    # {
    # 責務: [ test_file_with_duplicate_ids_is_rejected: 重複idを含むファイルが検出されることを検証する ]
    # 処理: [ 1: 同じidの2件を書き出す, 2: 読込時にWorkflowPresetErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_file_with_duplicate_ids_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.json"
            path.write_text(
                json.dumps({"presets": [_entry("x"), _entry("x")]}, ensure_ascii=False),
                encoding="utf-8",
            )
            with self.assertRaises(WorkflowPresetError):
                load_workflow_presets(path)


# {
# 責務: [ FindPresetsByPurposeTest: 用途による検索の結果を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 部分一致で絞り込む, 2: 大文字小文字を区別しない, 3: 該当なしと空検索語を確認する ]
# }
class FindPresetsByPurposeTest(unittest.TestCase):
    # {
    # 責務: [ setUp: 検索テスト用の2件のプリセットを用意する ]
    # 処理: [ 1: 日本語と英語の用途を持つ2件を変換する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # 副作用: [ self.presetsを設定する ]
    # }
    def setUp(self) -> None:
        self.presets = parse_workflow_presets(
            {"presets": [_entry("a", "キャラクター制作"), _entry("b", "Dataset Cleaning")]}
        )

    # {
    # 責務: [ test_matches_by_partial_purpose: 用途の部分一致で検索できることを検証する ]
    # 処理: [ 1: 日本語の一部で検索する, 2: 一致したidを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_matches_by_partial_purpose(self) -> None:
        found = find_presets_by_purpose(self.presets, "キャラクター")
        self.assertEqual([p.id for p in found], ["a"])

    # {
    # 責務: [ test_match_ignores_case: 大文字小文字を区別せず検索できることを検証する ]
    # 処理: [ 1: 小文字の英単語で検索する, 2: 大文字の用途が一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_match_ignores_case(self) -> None:
        found = find_presets_by_purpose(self.presets, "dataset")
        self.assertEqual([p.id for p in found], ["b"])

    # {
    # 責務: [ test_no_match_returns_empty_tuple: 該当なしの検索が空のtupleを返すことを検証する ]
    # 処理: [ 1: 存在しない用途で検索する, 2: 空のtupleを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_no_match_returns_empty_tuple(self) -> None:
        self.assertEqual(find_presets_by_purpose(self.presets, "存在しない用途"), ())

    # {
    # 責務: [ test_blank_keyword_returns_all_presets: 空白だけの検索語が全件を返すことを検証する ]
    # 処理: [ 1: 空白だけの語で検索する, 2: 全2件が返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_blank_keyword_returns_all_presets(self) -> None:
        found = find_presets_by_purpose(self.presets, "  ")
        self.assertEqual(len(found), 2)


if __name__ == "__main__":
    unittest.main()
