from __future__ import annotations

import dataclasses
import unittest

from comfyui_support_tools.shared.anime_txt2img.family_presets import (
    FAMILY_ANIMAGINE_XL_4,
    FAMILY_GENERIC_NATURAL_LANGUAGE,
    FAMILY_ILLUSTRIOUS_XL_2,
    FAMILY_NOOBAI_XL,
    FAMILY_PRESETS,
    QUALITY_POSITION_PREFIX,
    QUALITY_POSITION_SUFFIX,
    get_family_preset,
    list_family_ids,
)
from comfyui_support_tools.shared.anime_txt2img.lora_routing import (
    LoraRequirement,
    RoutingRequest,
    route_family,
)
from comfyui_support_tools.shared.anime_txt2img.prompt_policy import (
    PromptIntent,
    build_anime_prompt,
    normalize_tag,
)


# {
#   責務: [AnimeFamilyPresetDataTests: family presetの登録内容と検証規則を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class AnimeFamilyPresetDataTests(unittest.TestCase):
    # {
    #   責務: [test_family_ids_are_unique_and_in_registration_order: family IDが重複せず登録順で返ることを確認する]
    #   処理: [
    #     1: 登録済みのfamily IDを取得する
    #     2: 重複が無いことを確認する
    #     3: 想定した4 familyが登録順で並ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_family_ids_are_unique_and_in_registration_order(self) -> None:
        ids = list_family_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            ids,
            (
                FAMILY_ANIMAGINE_XL_4,
                FAMILY_ILLUSTRIOUS_XL_2,
                FAMILY_NOOBAI_XL,
                FAMILY_GENERIC_NATURAL_LANGUAGE,
            ),
        )

    # {
    #   責務: [test_get_family_preset_rejects_unknown_id: 未登録のfamily IDを失敗させることを確認する]
    #   処理: [
    #     1: 未登録のIDでpresetを取得する
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_get_family_preset_rejects_unknown_id(self) -> None:
        with self.assertRaises(ValueError):
            get_family_preset("no_such_family")

    # {
    #   責務: [test_preset_rejects_invalid_quality_position: 不正な品質タグ位置を拒否することを確認する]
    #   処理: [
    #     1: 正しいpresetを複製し、品質タグ位置だけ不正な値にする
    #     2: 生成時にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_rejects_invalid_quality_position(self) -> None:
        base = get_family_preset(FAMILY_ANIMAGINE_XL_4)
        with self.assertRaises(ValueError):
            dataclasses.replace(base, quality_position="middle")

    # {
    #   責務: [test_preset_rejects_inverted_ranges: 最小と最大が逆転した範囲を拒否することを確認する]
    #   処理: [
    #     1: 正しいpresetを複製し、CFG範囲とステップ範囲を逆転させる
    #     2: それぞれ生成時にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_rejects_inverted_ranges(self) -> None:
        base = get_family_preset(FAMILY_ANIMAGINE_XL_4)
        with self.assertRaises(ValueError):
            dataclasses.replace(base, cfg_range=(7.0, 4.0))
        with self.assertRaises(ValueError):
            dataclasses.replace(base, steps_range=(30, 20))

    # {
    #   責務: [test_preset_is_immutable: 登録済みpresetが後から書き換えられないことを確認する]
    #   処理: [
    #     1: 登録済みpresetの表示名へ代入を試みる
    #     2: FrozenInstanceErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_preset_is_immutable(self) -> None:
        preset = FAMILY_PRESETS[0]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            preset.display_name = "changed"  # type: ignore[misc]


