from __future__ import annotations

import unittest

from comfyui_support_tools.shared.llm_profile.model_profile import LlmModelProfile
from comfyui_support_tools.shared.llm_profile.use_case_policy import (
    STATUS_DISABLED,
    STATUS_MODEL_MISSING,
    STATUS_READY,
    STATUS_UNASSIGNED,
    USE_CASE_CHAT,
    USE_CASE_LORA_CAPTION,
    USE_CASE_PROMPT_CORRECTION,
    USE_CASE_PROMPT_GENERATION,
    LlmUsageSettings,
    UseCaseAssignment,
    resolve_all_use_cases,
    resolve_use_case,
)


# {
#   責務: [_qwen_profile: テスト用の有効なモデルプロファイルを作る]
#   処理: [
#     1: 固定の識別子と値で LlmModelProfile を作る
#   ]
#   引数: []
#   戻り値: [
#     profile: qwen-7b 相当の LlmModelProfile
#   ]
#   エラー: []
# }
def _qwen_profile() -> LlmModelProfile:
    return LlmModelProfile(
        profile_id="qwen-7b",
        display_name="Qwen 7B",
        backend="llama_cpp",
        model_path="models/qwen-7b.gguf",
        default_parameters={"temperature": 0.7, "max_tokens": 512},
    )


# {
#   責務: [_llama_profile: テスト用の2つ目のモデルプロファイルを作る]
#   処理: [
#     1: 別の識別子と backend を持つ LlmModelProfile を作る
#   ]
#   引数: []
#   戻り値: [
#     profile: llama-8b 相当の LlmModelProfile
#   ]
#   エラー: []
# }
def _llama_profile() -> LlmModelProfile:
    return LlmModelProfile(
        profile_id="llama-8b",
        display_name="Llama 8B",
        backend="ollama",
        model_path="llama3:8b",
    )


# {
#   責務: [LlmModelProfileTests: モデルプロファイルの値の検証と正規化を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LlmModelProfileTests(unittest.TestCase):
    # {
    #   責務: [test_profile_keeps_metadata_and_sorts_default_parameters: 表示名・backend・既定パラメータを保持し、名前順に正規化されることを確認する]
    #   処理: [
    #     1: 既定パラメータを dict で渡してプロファイルを作る
    #     2: backend と model_path が保持されることを確認する
    #     3: 既定パラメータが名前順の組になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_profile_keeps_metadata_and_sorts_default_parameters(self) -> None:
        profile = _qwen_profile()
        self.assertEqual(profile.backend, "llama_cpp")
        self.assertEqual(profile.model_path, "models/qwen-7b.gguf")
        self.assertTrue(profile.enabled)
        self.assertEqual(
            profile.default_parameters,
            (("max_tokens", 512), ("temperature", 0.7)),
        )

    # {
    #   責務: [test_same_content_yields_equal_profiles: 同じ内容なら dict と組の列のどちらで渡しても等しくなることを確認する]
    #   処理: [
    #     1: dict で渡したプロファイルと、組の列で渡したプロファイルを作る
    #     2: 両者が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_content_yields_equal_profiles(self) -> None:
        from_dict = _qwen_profile()
        from_pairs = LlmModelProfile(
            profile_id="qwen-7b",
            display_name="Qwen 7B",
            backend="llama_cpp",
            model_path="models/qwen-7b.gguf",
            default_parameters=(("max_tokens", 512), ("temperature", 0.7)),
        )
        self.assertEqual(from_dict, from_pairs)

    # {
    #   責務: [test_invalid_text_fields_are_rejected: 空や空白だけの識別子・表示名・backend・パスを拒否することを確認する]
    #   処理: [
    #     1: 各文字列フィールドを空と空白のみにして生成を試みる
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_text_fields_are_rejected(self) -> None:
        for field_name in ("profile_id", "display_name", "backend", "model_path"):
            for bad_value in ("", "   "):
                kwargs = {
                    "profile_id": "p",
                    "display_name": "P",
                    "backend": "b",
                    "model_path": "m",
                }
                kwargs[field_name] = bad_value
                with self.subTest(field=field_name, value=bad_value):
                    with self.assertRaises(ValueError):
                        LlmModelProfile(**kwargs)

    # {
    #   責務: [test_invalid_default_parameters_are_rejected: 重複名・非有限の数値・未対応の型を拒否することを確認する]
    #   処理: [
    #     1: 重複した名前の組を渡して拒否されることを確認する
    #     2: NaN を渡して拒否されることを確認する
    #     3: list の値を渡して拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_default_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LlmModelProfile(
                profile_id="p",
                display_name="P",
                backend="b",
                model_path="m",
                default_parameters=(("temperature", 0.7), ("temperature", 0.9)),
            )
        with self.assertRaises(ValueError):
            LlmModelProfile(
                profile_id="p",
                display_name="P",
                backend="b",
                model_path="m",
                default_parameters={"temperature": float("nan")},
            )
        with self.assertRaises(ValueError):
            LlmModelProfile(
                profile_id="p",
                display_name="P",
                backend="b",
                model_path="m",
                default_parameters={"stop": ["</s>"]},
            )

    # {
    #   責務: [test_enabled_must_be_bool: enabled に bool 以外を渡すと拒否されることを確認する]
    #   処理: [
    #     1: enabled に文字列を渡して生成を試みる
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_enabled_must_be_bool(self) -> None:
        with self.assertRaises(ValueError):
            LlmModelProfile(
                profile_id="p",
                display_name="P",
                backend="b",
                model_path="m",
                enabled="yes",  # type: ignore[arg-type]
            )


