"""Sequence実行の記録と、保存処理の原子的な書込みを確認する単体テスト。"""

import json
import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.applications.sequence.data.processing.sequence_store import (
    SequenceStore,
)
from comfyui_support_tools.applications.sequence.data.processing.tagger_result_writer import (
    TaggerResultWriter,
)
from comfyui_support_tools.applications.sequence.process.processing.sequence_runner import (
    SequenceRunner,
)
from comfyui_support_tools.shared.contracts.sequence_contracts import (
    SequenceDefinition,
    SequenceStep,
)
from comfyui_support_tools.shared.run_recorder import RunRecorder


# {
# 責務: [ fixed_clock: テスト用に時刻を固定する関数を作る ]
# 処理: [ 1: 呼ばれるたびに固定の時刻文字列を返す関数を作る ]
# 引数: []
# 戻り値: [ clock: 時刻文字列を返す関数 ]
# 副作用: [ なし ]
# }
def fixed_clock():
    return lambda: "2026-12-06T00:00:00+00:00"


# {
# 責務: [ make_definition: 2段の系列定義を作る ]
# 処理: [ 1: ステップ1と、ステップ1の出力を使うステップ2を作る ]
# 引数: [ name: 系列名 ]
# 戻り値: [ definition: 系列定義 ]
# 副作用: [ なし ]
# }
def make_definition(name: str) -> SequenceDefinition:
    return SequenceDefinition(
        name=name,
        steps=(
            SequenceStep(id="a", command="ok", inputs={}),
            SequenceStep(id="b", command="boom", inputs={"x": {"$ref": "context.a.value"}}),
            SequenceStep(id="c", command="ok", inputs={}),
        ),
    )


# {
# 責務: [ SpyRecorder: 実行記録への呼び出しを保持し、テストで検査できるようにする ]
# 処理: [ 判断・失敗・終了状態を受け取って保持する ]
# フィールド: [ decisions: 判断の列, errors: 失敗の列, finished_state: 終了時の状態 ]
# 副作用: [ なし ]
# }
class SpyRecorder(RunRecorder):
    # {
    # 責務: [ __init__: 空の記録器を作る ]
    # 処理: [ 親の記録器を作り、判断・失敗・終了状態の入れ物を用意する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ なし ]
    # }
    def __init__(self):
        super().__init__("sequence", "1", clock=fixed_clock(), run_id="spy")
        self.decisions = []
        self.errors = []
        self.finished_state = None

    # {
    # 責務: [ add_decision: 判断を保持する ]
    # 処理: [ 判断の文字列を列に追加する ]
    # 引数: [ message: 判断の文字列 ]
    # 戻り値: []
    # 副作用: [ 判断の列を更新する ]
    # }
    def add_decision(self, message):
        self.decisions.append(message)
        super().add_decision(message)

    # {
    # 責務: [ add_error: 失敗を保持する ]
    # 処理: [ 失敗の文字列を列に追加する ]
    # 引数: [ message: 失敗の文字列 ]
    # 戻り値: []
    # 副作用: [ 失敗の列を更新する ]
    # }
    def add_error(self, message):
        self.errors.append(message)
        super().add_error(message)

    # {
    # 責務: [ finish: 終了状態を保持し、通常の終了処理を行う ]
    # 処理: [ 状態を保持してから親の終了処理を呼ぶ ]
    # 引数: [ status: 終了状態 ]
    # 戻り値: [ manifest: 親が作った実行記録 ]
    # 副作用: [ 終了状態を保持する ]
    # }
    def finish(self, status):
        self.finished_state = status
        return super().finish(status)


