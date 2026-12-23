from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.applications.sequence.data.processing.sequence_store import (
    SequenceStore,
)
from comfyui_support_tools.applications.sequence.process.processing.sequence_runner import (
    SequenceRunner,
)
from comfyui_support_tools.shared.contracts.sequence_contracts import (
    FailurePolicy,
    SequenceDefinition,
    SequenceStep,
)


# {
# 責務: [ SequenceRunnerTests: シーケンス実行器の順序、共有出力、失敗時の方針、定義検証を検証する ]
# フィールド: [ ]
# }
class SequenceRunnerTests(unittest.TestCase):
    # {
    # 責務: [ test_commands_run_in_order_and_share_explicit_outputs: シーケンスの各コマンドが定義順に実行され、明示された出力が後続ステップへ渡ることを確認する ]
    # 処理: [ 1: 生成・タグ付け・キャプションの各模擬コマンドを登録する, 2: シーケンスを実行する, 3: 後続ステップが前段の出力を受け取ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_commands_run_in_order_and_share_explicit_outputs(self) -> None:
        observed: list[str] = []

        # {
        # 責務: [ generate: シーケンス検証用に生成ステップの模擬出力を返す ]
        # 処理: [ 1: 模擬の生成結果を返す ]
        # 引数: [ inputs: 入力値, _context: 実行文脈（未使用） ]
        # 戻り値: [ result: 模擬の生成結果 ]
        # }
        def generate(inputs, _context):
            observed.append("generate")
            return {"image": f"{inputs['prompt']}.png"}

        # {
        # 責務: [ tag: シーケンス検証用にタグ付けステップの模擬出力を返す ]
        # 処理: [ 1: 模擬のタグ結果を返す ]
        # 引数: [ inputs: 入力値, _context: 実行文脈（未使用） ]
        # 戻り値: [ result: 模擬のタグ結果 ]
        # }
        def tag(inputs, _context):
            observed.append("tag")
            return {"tags": f"tags for {inputs['image']}"}

        # {
        # 責務: [ caption: シーケンス検証用にキャプションステップの模擬出力を返す ]
        # 処理: [ 1: 模擬のキャプション結果を返す ]
        # 引数: [ inputs: 入力値, _context: 実行文脈（未使用） ]
        # 戻り値: [ result: 模擬のキャプション結果 ]
        # }
        def caption(inputs, _context):
            observed.append("caption")
            return {"caption": f"caption for {inputs['tags']}"}

        definition = SequenceDefinition(
            "three-commands",
            (
                SequenceStep("generate", "generate", {"prompt": "portrait"}),
                SequenceStep("tag", "tag", {"image": {"$ref": "context.generate.image"}}),
                SequenceStep("caption", "caption", {"tags": {"$ref": "context.tag.tags"}}),
            ),
        )

        result = SequenceRunner(
            {"generate": generate, "tag": tag, "caption": caption}
        ).run(definition)

        self.assertEqual(observed, ["generate", "tag", "caption"])
        self.assertEqual(result.state, "done")
        self.assertEqual([step.state for step in result.steps], ["done"] * 3)
        self.assertEqual(result.context["caption"]["caption"], "caption for tags for portrait.png")

    # {
    # 責務: [ test_stop_policy_records_failed_and_skipped_steps: 停止方針のとき、失敗したステップ以降が省略として記録されることを確認する ]
    # 処理: [ 1: 失敗するステップを含む定義を実行する, 2: 後続ステップが省略されることを確認する, 3: 失敗と省略の記録を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_stop_policy_records_failed_and_skipped_steps(self) -> None:
        definition = SequenceDefinition(
            "stop-on-error",
            (
                SequenceStep("bad", "bad"),
                SequenceStep("later", "ok"),
            ),
        )
        result = SequenceRunner({"bad": lambda _i, _c: (_ for _ in ()).throw(RuntimeError("boom")),
                                 "ok": lambda _i, _c: {}}).run(definition)

        self.assertEqual(result.state, "error")
        self.assertEqual([step.state for step in result.steps], ["error", "skipped"])
        self.assertEqual(result.steps[0].error, "RuntimeError: boom")

    # {
    # 責務: [ test_continue_policy_runs_later_steps_after_failure: 継続方針のとき、失敗後も後続ステップが実行されることを確認する ]
    # 処理: [ 1: 失敗するステップを含む定義を継続方針で実行する, 2: 後続ステップの実行結果を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_continue_policy_runs_later_steps_after_failure(self) -> None:
        definition = SequenceDefinition(
            "continue-on-error",
            (SequenceStep("bad", "bad"), SequenceStep("later", "ok")),
            FailurePolicy.CONTINUE,
        )
        result = SequenceRunner(
            {"bad": lambda _i, _c: 1, "ok": lambda _i, _c: {"done": True}}
        ).run(definition)

        self.assertEqual([step.state for step in result.steps], ["error", "done"])
        self.assertEqual(result.state, "error")

    # {
    # 責務: [ test_missing_context_reference_is_a_step_error: 存在しない文脈参照がステップのエラーとして報告されることを確認する ]
    # 処理: [ 1: 存在しない参照を持つ定義を用意する, 2: 実行結果のエラー内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_missing_context_reference_is_a_step_error(self) -> None:
        definition = SequenceDefinition(
            "missing-reference",
            (SequenceStep("use", "echo", {"value": {"$ref": "context.absent.value"}}),),
        )
        result = SequenceRunner({"echo": lambda inputs, _context: inputs}).run(definition)
        self.assertEqual(result.steps[0].state, "error")
        self.assertIn("context reference not found", result.steps[0].error)

    # {
    # 責務: [ test_definitions_require_unique_step_ids: シーケンス定義内のステップ ID が一意でなければ拒否されることを確認する ]
    # 処理: [ 1: 重複 ID を含む定義を作成する, 2: 不正な定義として例外になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_definitions_require_unique_step_ids(self) -> None:
        with self.assertRaisesRegex(ValueError, "unique"):
            SequenceDefinition(
                "duplicate",
                (SequenceStep("same", "noop"), SequenceStep("same", "noop")),
            )


# {
# 責務: [ SequenceStoreTests: シーケンス定義の保存と読込、および不正な JSON の拒否を検証する ]
# フィールド: [ ]
# }
class SequenceStoreTests(unittest.TestCase):
    # {
    # 責務: [ test_round_trips_versioned_json_sequence: バージョン付き JSON のシーケンス定義が保存後に同じ内容で読み戻せることを確認する ]
    # 処理: [ 1: 定義を保存する, 2: 保存した定義を読み込む, 3: 内容が一致することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_round_trips_versioned_json_sequence(self) -> None:
        definition = SequenceDefinition(
            "日本語 sequence",
            (SequenceStep("step-1", "echo", {"text": "hello"}),),
            FailurePolicy.CONTINUE,
        )
        with tempfile.TemporaryDirectory() as directory:
            store = SequenceStore(Path(directory))
            saved = store.save(definition)
            loaded = store.load(definition.name)

        self.assertEqual(saved.suffix, ".json")
        self.assertEqual(loaded, definition)

    # {
    # 責務: [ test_rejects_invalid_sequence_json: 不正な JSON のシーケンス定義が読み込み時に拒否されることを確認する ]
    # 処理: [ 1: 不正な内容のファイルを書き出す, 2: 読み込みで例外になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_invalid_sequence_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SequenceStore(directory)
            (store._directory / "broken.json").write_text('{"steps":{}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "array"):
                store.load("broken")


if __name__ == "__main__":
    unittest.main()
