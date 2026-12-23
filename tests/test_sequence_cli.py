from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest

from comfyui_support_tools.applications.sequence.data.processing.sequence_store import SequenceStore
from comfyui_support_tools.applications.sequence.process.processing.sequence_runner import SequenceRunner
from comfyui_support_tools.entrypoints.sequence_cli import main
from comfyui_support_tools.shared.contracts.sequence_contracts import SequenceDefinition, SequenceStep


# {
# 責務: [ SequenceCliTests: シーケンス CLI の一覧、実行、保存、上書き防止の振る舞いを検証する ]
# フィールド: [ directory: 定義を保存する一時ディレクトリ, store: 定義ストア ]
# }
class SequenceCliTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に一時ディレクトリと定義ストアを用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.store = SequenceStore(self.directory)

    # {
    # 責務: [ test_list_returns_saved_definition_names_as_json: 保存済みのシーケンス名が JSON で一覧されることを確認する ]
    # 処理: [ 1: 定義を保存する, 2: list コマンドを実行する, 3: JSON の一覧内容と終了コードを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_list_returns_saved_definition_names_as_json(self) -> None:
        self.store.save(SequenceDefinition("sample-sequence", (SequenceStep("one", "echo"),)))
        output = io.StringIO()

        status = main(["--directory", str(self.directory), "list"], stdout=output)

        self.assertEqual(status, 0)
        self.assertEqual(json.loads(output.getvalue()), {"sequences": ["sample-sequence"]})

    # {
    # 責務: [ test_run_executes_saved_definition_and_reports_step_data: 保存済みの定義を run で実行し、ステップのデータが報告されることを確認する ]
    # 処理: [ 1: 定義を保存する, 2: run コマンドを実行する, 3: ステップのデータを含む出力を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_run_executes_saved_definition_and_reports_step_data(self) -> None:
        definition = SequenceDefinition(
            "saved-sequence",
            (SequenceStep("one", "echo", {"message": "hello"}),),
        )
        self.store.save(definition)
        output = io.StringIO()
        runner = SequenceRunner({"echo": lambda inputs, _context: {"answer": inputs["message"]}})

        status = main(
            ["--directory", str(self.directory), "run", "saved-sequence"],
            stdout=output,
            runner=runner,
        )

        self.assertEqual(status, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["state"], "done")
        self.assertEqual(result["steps"][0]["inputs"], {"message": "hello"})
        self.assertEqual(result["steps"][0]["outputs"], {"answer": "hello"})

    # {
    # 責務: [ test_failed_step_returns_nonzero_and_error_details: 失敗したステップがあると終了コードが非ゼロになり、エラー詳細が出力されることを確認する ]
    # 処理: [ 1: 失敗するステップを含む定義を保存する, 2: run コマンドを実行する, 3: 非ゼロの終了コードとエラー詳細を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_failed_step_returns_nonzero_and_error_details(self) -> None:
        self.store.save(SequenceDefinition("broken", (SequenceStep("one", "broken"),)))
        output = io.StringIO()
        runner = SequenceRunner({
            "broken": lambda _inputs, _context: (_ for _ in ()).throw(RuntimeError("failed")),
        })

        status = main(
            ["--directory", str(self.directory), "run", "broken"],
            stdout=output,
            runner=runner,
        )

        self.assertEqual(status, 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["steps"][0]["state"], "error")
        self.assertEqual(result["steps"][0]["error"], "RuntimeError: failed")

    # {
    # 責務: [ test_missing_definition_is_reported_as_cli_error: 存在しない定義名を指定すると CLI エラーとして報告されることを確認する ]
    # 処理: [ 1: 存在しない名前で run を実行する, 2: エラーの終了コードと報告内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_missing_definition_is_reported_as_cli_error(self) -> None:
        output = io.StringIO()
        errors = io.StringIO()

        status = main(
            ["--directory", str(self.directory), "run", "missing"],
            stdout=output,
            stderr=errors,
            runner=SequenceRunner({}),
        )

        self.assertEqual(status, 2)
        self.assertEqual(json.loads(errors.getvalue())["state"], "error")


    # {
    # 責務: [ test_save_imports_definition_file_into_configured_directory: 定義ファイルを save で取り込むと設定されたディレクトリへ保存されることを確認する ]
    # 処理: [ 1: 外部の定義ファイルを用意する, 2: save コマンドを実行する, 3: 設定ディレクトリに保存されたことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_save_imports_definition_file_into_configured_directory(self) -> None:
        source_directory = self.directory / "imported"
        definition = SequenceDefinition(
            "portable-sequence",
            (SequenceStep("one", "echo", {"value": "saved"}),),
        )
        source_path = SequenceStore(source_directory).save(definition)
        output = io.StringIO()

        status = main(
            ["--directory", str(self.directory), "save", str(source_path)],
            stdout=output,
        )

        self.assertEqual(status, 0)
        self.assertEqual(SequenceStore(self.directory).load(definition.name), definition)
        self.assertEqual(json.loads(output.getvalue())["state"], "saved")

    # {
    # 責務: [ test_save_does_not_replace_existing_definition_without_overwrite_flag: 上書きの指定がなければ既存の定義が save で置き換えられないことを確認する ]
    # 処理: [ 1: 既存の定義を保存する, 2: 同名の別定義を save する, 3: 既存の内容が残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_save_does_not_replace_existing_definition_without_overwrite_flag(self) -> None:
        existing = SequenceDefinition(
            "same-name",
            (SequenceStep("one", "echo", {"value": "keep"}),),
        )
        replacement = SequenceDefinition(
            "same-name",
            (SequenceStep("one", "echo", {"value": "replace"}),),
        )
        self.store.save(existing)
        source_path = SequenceStore(self.directory / "imported").save(replacement)
        errors = io.StringIO()

        status = main(
            ["--directory", str(self.directory), "save", str(source_path)],
            stderr=errors,
        )

        self.assertEqual(status, 2)
        self.assertEqual(SequenceStore(self.directory).load("same-name"), existing)
        self.assertIn("--overwrite", errors.getvalue())
if __name__ == "__main__":
    unittest.main()