# {
#   責務: [PromptPolicyTests: family別のprompt変換（品質タグ位置・除外・警告・negative合成）を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PromptPolicyTests(unittest.TestCase):
    # {
    #   責務: [test_normalize_tag_collapses_spaces_and_lowercases: タグの空白と大小文字を正規化することを確認する]
    #   処理: [
    #     1: 前後と連続の空白を含むタグを正規化する
    #     2: 空白が1つにまとまり小文字になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tag_collapses_spaces_and_lowercases(self) -> None:
        self.assertEqual(normalize_tag("  Blue   Hair "), "blue hair")

    # {
    #   責務: [test_prefix_family_places_quality_tags_first: prefix型の品質タグが先頭に来ることを確認する]
    #   処理: [
    #     1: Illustrious presetでタグを指定してpositiveを組み立てる
    #     2: 品質タグが先頭、利用者のタグが後ろに並ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_prefix_family_places_quality_tags_first(self) -> None:
        preset = get_family_preset(FAMILY_ILLUSTRIOUS_XL_2)
        result = build_anime_prompt(preset, PromptIntent(tags=("1girl", "blue hair")))
        self.assertEqual(
            result.positive,
            "masterpiece, best quality, very aesthetic, absurdres, 1girl, blue hair",
        )

    # {
    #   責務: [test_suffix_family_places_quality_tags_last: suffix型の品質タグが末尾に来ることを確認する]
    #   処理: [
    #     1: 品質タグ位置がsuffixのpresetを用意する
    #     2: 利用者のタグの後ろに品質タグが付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_suffix_family_places_quality_tags_last(self) -> None:
        base = get_family_preset(FAMILY_ANIMAGINE_XL_4)
        preset = dataclasses.replace(base, quality_position=QUALITY_POSITION_SUFFIX)
        result = build_anime_prompt(preset, PromptIntent(tags=("1girl",)))
        self.assertEqual(
            result.positive,
            "1girl, masterpiece, high score, great score, absurdres",
        )
        self.assertEqual(QUALITY_POSITION_PREFIX, base.quality_position)

    # {
    #   責務: [test_duplicate_tags_are_removed_in_first_occurrence_order: 重複タグを初出順で除くことを確認する]
    #   処理: [
    #     1: 大小文字と空白だけが違う重複タグを含むintentを作る
    #     2: 初出の1回だけが残り、順序が保たれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_tags_are_removed_in_first_occurrence_order(self) -> None:
        preset = get_family_preset(FAMILY_NOOBAI_XL)
        result = build_anime_prompt(
            preset,
            PromptIntent(tags=("1girl", "Solo", "1GIRL", "solo")),
        )
        self.assertEqual(
            result.positive,
            "masterpiece, best quality, newest, absurdres, highres, 1girl, solo",
        )

    # {
    #   責務: [test_natural_language_dropped_with_warning_for_tag_family: タグ系familyで自然文が除外され警告されることを確認する]
    #   処理: [
    #     1: 自然文を持つintentをAnimagine presetへ渡す
    #     2: positiveに自然文が含まれず、警告が1件付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_natural_language_dropped_with_warning_for_tag_family(self) -> None:
        preset = get_family_preset(FAMILY_ANIMAGINE_XL_4)
        result = build_anime_prompt(
            preset,
            PromptIntent(tags=("1girl",), natural_language="a girl in a forest"),
        )
        self.assertNotIn("forest", result.positive)
        self.assertEqual(len(result.warnings), 1)

    # {
    #   責務: [test_natural_language_kept_for_generic_family: 自然文対応familyで自然文が残ることを確認する]
    #   処理: [
    #     1: 汎用familyへ自然文を含むintentを渡す
    #     2: 自然文がpositiveに残り、警告が無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_natural_language_kept_for_generic_family(self) -> None:
        preset = get_family_preset(FAMILY_GENERIC_NATURAL_LANGUAGE)
        result = build_anime_prompt(
            preset,
            PromptIntent(tags=("1girl",), natural_language="a girl in a forest"),
        )
        self.assertIn("a girl in a forest", result.positive)
        self.assertEqual(result.warnings, ())

    # {
    #   責務: [test_unknown_rating_raises: family の許可外ratingを失敗させることを確認する]
    #   処理: [
    #     1: 許可されていないratingを指定してpromptを組み立てる
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_rating_raises(self) -> None:
        preset = get_family_preset(FAMILY_NOOBAI_XL)
        with self.assertRaises(ValueError):
            build_anime_prompt(preset, PromptIntent(rating="rating:unknown"))

    # {
    #   責務: [test_rating_is_ignored_with_warning_for_unsupported_family: rating非対応familyでratingが除外されることを確認する]
    #   処理: [
    #     1: rating対応の無い汎用familyへratingを指定する
    #     2: positiveにratingが含まれず、警告が付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rating_is_ignored_with_warning_for_unsupported_family(self) -> None:
        preset = get_family_preset(FAMILY_GENERIC_NATURAL_LANGUAGE)
        result = build_anime_prompt(preset, PromptIntent(rating="rating:general"))
        self.assertNotIn("rating:general", result.positive)
        self.assertEqual(len(result.warnings), 1)

    # {
    #   責務: [test_negative_merges_family_base_and_extra: family既定のnegativeに利用者のnegativeが合成されることを確認する]
    #   処理: [
    #     1: 利用者の追加negativeを指定してIllustriousのprompt を組み立てる
    #     2: family既定のnegativeの先頭に追加分が並び、重複が無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_negative_merges_family_base_and_extra(self) -> None:
        preset = get_family_preset(FAMILY_ILLUSTRIOUS_XL_2)
        result = build_anime_prompt(
            preset,
            PromptIntent(extra_negative_tags=("Lowres", "sketch")),
        )
        self.assertTrue(result.negative.startswith("lowres, bad anatomy"))
        self.assertTrue(result.negative.endswith("sketch"))
        self.assertEqual(result.negative.count("lowres"), 1)

    # {
    #   責務: [test_conflicting_positive_and_negative_is_warned: positiveとnegativeに同じタグがあれば警告することを確認する]
    #   処理: [
    #     1: positiveに既定negativeと同じタグを指定する
    #     2: 除去せず、競合の警告が付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_conflicting_positive_and_negative_is_warned(self) -> None:
        preset = get_family_preset(FAMILY_ILLUSTRIOUS_XL_2)
        result = build_anime_prompt(preset, PromptIntent(tags=("watermark",)))
        self.assertIn("watermark", result.positive)
        self.assertTrue(any("watermark" in w for w in result.warnings))


