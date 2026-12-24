import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.cli_shell.command_registry import (  # noqa: E402
    ArgumentSpec,
    CommandRegistry,
    CommandSpec,
    describe_commands,
    register_all,
    validate_arguments,
)
from comfyui_support_tools.shared.cli_shell.result_envelope import (  # noqa: E402
    ERROR_BACKEND_UNAVAILABLE,
    ERROR_INVALID_ARGUMENT,
    ERROR_UNKNOWN_COMMAND,
    CliError,
    build_failure,
    build_success,
    envelope_from_error,
    exit_code_for,
    to_json_text,
)


# {
# 責務: [ _sample_registry: テスト用に登録済みのコマンド群を作る ]
# 処理: [ 1: コマンド定義を2件作る, 2: registerで登録して返す ]
# 引数: [ なし ]
# 戻り値: [ CommandRegistry ]
# }
def _sample_registry() -> CommandRegistry:
    registry = CommandRegistry()
    register_all(
        registry,
        [
            CommandSpec(name="system.status", summary="状態を表示する"),
            CommandSpec(
                name="workflow.run",
                summary="workflowを実行する",
                mutating=True,
                arguments=(
                    ArgumentSpec(name="preset", required=True, help="preset名"),
                    ArgumentSpec(name="steps", kind="int", default=20),
                    ArgumentSpec(name="detach", kind="bool", default=False),
                    ArgumentSpec(name="sampler", choices=("euler", "dpm")),
                ),
            ),
        ],
    )
    return registry


# {
# 責務: [ CommandRegistryTest: CommandRegistryの登録・取得・定義検証を確認する単体テスト ]
# フィールド: [ なし ]
# 処理: [ unittestがテストメソッドを順に実行する ]
# }
class CommandRegistryTest(unittest.TestCase):
    # {
    # 責務: [ test_names_are_sorted_and_group_is_first_segment: 名前順の一覧と先頭グループ名を確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_names_are_sorted_and_group_is_first_segment(self):
        registry = _sample_registry()
        self.assertEqual(registry.names(), ["system.status", "workflow.run"])
        self.assertEqual(registry.get("workflow.run").group, "workflow")

    # {
    # 責務: [ test_duplicate_registration_is_rejected: 同名コマンドの重複登録が拒否されることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_duplicate_registration_is_rejected(self):
        registry = _sample_registry()
        with self.assertRaises(ValueError):
            registry.register(CommandSpec(name="system.status"))

    # {
    # 責務: [ test_unknown_command_has_unknown_command_code: 未知のコマンドがUNKNOWN_COMMANDになることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_unknown_command_has_unknown_command_code(self):
        with self.assertRaises(CliError) as ctx:
            _sample_registry().get("nope.none")
        self.assertEqual(ctx.exception.code, ERROR_UNKNOWN_COMMAND)

    # {
    # 責務: [ test_invalid_command_definitions_are_rejected: 不正なコマンド名・引数名重複が拒否されることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_invalid_command_definitions_are_rejected(self):
        with self.assertRaises(ValueError):
            CommandSpec(name="")
        with self.assertRaises(ValueError):
            CommandSpec(name="a..b")
        with self.assertRaises(ValueError):
            CommandSpec(name="x.y", arguments=(ArgumentSpec(name="a"), ArgumentSpec(name="a")))

    # {
    # 責務: [ test_invalid_argument_definitions_are_rejected: 不正な引数の型・必須と既定値の組み合わせが拒否されることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_invalid_argument_definitions_are_rejected(self):
        with self.assertRaises(ValueError):
            ArgumentSpec(name="a", kind="float")
        with self.assertRaises(ValueError):
            ArgumentSpec(name="a", required=True, default="x")


