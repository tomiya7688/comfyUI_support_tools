"""Txt2Img Capability Router（用途・VRAM・ライセンス条件による手法選択）の検証テスト。"""

import unittest

from src.comfyui_support_tools.shared.txt2img_capability_router import (
    SOURCE_AUTO,
    SOURCE_MANUAL,
    SOURCE_NONE,
    GenerationCapability,
    GenerationIntent,
    route_txt2img,
)


# {
#   責務: [_capability: テスト用の能力宣言を短い引数で作る]
#   処理: [1: 既定値を持つGenerationCapabilityを作り、指定された項目で上書きする]
#   引数: [method_id: 手法の識別子, use_cases: 対応用途の並び, その他: GenerationCapabilityの項目]
#   戻り値: [GenerationCapability: テスト用の能力宣言]
# }
def _capability(method_id: str, use_cases, **overrides) -> GenerationCapability:
    values = {
        "family": method_id,
        "use_cases": frozenset(use_cases),
        "min_vram_gb": 8.0,
        "commercial_use_allowed": True,
        "lora_families": frozenset(),
        "lifecycle": "supported",
        "priority": 0,
        "license_name": "Apache-2.0",
    }
    values.update(overrides)
    return GenerationCapability(method_id=method_id, **values)


# {
#   責務: [_table: テスト用の能力表（用途・VRAM・ライセンス・LoRAの違いを含む）を返す]
#   処理: [1: 大規模な高品質手法、軽量手法、アニメ手法、非商用手法を並べた能力表を作る]
#   引数: []
#   戻り値: [list[GenerationCapability]: テスト用の能力表]
# }
def _table() -> list[GenerationCapability]:
    return [
        _capability(
            "large_general",
            ["general", "typography"],
            min_vram_gb=24.0,
            lifecycle="recommended",
            priority=0,
        ),
        _capability(
            "light_general",
            ["general", "fast_draft"],
            min_vram_gb=8.0,
            priority=1,
        ),
        _capability(
            "anime_family",
            ["anime"],
            min_vram_gb=8.0,
            lora_families=frozenset({"sdxl-anime"}),
        ),
        _capability(
            "research_only",
            ["general"],
            min_vram_gb=12.0,
            commercial_use_allowed=False,
            license_name="Non-Commercial",
            priority=0,
        ),
        _capability(
            "typo_poster",
            ["typography"],
            min_vram_gb=12.0,
            priority=1,
        ),
    ]