# {
#   責務: [LlmUsageResolutionTests: 用途別の有効/無効・モデル割当・欠落の判定を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LlmUsageResolutionTests(unittest.TestCase):
    # {
    #   責務: [test_chat_only_enabled_and_prompt_generation_disabled: Chatだけ有効、Prompt生成は無効にできることを確認する]
    #   処理: [
    #     1: Chat に有効な割当、Prompt生成に無効な割当を持つ設定を作る
    #     2: Chat が ready で qwen-7b を返すことを確認する
    #     3: Prompt生成が disabled になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_chat_only_enabled_and_prompt_generation_disabled(self) -> None:
        settings = LlmUsageSettings(
            profiles=(_qwen_profile(),),
            assignments=(
                UseCaseAssignment(USE_CASE_CHAT, enabled=True, profile_id="qwen-7b"),
                UseCaseAssignment(USE_CASE_PROMPT_GENERATION, enabled=False, profile_id="qwen-7b"),
            ),
        )
        chat = resolve_use_case(settings, USE_CASE_CHAT)
        self.assertEqual(chat.status, STATUS_READY)
        self.assertEqual(chat.profile, _qwen_profile())
        prompt = resolve_use_case(settings, USE_CASE_PROMPT_GENERATION)
        self.assertEqual(prompt.status, STATUS_DISABLED)
        self.assertIsNone(prompt.profile)

    # {
    #   責務: [test_each_use_case_can_use_a_different_model: 用途ごとに別モデルを割り当てられることを確認する]
    #   処理: [
    #     1: Chat に qwen-7b、Prompt生成に llama-8b を割り当てる
    #     2: 各用途が割り当てたモデルを返すことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_each_use_case_can_use_a_different_model(self) -> None:
        settings = LlmUsageSettings(
            profiles=(_qwen_profile(), _llama_profile()),
            assignments=(
                UseCaseAssignment(USE_CASE_CHAT, enabled=True, profile_id="qwen-7b"),
                UseCaseAssignment(USE_CASE_PROMPT_GENERATION, enabled=True, profile_id="llama-8b"),
            ),
        )
        self.assertEqual(resolve_use_case(settings, USE_CASE_CHAT).profile.profile_id, "qwen-7b")
        self.assertEqual(
            resolve_use_case(settings, USE_CASE_PROMPT_GENERATION).profile.profile_id,
            "llama-8b",
        )

    # {
    #   責務: [test_missing_usage_is_disabled_by_default: 割当が無い用途は安全側に倒して無効になることを確認する]
    #   処理: [
    #     1: 割当を1つも持たない設定を作る
    #     2: 既知の全用途が disabled になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_usage_is_disabled_by_default(self) -> None:
        settings = LlmUsageSettings(profiles=(_qwen_profile(),))
        for resolution in resolve_all_use_cases(settings):
            with self.subTest(use_case=resolution.use_case):
                self.assertEqual(resolution.status, STATUS_DISABLED)
                self.assertIsNone(resolution.profile)

    # {
    #   責務: [test_enabled_usage_without_profile_is_unassigned: 有効でもプロファイルが無い用途は未割当になることを確認する]
    #   処理: [
    #     1: LoRA Caption を有効、プロファイル未設定で割り当てる
    #     2: unassigned になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_enabled_usage_without_profile_is_unassigned(self) -> None:
        settings = LlmUsageSettings(
            profiles=(_qwen_profile(),),
            assignments=(UseCaseAssignment(USE_CASE_LORA_CAPTION, enabled=True),),
        )
        self.assertEqual(
            resolve_use_case(settings, USE_CASE_LORA_CAPTION).status,
            STATUS_UNASSIGNED,
        )

    # {
    #   責務: [test_unregistered_profile_reports_model_missing: 登録されていないプロファイルを指す割当は model_missing になることを確認する]
    #   処理: [
    #     1: 登録が無い識別子を割り当てる
    #     2: model_missing になり、profile が None であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unregistered_profile_reports_model_missing(self) -> None:
        settings = LlmUsageSettings(
            profiles=(_qwen_profile(),),
            assignments=(
                UseCaseAssignment(USE_CASE_PROMPT_CORRECTION, enabled=True, profile_id="gone"),
            ),
        )
        resolution = resolve_use_case(settings, USE_CASE_PROMPT_CORRECTION)
        self.assertEqual(resolution.status, STATUS_MODEL_MISSING)
        self.assertIsNone(resolution.profile)

    # {
    #   責務: [test_disabled_profile_disables_its_usage: モデル自体が無効なら、割り当てた用途も無効になることを確認する]
    #   処理: [
    #     1: 無効化した qwen-7b を Chat に割り当てる
    #     2: Chat が disabled になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_disabled_profile_disables_its_usage(self) -> None:
        disabled = LlmModelProfile(
            profile_id="qwen-7b",
            display_name="Qwen 7B",
            backend="llama_cpp",
            model_path="models/qwen-7b.gguf",
            enabled=False,
        )
        settings = LlmUsageSettings(
            profiles=(disabled,),
            assignments=(UseCaseAssignment(USE_CASE_CHAT, enabled=True, profile_id="qwen-7b"),),
        )
        self.assertEqual(resolve_use_case(settings, USE_CASE_CHAT).status, STATUS_DISABLED)

    # {
    #   責務: [test_no_llm_settings_do_not_raise: LLM の設定が空でも判定が例外を出さず、全用途が無効になることを確認する]
    #   処理: [
    #     1: プロファイルも割当も無い空の設定を作る
    #     2: 全用途の判定が例外なく完了し、すべて disabled になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_llm_settings_do_not_raise(self) -> None:
        settings = LlmUsageSettings()
        statuses = {item.status for item in resolve_all_use_cases(settings)}
        self.assertEqual(statuses, {STATUS_DISABLED})

    # {
    #   責務: [test_resolution_order_is_stable: 全用途の判定結果が名前順で、同じ設定から同じ結果になることを確認する]
    #   処理: [
    #     1: 同じ設定で全用途の判定を2回行う
    #     2: 結果が一致し、用途名の順が名前順であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolution_order_is_stable(self) -> None:
        settings = LlmUsageSettings(
            profiles=(_qwen_profile(),),
            assignments=(UseCaseAssignment(USE_CASE_CHAT, enabled=True, profile_id="qwen-7b"),),
        )
        first = resolve_all_use_cases(settings)
        self.assertEqual(first, resolve_all_use_cases(settings))
        names = [item.use_case for item in first]
        self.assertEqual(names, sorted(names))


