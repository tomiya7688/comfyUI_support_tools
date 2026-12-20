"""Tests for recording mascot settings into the Run Manifest."""

import copy
import json
import re
import unittest

from src.comfyui_support_tools.shared.contracts.mascot_prompt import (
    AdoptedItem,
    MascotPromptResult,
)
from src.comfyui_support_tools.shared.mascot_run_record import mascot_settings_for_manifest

# 人物向けの語（出力に含めてはいけない語）
_PERSON_WORDS = re.compile(r"\b(?:body|outfit|underwear|age)\b", re.IGNORECASE)


# {
#   責務: [_prompt_result: 採用順を確認できる固定のプロンプト展開結果を作る]
#   処理: [種別・代表色・差分由来の採用項目を、この順で持つMascotPromptResultを返す]
#   引数: []
#   戻り値: [MascotPromptResult: テスト用の展開結果]
# }
def _prompt_result() -> MascotPromptResult:
    return MascotPromptResult(
        prompt="ghost, #F80808, winter season",
        negative_prompt="blurry, low quality",
        adopted=(
            AdoptedItem(field="kind", value="ghost", source="profile"),
            AdoptedItem(field="palette", value="#F80808", source="variant:winter"),
            AdoptedItem(field="variant.season", value="winter season", source="variant:winter"),
        ),
    )


# {
#   責務: [MascotRunRecordTest: mascot_settings_for_manifestの記録内容と副作用のなさを確認する]
#   処理: [空ID、差分なし、採用順、JSON化、入力の非変更、人物向けキーの除外を個別のテストで確認する]
#   フィールド: []
# }
class MascotRunRecordTest(unittest.TestCase):
    # {
    #   責務: [test_empty_mascot_id_raises: 空のmascot_idを拒否することを確認する]
    #   処理: [空文字と空白のみのmascot_idでValueErrorが出ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_mascot_id_raises(self) -> None:
        for mascot_id in ("", "   "):
            with self.subTest(mascot_id=mascot_id):
                with self.assertRaises(ValueError):
                    mascot_settings_for_manifest(mascot_id, None, _prompt_result())

    # {
    #   責務: [test_variant_none_is_kept: variant_idのNoneがそのまま残ることを確認する]
    #   処理: [variant_id=Noneで呼び、戻り値のvariant_idがNoneであることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_variant_none_is_kept(self) -> None:
        settings = mascot_settings_for_manifest("ghost-test", None, _prompt_result())
        self.assertIsNone(settings["variant_id"])
        self.assertEqual(settings["mascot_id"], "ghost-test")

    # {
    #   責務: [test_expansion_order_matches_adopted: 採用項目の並び順が保たれることを確認する]
    #   処理: [mascot_expansionの各要素のfield・text・sourceが採用順と一致することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_expansion_order_matches_adopted(self) -> None:
        result = _prompt_result()
        settings = mascot_settings_for_manifest("ghost-test", "winter", result)
        expected = [
            {"field": item.field, "text": item.value, "source": item.source}
            for item in result.adopted
        ]
        self.assertEqual(settings["mascot_expansion"], expected)
        self.assertEqual(settings["mascot_prompt"], result.prompt)
        self.assertEqual(settings["mascot_negative_prompt"], result.negative_prompt)

    # {
    #   責務: [test_result_is_json_serializable: 戻り値がJSONへ変換できることを確認する]
    #   処理: [json.dumpsが例外を出さず、読み戻した内容が元の辞書と一致することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_result_is_json_serializable(self) -> None:
        settings = mascot_settings_for_manifest("ghost-test", "winter", _prompt_result())
        dumped = json.dumps(settings, ensure_ascii=False)
        self.assertEqual(json.loads(dumped), settings)

    # {
    #   責務: [test_inputs_not_mutated: 入力の展開結果と引数が変わらないことを確認する]
    #   処理: [呼び出し前後で展開結果の内容を比較し、戻り値の変更が入力へ波及しないことも確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_inputs_not_mutated(self) -> None:
        result = _prompt_result()
        before = copy.deepcopy(result)
        settings = mascot_settings_for_manifest("ghost-test", "winter", result)
        self.assertEqual(result, before)
        # 戻り値を書き換えても入力側に影響しないことを確認する
        settings["mascot_expansion"][0]["text"] = "changed"
        self.assertEqual(result, before)

    # {
    #   責務: [test_no_person_related_keys: 出力に人物向けのキーや語が含まれないことを確認する]
    #   処理: [キー名と値の文字列に人物向けの語が無いことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_no_person_related_keys(self) -> None:
        settings = mascot_settings_for_manifest("ghost-test", "winter", _prompt_result())
        self.assertEqual(
            set(settings),
            {
                "mascot_id",
                "variant_id",
                "mascot_prompt",
                "mascot_negative_prompt",
                "mascot_expansion",
            },
        )
        dumped = json.dumps(settings, ensure_ascii=False)
        self.assertIsNone(_PERSON_WORDS.search(dumped))


if __name__ == "__main__":
    unittest.main()