# {
#   責務: [Txt2ImgCapabilityRouterTests: 手法選択の条件・順序・結果の規則を検証する]
#   フィールド: []
#   処理: [
#     1: 各規則について期待どおりの結果または例外になることを確認する
#   ]
#   引数: []
#   戻り値: [None: 検証の成否はassertionで表す]
# }
class Txt2ImgCapabilityRouterTests(unittest.TestCase):
    """手法選択の条件・順序・結果の規則を検証する。"""

    # {
    #   責務: [同じ資源条件でも用途により候補が変わることを検証する]
    #   処理: [
    #     1: 用途general・animeで同じVRAMの要求を与える
    #     2: 選ばれた手法がそれぞれ異なることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_same_request_changes_choice_by_use_case(self) -> None:
        """用途が違えば、同じ資源条件でも候補が変わる。"""
        general = route_txt2img(GenerationIntent("general", 24.0), _table())
        anime = route_txt2img(GenerationIntent("anime", 24.0), _table())
        self.assertEqual(general.selected_method_id, "large_general")
        self.assertEqual(anime.selected_method_id, "anime_family")

    # {
    #   責務: [VRAM不足の大規模手法が選ばれないことを検証する]
    #   処理: [
    #     1: 利用可能8GBで要求する
    #     2: 大規模手法が除外され必要VRAMが理由に残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_low_vram_excludes_large_model(self) -> None:
        """VRAMが不足する大規模手法は選ばれず、除外理由に必要VRAMが残る。"""
        result = route_txt2img(GenerationIntent("general", 8.0), _table())
        self.assertEqual(result.selected_method_id, "light_general")
        rejected = dict(result.rejected)
        self.assertIn("必要VRAM 24.0GB > 利用可能 8.0GB", rejected["large_general"])

    # {
    #   責務: [タイポグラフィ要求で対応手法が優先されることを検証する]
    #   処理: [
    #     1: typography要求で選択する
    #     2: 代替候補の並びを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_typography_request_prefers_typography_capable_method(self) -> None:
        """タイポグラフィの要求では、その用途に対応する手法が選ばれる。"""
        result = route_txt2img(GenerationIntent("typography", 24.0), _table())
        self.assertEqual(result.selected_method_id, "large_general")
        self.assertEqual(result.fallback_method_ids, ("typo_poster",))

    # {
    #   責務: [必須LoRA家系で候補が絞られることを検証する]
    #   処理: [
    #     1: 対応する家系を指定し該当手法が選ばれることを確認する
    #     2: 対応しない家系では候補なしになることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_required_lora_family_filters_incompatible_methods(self) -> None:
        """LoRA家系の指定があれば、対応する家系だけが候補になる。"""
        intent = GenerationIntent("anime", 24.0, required_lora_family="sdxl-anime")
        result = route_txt2img(intent, _table())
        self.assertEqual(result.selected_method_id, "anime_family")
        rejected = route_txt2img(
            GenerationIntent("anime", 24.0, required_lora_family="other"), _table()
        )
        self.assertEqual(rejected.selected_method_id, None)
        self.assertEqual(rejected.source, SOURCE_NONE)

    # {
    #   責務: [商用必須時に非商用手法が自動選択されないことを検証する]
    #   処理: [
    #     1: 商用必須の要求で選択する
    #     2: 非商用手法が選ばれず除外理由に残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_commercial_required_excludes_license_incompatible_method(self) -> None:
        """商用必須のとき、商用利用が許可されない手法は自動選択されない。"""
        commercial = route_txt2img(
            GenerationIntent("general", 24.0, commercial_required=True), _table()
        )
        self.assertNotEqual(commercial.selected_method_id, "research_only")
        self.assertIn("research_only", dict(commercial.rejected))

    # {
    #   責務: [同点時の識別子順と代替候補の順序を検証する]
    #   処理: [
    #     1: 同じ状態・priorityの3手法を与える
    #     2: 識別子の昇順で先頭が選ばれ残りが代替候補になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_fallback_order_and_tie_break_by_method_id(self) -> None:
        """同じ状態・priorityの候補は識別子の昇順で並び、残りが代替候補になる。"""
        table = [
            _capability("b_method", ["general"], priority=0),
            _capability("a_method", ["general"], priority=0),
            _capability("c_method", ["general"], priority=0),
        ]
        result = route_txt2img(GenerationIntent("general", 16.0), table)
        self.assertEqual(result.selected_method_id, "a_method")
        self.assertEqual(result.fallback_method_ids, ("b_method", "c_method"))
        self.assertEqual(result.source, SOURCE_AUTO)

    # {
    #   責務: [状態の順位がpriorityより優先されることを検証する]
    #   処理: [
    #     1: supportedのpriority 0とrecommendedのpriority 9を与える
    #     2: recommendedが先に選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_lifecycle_rank_precedes_priority(self) -> None:
        """recommendedはsupportedより、priorityの値に関係なく先に選ばれる。"""
        table = [
            _capability("supported_first", ["general"], lifecycle="supported", priority=0),
            _capability("recommended_later", ["general"], lifecycle="recommended", priority=9),
        ]
        result = route_txt2img(GenerationIntent("general", 16.0), table)
        self.assertEqual(result.selected_method_id, "recommended_later")
        self.assertEqual(result.fallback_method_ids, ("supported_first",))

    # {
    #   責務: [未検証・利用不可の手法が自動選択されないことを検証する]
    #   処理: [
    #     1: discoveredとunavailableの手法だけを与える
    #     2: 候補なしで両方が除外理由に残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_discovered_and_unavailable_are_never_auto_selected(self) -> None:
        """未検証・利用不可の手法は自動選択の候補から外れる。"""
        table = [
            _capability("discovered_one", ["general"], lifecycle="discovered"),
            _capability("unavailable_one", ["general"], lifecycle="unavailable"),
        ]
        result = route_txt2img(GenerationIntent("general", 24.0), table)
        self.assertIsNone(result.selected_method_id)
        self.assertEqual(result.source, SOURCE_NONE)
        self.assertEqual(len(result.rejected), 2)

    # {
    #   責務: [候補なし時に例外でなく理由つきの結果が返ることを検証する]
    #   処理: [
    #     1: 能力表にない用途で選択する
    #     2: 選択なし・除外理由ありの結果になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_no_candidate_returns_reason_without_exception(self) -> None:
        """条件を満たす候補がない時は例外にせず、除外理由つきの結果を返す。"""
        result = route_txt2img(GenerationIntent("landscape", 4.0), _table())
        self.assertIsNone(result.selected_method_id)
        self.assertEqual(result.source, SOURCE_NONE)
        self.assertEqual(result.fallback_method_ids, ())
        self.assertTrue(result.reason)
        self.assertEqual(len(result.rejected), len(_table()))

    # {
    #   責務: [能力表が空の時に理由つきの結果が返ることを検証する]
    #   処理: [
    #     1: 空の能力表で選択する
    #     2: 能力表が空という理由が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_empty_table_returns_reason(self) -> None:
        """能力表が空の時は、空であることを理由に含む結果を返す。"""
        result = route_txt2img(GenerationIntent("general", 24.0), [])
        self.assertIsNone(result.selected_method_id)
        self.assertIn("能力表が空", result.reason)

    # {
    #   責務: [手動指定が自動結果より優先され未達条件が残ることを検証する]
    #   処理: [
    #     1: 手動指定で低VRAMの大規模手法を指定する
    #     2: 手動採用と未達のVRAM条件が理由に残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_manual_override_selects_named_method(self) -> None:
        """手動指定は自動結果より優先され、未達の条件が説明に残る。"""
        intent = GenerationIntent("general", 8.0, manual_method_id="large_general")
        result = route_txt2img(intent, _table())
        self.assertEqual(result.selected_method_id, "large_general")
        self.assertEqual(result.source, SOURCE_MANUAL)
        self.assertEqual(result.fallback_method_ids, ())
        self.assertIn("必要VRAM 24.0GB > 利用可能 8.0GB", result.reason)

    # {
    #   責務: [能力表にない手動指定が理由つきで返ることを検証する]
    #   処理: [
    #     1: 能力表にない識別子を手動指定する
    #     2: 選択なしと識別子を含む理由が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_manual_unknown_method_returns_reason(self) -> None:
        """能力表にない手動指定は、理由つきの結果として返す。"""
        intent = GenerationIntent("general", 24.0, manual_method_id="missing")
        result = route_txt2img(intent, _table())
        self.assertIsNone(result.selected_method_id)
        self.assertEqual(result.source, SOURCE_NONE)
        self.assertIn("missing", result.reason)

    # {
    #   責務: [能力表の並び順に結果が依存しないことを検証する]
    #   処理: [
    #     1: 能力表を順と逆順で与える
    #     2: 両方の結果が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_result_does_not_depend_on_input_order(self) -> None:
        """能力表の並び順を変えても、結果は同じになる。"""
        forward = route_txt2img(GenerationIntent("general", 16.0), _table())
        backward = route_txt2img(GenerationIntent("general", 16.0), list(reversed(_table())))
        self.assertEqual(forward, backward)

    # {
    #   責務: [識別子の重複がValueErrorになることを検証する]
    #   処理: [
    #     1: 同じ識別子の手法を2件与える
    #     2: ValueErrorが送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_duplicate_method_id_is_rejected(self) -> None:
        """同じ識別子の能力が重複する場合はValueErrorにする。"""
        table = [_capability("same", ["general"]), _capability("same", ["general"])]
        with self.assertRaises(ValueError):
            route_txt2img(GenerationIntent("general", 16.0), table)

    # {
    #   責務: [不正な能力宣言・要求がValueErrorになることを検証する]
    #   処理: [
    #     1: 空の識別子・空の用途・負のVRAM・未知の状態を順に与える
    #     2: 各々でValueErrorが送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None: 検証の成否はassertionで表す]
    # }
    def test_invalid_declarations_are_rejected(self) -> None:
        """不正な能力宣言・要求はValueErrorにする。"""
        with self.assertRaises(ValueError):
            _capability("", ["general"])
        with self.assertRaises(ValueError):
            _capability("no_use", [])
        with self.assertRaises(ValueError):
            _capability("negative_vram", ["general"], min_vram_gb=-1.0)
        with self.assertRaises(ValueError):
            _capability("unknown_state", ["general"], lifecycle="whatever")
        with self.assertRaises(ValueError):
            GenerationIntent("", 8.0)
        with self.assertRaises(ValueError):
            GenerationIntent("general", -1.0)


if __name__ == "__main__":
    unittest.main()