# {
# 責務: [ ValidateArgumentsTest: validate_argumentsの引数検証を確認する単体テスト ]
# フィールド: [ なし ]
# 処理: [ unittestがテストメソッドを順に実行する ]
# }
class ValidateArgumentsTest(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストで使う workflow.run の定義を用意する ]
    # 処理: [ 1: 登録済みレジストリからworkflow.runを取り出す ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def setUp(self):
        self.spec = _sample_registry().get("workflow.run")

    # {
    # 責務: [ test_defaults_are_filled_and_types_converted: 既定値の補完と型変換を確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_defaults_are_filled_and_types_converted(self):
        values = validate_arguments(self.spec, {"preset": "basic", "steps": "30"})
        self.assertEqual(
            values,
            {"preset": "basic", "steps": 30, "detach": False, "sampler": None},
        )

    # {
    # 責務: [ test_input_mapping_is_not_mutated: 入力の辞書が変更されないことを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_input_mapping_is_not_mutated(self):
        raw = {"preset": "basic"}
        validate_arguments(self.spec, raw)
        self.assertEqual(raw, {"preset": "basic"})

    # {
    # 責務: [ test_unknown_argument_is_rejected: 定義に無い引数がINVALID_ARGUMENTになることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_unknown_argument_is_rejected(self):
        with self.assertRaises(CliError) as ctx:
            validate_arguments(self.spec, {"preset": "a", "extra": 1})
        self.assertEqual(ctx.exception.code, ERROR_INVALID_ARGUMENT)

    # {
    # 責務: [ test_missing_required_argument_is_rejected: 必須引数の不足がINVALID_ARGUMENTになることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_missing_required_argument_is_rejected(self):
        with self.assertRaises(CliError) as ctx:
            validate_arguments(self.spec, {})
        self.assertEqual(ctx.exception.code, ERROR_INVALID_ARGUMENT)

    # {
    # 責務: [ test_type_mismatch_is_rejected: 型が合わない値が拒否されることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_type_mismatch_is_rejected(self):
        bad_inputs = [
            {"preset": "a", "steps": "x1"},
            {"preset": "a", "steps": True},
            {"preset": "a", "detach": "yes"},
            {"preset": 3},
        ]
        for raw in bad_inputs:
            with self.subTest(raw=raw), self.assertRaises(CliError) as ctx:
                validate_arguments(self.spec, raw)
            self.assertEqual(ctx.exception.code, ERROR_INVALID_ARGUMENT)

    # {
    # 責務: [ test_choice_outside_list_is_rejected: 選択肢外の値が拒否されることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_choice_outside_list_is_rejected(self):
        with self.assertRaises(CliError):
            validate_arguments(self.spec, {"preset": "a", "sampler": "ddim"})
        values = validate_arguments(self.spec, {"preset": "a", "sampler": "dpm"})
        self.assertEqual(values["sampler"], "dpm")


# {
# 責務: [ ResultEnvelopeTest: 結果envelopeとJSON文字列化を確認する単体テスト ]
# フィールド: [ なし ]
# 処理: [ unittestがテストメソッドを順に実行する ]
# }
class ResultEnvelopeTest(unittest.TestCase):
    # {
    # 責務: [ test_success_envelope_has_contract_keys: 成功envelopeの構造と終了コード0を確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_success_envelope_has_contract_keys(self):
        envelope = build_success("system.status", data={"version": "1"})
        self.assertEqual(
            envelope,
            {
                "ok": True,
                "command": "system.status",
                "data": {"version": "1"},
                "warnings": [],
                "artifacts": [],
            },
        )
        self.assertEqual(exit_code_for(envelope), 0)

    # {
    # 責務: [ test_failure_envelope_has_error_code_and_message: 失敗envelopeのerror構造と終了コード1を確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_failure_envelope_has_error_code_and_message(self):
        envelope = build_failure(
            "workflow.run", ERROR_BACKEND_UNAVAILABLE, "ComfyUI is not available"
        )
        self.assertIs(envelope["ok"], False)
        self.assertEqual(
            envelope["error"],
            {"code": ERROR_BACKEND_UNAVAILABLE, "message": "ComfyUI is not available"},
        )
        self.assertNotIn("data", envelope)
        self.assertEqual(exit_code_for(envelope), 1)

    # {
    # 責務: [ test_usage_errors_map_to_exit_code_two: 引数系の失敗が終了コード2になることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_usage_errors_map_to_exit_code_two(self):
        for code in (ERROR_INVALID_ARGUMENT, ERROR_UNKNOWN_COMMAND):
            with self.subTest(code=code):
                envelope = envelope_from_error("x", CliError(code, "m"))
                self.assertEqual(exit_code_for(envelope), 2)

    # {
    # 責務: [ test_json_text_is_single_line_and_keeps_japanese: JSON文字列が1行で日本語を保つことを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_json_text_is_single_line_and_keeps_japanese(self):
        text = to_json_text(build_success("system.status", data={"名前": "カドカ"}))
        self.assertNotIn("\n", text)
        self.assertIn("カドカ", text)
        self.assertEqual(json.loads(text)["data"]["名前"], "カドカ")

    # {
    # 責務: [ test_json_text_is_deterministic: キー順に依らず同じJSON文字列になることを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_json_text_is_deterministic(self):
        envelope = build_success("c", data={"b": 1, "a": 2})
        self.assertEqual(
            to_json_text(envelope), to_json_text(dict(reversed(list(envelope.items()))))
        )


# {
# 責務: [ DescribeCommandsTest: describe_commandsの出力を確認する単体テスト ]
# フィールド: [ なし ]
# 処理: [ unittestがテストメソッドを順に実行する ]
# }
class DescribeCommandsTest(unittest.TestCase):
    # {
    # 責務: [ test_description_is_json_serializable_and_sorted: capabilities用の説明がJSON化可能で名前順なことを確認する ]
    # 処理: [ 1: テスト対象を実行する, 2: 期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_description_is_json_serializable_and_sorted(self):
        described = describe_commands(_sample_registry())
        self.assertEqual([item["name"] for item in described], ["system.status", "workflow.run"])
        self.assertTrue(described[1]["mutating"])
        self.assertEqual(described[1]["arguments"][0]["name"], "preset")
        json.dumps(described)


if __name__ == "__main__":
    unittest.main()