# {
#   責務: [LoraRoutingTests: 明示指定と必須LoRAの互換規則により、非互換familyへ切り替えないことを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LoraRoutingTests(unittest.TestCase):
    # {
    #   責務: [test_explicit_incompatible_family_is_not_rerouted: 明示指定が非互換なら別familyへ切り替えないことを確認する]
    #   処理: [
    #     1: Animagine専用のLoRAを必須にし、Illustriousを明示指定する
    #     2: family_idがNoneで、Illustriousが除外一覧に入ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_explicit_incompatible_family_is_not_rerouted(self) -> None:
        lora = LoraRequirement(
            name="anim_only", compatible_family_ids=frozenset({FAMILY_ANIMAGINE_XL_4})
        )
        decision = route_family(
            RoutingRequest(
                explicit_family_id=FAMILY_ILLUSTRIOUS_XL_2,
                required_loras=(lora,),
            )
        )
        self.assertIsNone(decision.family_id)
        self.assertEqual(decision.rejected_family_ids, (FAMILY_ILLUSTRIOUS_XL_2,))

    # {
    #   責務: [test_explicit_compatible_family_is_used: 明示指定が互換ならそのfamilyを使うことを確認する]
    #   処理: [
    #     1: Animagineと互換なLoRAを必須にし、Animagineを明示指定する
    #     2: Animagineが選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_explicit_compatible_family_is_used(self) -> None:
        lora = LoraRequirement(
            name="anim_only", compatible_family_ids=frozenset({FAMILY_ANIMAGINE_XL_4})
        )
        decision = route_family(
            RoutingRequest(
                explicit_family_id=FAMILY_ANIMAGINE_XL_4,
                required_loras=(lora,),
            )
        )
        self.assertEqual(decision.family_id, FAMILY_ANIMAGINE_XL_4)

    # {
    #   責務: [test_required_lora_selects_first_compatible_candidate: 明示指定が無い時、必須LoRAと互換な候補の先頭を選ぶことを確認する]
    #   処理: [
    #     1: NoobAIとIllustriousに対応するLoRAを必須にする
    #     2: 登録順で先に並ぶIllustriousが選ばれ、Animagineは除外されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_required_lora_selects_first_compatible_candidate(self) -> None:
        lora = LoraRequirement(
            name="shared",
            compatible_family_ids=frozenset({FAMILY_NOOBAI_XL, FAMILY_ILLUSTRIOUS_XL_2}),
        )
        decision = route_family(RoutingRequest(required_loras=(lora,)))
        self.assertEqual(decision.family_id, FAMILY_ILLUSTRIOUS_XL_2)
        self.assertIn(FAMILY_ANIMAGINE_XL_4, decision.rejected_family_ids)

    # {
    #   責務: [test_no_compatible_family_returns_none: 互換familyが1つも無ければ選ばないことを確認する]
    #   処理: [
    #     1: どの候補にも対応しないLoRAを必須にする
    #     2: family_idがNoneになり、候補が全て除外されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_compatible_family_returns_none(self) -> None:
        lora = LoraRequirement(name="orphan", compatible_family_ids=frozenset())
        decision = route_family(RoutingRequest(required_loras=(lora,)))
        self.assertIsNone(decision.family_id)
        self.assertEqual(set(decision.rejected_family_ids), set(list_family_ids()))

    # {
    #   責務: [test_unknown_candidate_raises: 未登録の候補IDを失敗させることを確認する]
    #   処理: [
    #     1: 未登録のfamily IDを候補に含めて選択する
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_candidate_raises(self) -> None:
        with self.assertRaises(ValueError):
            route_family(RoutingRequest(candidate_family_ids=("no_such_family",)))


if __name__ == "__main__":
    unittest.main()