# {
#   責務: [LlmUsageValidationTests: 設定と割当の不正な組み合わせが拒否されることを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LlmUsageValidationTests(unittest.TestCase):
    # {
    #   責務: [test_unknown_use_case_is_rejected: 未知の用途の割当と判定を拒否することを確認する]
    #   処理: [
    #     1: 未知の用途で割当を作ると ValueError になることを確認する
    #     2: 未知の用途で判定すると ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_use_case_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            UseCaseAssignment("unknown_usage", enabled=True)
        with self.assertRaises(ValueError):
            resolve_use_case(LlmUsageSettings(), "unknown_usage")

    # {
    #   責務: [test_duplicate_profile_ids_are_rejected: 同じ識別子のプロファイルが2つあると拒否することを確認する]
    #   処理: [
    #     1: 同じ profile_id の2プロファイルで設定を作る
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_profile_ids_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LlmUsageSettings(profiles=(_qwen_profile(), _qwen_profile()))

    # {
    #   責務: [test_duplicate_usage_assignments_are_rejected: 同じ用途に割当が2つあると拒否することを確認する]
    #   処理: [
    #     1: 同じ用途の割当を2つ持つ設定を作る
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_usage_assignments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LlmUsageSettings(
                profiles=(_qwen_profile(),),
                assignments=(
                    UseCaseAssignment(USE_CASE_CHAT, enabled=True, profile_id="qwen-7b"),
                    UseCaseAssignment(USE_CASE_CHAT, enabled=False),
                ),
            )


if __name__ == "__main__":
    unittest.main()