# {
# 責務: [ SequenceRecordingTest: 実行記録と保存処理の振る舞いを確認するテストの集まり ]
# 処理: [ 各テストメソッドが個別の確認を行う ]
# フィールド: [ なし ]
# 副作用: [ 一時フォルダにファイルを作る ]
# }
class SequenceRecordingTest(unittest.TestCase):
    # {
    # 責務: [ setUp: 一時フォルダと、成功・失敗するコマンドを用意する ]
    # 処理: [ 1: 一時フォルダを作る, 2: 常に値を返すコマンドと常に失敗するコマンドを登録する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを作る ]
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.runner = SequenceRunner(
            {
                "ok": lambda inputs, context: {"value": "v"},
                "boom": lambda inputs, context: (_ for _ in ()).throw(RuntimeError("bad")),
            }
        )

    # {
    # 責務: [ tearDown: 一時フォルダを消す ]
    # 処理: [ 一時フォルダを削除する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを削除する ]
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    # 責務: [ test_recorder_captures_each_step_error_and_final_state: 実行記録に各ステップの結果・失敗・最終状態が渡ることを確認する ]
    # 処理: [ 1: 呼び出しを記録する記録器を付けて系列を実行する, 2: 判断に done/error/skipped が順に入ることを確認する, 3: 失敗内容が1件入り、runnerは記録を終えないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_recorder_captures_each_step_error_and_final_state(self):
        recorder = SpyRecorder()
        result = self.runner.run(make_definition("demo"), recorder=recorder)
        self.assertEqual(result.state, "error")
        self.assertEqual(
            recorder.decisions,
            ["a:ok:done", "b:boom:error", "c:ok:skipped"],
        )
        self.assertEqual(len(recorder.errors), 1)
        self.assertIn("bad", recorder.errors[0])
        # 終了は呼び出し側の責務なので、runnerは記録を終えない
        self.assertIsNone(recorder.finished_state)

    # {
    # 責務: [ test_run_without_recorder_still_works: 記録器なしでも従来どおり動くことを確認する ]
    # 処理: [ 1: 記録器なしで系列を実行する, 2: 状態が従来どおりerrorになることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_run_without_recorder_still_works(self):
        result = self.runner.run(make_definition("demo"))
        self.assertEqual(result.state, "error")

    # {
    # 責務: [ test_store_save_overwrites_and_round_trips: 系列の保存が上書きでき、読み戻せることを確認する ]
    # 処理: [ 1: 系列を保存する, 2: 同じ名前で内容を変えて保存し直す, 3: 読み戻して後の内容になっていることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_store_save_overwrites_and_round_trips(self):
        store = SequenceStore(self.dir)
        first = SequenceDefinition(name="demo", steps=(SequenceStep("a", "ok", {}),))
        second = SequenceDefinition(name="demo", steps=(SequenceStep("z", "ok", {}),))
        store.save(first)
        path = store.save(second)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["steps"][0]["id"], "z")
        self.assertEqual(store.load("demo").steps[0].id, "z")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["demo.json"])

    # {
    # 責務: [ test_tagger_writer_overwrites_and_leaves_no_temp: Tagger結果の書込みが上書きし、一時ファイルを残さないことを確認する ]
    # 処理: [ 1: テキストを書く, 2: 別の内容で書き直す, 3: 内容が後の値になり一時ファイルが残らないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_tagger_writer_overwrites_and_leaves_no_temp(self):
        writer = TaggerResultWriter()
        target = self.dir / "result.txt"
        writer.write_text(target, "first")
        writer.write_text(target, "second\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "second\n")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["result.txt"])

    # {
    # 責務: [ test_cli_run_writes_manifest_and_never_replaces_it: CLIの--manifestで記録が書かれ、既存は置き換えないことを確認する ]
    # 処理: [ 1: 系列を保存して記録先を指定して実行する, 2: 記録ファイルができ結果に記録先が入ることを確認する, 3: 同じ記録先で再実行すると失敗し、既存の記録が変わらないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_cli_run_writes_manifest_and_never_replaces_it(self):
        import io
        import json as json_module

        from comfyui_support_tools.entrypoints.sequence_cli import main

        SequenceStore(self.dir / "seqs").save(make_definition("demo"))
        manifest_path = self.dir / "run.json"
        out = io.StringIO()
        code = main(
            [
                "--directory",
                str(self.dir / "seqs"),
                "run",
                "demo",
                "--manifest",
                str(manifest_path),
            ],
            stdout=out,
            runner=self.runner,
        )
        self.assertEqual(code, 1)
        self.assertTrue(manifest_path.exists())
        self.assertEqual(json_module.loads(out.getvalue())["manifest_path"], str(manifest_path))
        before = manifest_path.read_bytes()
        err = io.StringIO()
        code_again = main(
            [
                "--directory",
                str(self.dir / "seqs"),
                "run",
                "demo",
                "--manifest",
                str(manifest_path),
            ],
            stdout=io.StringIO(),
            stderr=err,
            runner=self.runner,
        )
        self.assertEqual(code_again, 2)
        self.assertEqual(manifest_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
