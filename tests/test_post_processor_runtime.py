"""Post Processor の共通契約・外部exe/HTTP Processor・混在パイプラインのテスト。"""

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from comfyui_support_tools.shared.post_processor_adapter_contract import AdapterContractError
from comfyui_support_tools.shared.post_processor_exe import ExecutableProcessor
from comfyui_support_tools.shared.post_processor_http import HttpProcessor
from comfyui_support_tools.shared.post_processor_manifest import manifest_from_mapping
from comfyui_support_tools.shared.post_processor_runtime import (
    CallablePostProcessor,
    PipelineStep,
    PostProcessor,
    PostProcessorRuntimeError,
    ProcessorRegistry,
    ProcessRequest,
    run_pipeline,
    run_safely,
)
from tests.fixtures.post_processor.copy_http_server import make_server

# 代表 exe Processor のフィクスチャのパス
EXE_FIXTURE = str(Path(__file__).parent / "fixtures" / "post_processor" / "copy_exe_processor.py")
# 外部処理の共通設定項目（失敗させる真偽値と遅延秒）
_COMMON_SETTINGS = [
    {"name": "fail", "type": "bool", "default": False},
    {"name": "sleep_seconds", "type": "float", "default": 0.0},
]


# {
#   責務: [_manifest: テスト用の処理器宣言を作る]
#   処理: [1: 共通のメタデータを補う, 2: manifest_from_mapping で検証済みの宣言にする]
#   引数: [name: 処理器名, kind: 種別, timeout: タイムアウト秒, settings: 設定項目の列]
#   戻り値: [manifest: 検証済みの宣言]
# }
def _manifest(name, kind="plugin", timeout=10, settings=()):
    return manifest_from_mapping(
        {
            "name": name,
            "version": "1.0.0",
            "source": "test-suite",
            "license": "MIT",
            "kind": kind,
            "input_type": "blob",
            "output_type": "blob",
            "timeout_seconds": timeout,
            "settings": list(settings),
        }
    )


# {
#   責務: [_std_func: 標準Processorの処理関数（入力を写して「|std」を追記する）]
#   処理: [入力を出力へ写し、末尾へマーカーを追記する]
#   引数: [input_path: 入力パス, output_path: 出力パス, settings: 設定]
#   戻り値: []
# }
def _std_func(input_path, output_path, settings):
    with open(input_path, "rb") as src, open(output_path, "wb") as dst:
        dst.write(src.read() + b"|std")


# {
#   責務: [PostProcessorContractTests: 共通契約・登録・manifest・パイプラインを検証する]
#   フィールド: []
#   処理: [各観点を個別のテストメソッドで確認する]
# }
class PostProcessorContractTests(unittest.TestCase):
    # {
    #   責務: [setUp: テスト用の一時ディレクトリと入力ファイルを用意する]
    #   処理: [1: 一時ディレクトリを作る, 2: 入力ファイルを書く]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.work_dir = self._tmp.name
        self.input_path = os.path.join(self.work_dir, "in.bin")
        with open(self.input_path, "wb") as handle:
            handle.write(b"base")

    # {
    #   責務: [tearDown: 一時ディレクトリを片付ける]
    #   処理: [一時ディレクトリを削除する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    #   責務: [test_manifest_requires_metadata: 版・出所・ライセンスの欠落と空が拒否されることを検証する]
    #   処理: [1: ライセンスを欠落させる, 2: 版を空にする, 3: AdapterContractError になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_manifest_requires_metadata(self):
        base = {
            "name": "p",
            "version": "1",
            "source": "s",
            "license": "MIT",
            "kind": "exe",
            "input_type": "blob",
            "output_type": "blob",
            "timeout_seconds": 5,
        }
        without_license = dict(base)
        del without_license["license"]
        with self.assertRaises(AdapterContractError):
            manifest_from_mapping(without_license)
        with self.assertRaises(AdapterContractError):
            manifest_from_mapping({**base, "version": "  "})

    # {
    #   責務: [test_resolve_settings_fills_defaults_and_rejects_bad_values: 設定の既定値補完と拒否を検証する]
    #   処理: [1: 未指定で既定値が入ること、2: 未知名・型違い・必須欠落が拒否されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_resolve_settings_fills_defaults_and_rejects_bad_values(self):
        manifest = _manifest(
            "p",
            settings=[
                {"name": "fail", "type": "bool", "default": False},
                {"name": "strength", "type": "int"},
            ],
        )
        resolved = manifest.resolve_settings({"strength": 3})
        self.assertEqual(resolved, {"fail": False, "strength": 3})
        with self.assertRaises(AdapterContractError):
            manifest.resolve_settings({"strength": 3, "unknown": 1})
        with self.assertRaises(AdapterContractError):
            manifest.resolve_settings({"strength": True})
        with self.assertRaises(AdapterContractError):
            manifest.resolve_settings({"fail": False})

    # {
    #   責務: [test_description_exposes_capabilities: 能力発見用の宣言に契約と設定が含まれることを検証する]
    #   処理: [1: 登録簿の describe を呼ぶ, 2: 名前・種別・設定項目が含まれることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_description_exposes_capabilities(self):
        registry = ProcessorRegistry()
        registry.register(
            CallablePostProcessor(_manifest("std", settings=_COMMON_SETTINGS), _std_func)
        )
        description = registry.describe()[0]
        self.assertEqual(description["name"], "std")
        self.assertEqual(description["kind"], "plugin")
        self.assertEqual(
            [item["name"] for item in description["settings"]], ["fail", "sleep_seconds"]
        )

    # {
    #   責務: [test_registry_register_and_unregister_without_core_change: 外部の処理器を登録・解除できることを検証する]
    #   処理: [1: 登録と重複拒否を確認する, 2: 解除後は未登録になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_registry_register_and_unregister_without_core_change(self):
        registry = ProcessorRegistry()
        external = ExecutableProcessor(
            _manifest("ext", kind="exe"), [sys.executable, "-I", EXE_FIXTURE]
        )
        registry.register(external)
        with self.assertRaises(PostProcessorRuntimeError):
            registry.register(external)
        self.assertIs(registry.get("ext"), external)
        registry.unregister("ext")
        with self.assertRaises(PostProcessorRuntimeError):
            registry.get("ext")
        with self.assertRaises(PostProcessorRuntimeError):
            registry.register("not a processor")  # type: ignore[arg-type]

    # {
    #   責務: [test_run_safely_turns_exceptions_into_failure: 処理器の例外がCoreへ伝播せず失敗結果になることを検証する]
    #   処理: [1: 例外を送出する処理器を作る, 2: run_safely が失敗結果を返すことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_run_safely_turns_exceptions_into_failure(self):
        # {
        #   責務: [Broken: 常に例外を送出する処理器（失敗時の隔離を確かめるためのテスト用）]
        #   フィールド: []
        #   処理: [_execute で RuntimeError を送出する]
        # }
        class Broken(PostProcessor):
            # {
            #   責務: [_execute: 常に例外を送出する（失敗時の隔離を確かめるため）]
            #   処理: [RuntimeError を送出する]
            #   引数: [request: 入出力, settings: 設定]
            #   戻り値: []
            # }
            def _execute(self, request, settings):
                raise RuntimeError("boom")

        processor = Broken(_manifest("broken"))
        request = ProcessRequest(self.input_path, os.path.join(self.work_dir, "out.bin"))
        result = run_safely(processor, request)
        self.assertFalse(result.ok)
        self.assertEqual(result.processor, "broken")

    # {
    #   責務: [test_process_request_rejects_empty_paths: 空の入出力パスが拒否されることを検証する]
    #   処理: [1: 空の入力パスと空の出力パスを渡す, 2: 例外になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_process_request_rejects_empty_paths(self):
        with self.assertRaises(PostProcessorRuntimeError):
            ProcessRequest("", "out")
        with self.assertRaises(PostProcessorRuntimeError):
            ProcessRequest("in", "")

    # {
    #   責務: [test_pipeline_mixes_standard_exe_and_http: 標準・exe・HTTPの処理器が同じ段階列に混在できることを検証する]
    #   処理: [
    #     1: 標準・exe・HTTPの各処理器を登録する,
    #     2: 3段の段階列を実行する,
    #     3: 最終出力に各段のマーカーが順に入ることを確認する
    #   ]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_pipeline_mixes_standard_exe_and_http(self):
        server = make_server()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            registry = ProcessorRegistry()
            registry.register(CallablePostProcessor(_manifest("std"), _std_func))
            registry.register(
                ExecutableProcessor(
                    _manifest("exe", kind="exe", settings=_COMMON_SETTINGS),
                    [sys.executable, "-I", EXE_FIXTURE],
                )
            )
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            registry.register(HttpProcessor(_manifest("http", kind="http"), base_url))
            steps = [PipelineStep("std"), PipelineStep("exe"), PipelineStep("http")]
            run = run_pipeline(registry, steps, self.input_path, self.work_dir)
            self.assertTrue(run.ok, [step.error for step in run.steps])
            self.assertEqual(len(run.steps), 3)
            with open(run.final_output_path, "rb") as handle:
                self.assertEqual(handle.read(), b"base|std|exe|http")
            self.assertEqual(run.steps[2].warnings, ("http sample warning",))
        finally:
            server.shutdown()
            server.server_close()

    # {
    #   責務: [test_pipeline_stops_at_first_failure: 失敗した段階で止まり、失敗が結果に残ることを検証する]
    #   処理: [1: 2段目が失敗する段階列を実行する, 2: 3段目が実行されないことと失敗理由を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_pipeline_stops_at_first_failure(self):
        registry = ProcessorRegistry()
        registry.register(CallablePostProcessor(_manifest("std"), _std_func))
        registry.register(
            ExecutableProcessor(
                _manifest("exe", kind="exe", settings=_COMMON_SETTINGS),
                [sys.executable, "-I", EXE_FIXTURE],
            )
        )
        steps = [PipelineStep("std"), PipelineStep("exe", {"fail": True}), PipelineStep("std")]
        run = run_pipeline(registry, steps, self.input_path, self.work_dir)
        self.assertFalse(run.ok)
        self.assertEqual(len(run.steps), 2)
        self.assertFalse(run.steps[1].ok)
        self.assertIn("終了コード 3", run.steps[1].error)
        self.assertEqual(run.final_output_path, "")

    # {
    #   責務: [test_pipeline_rejects_broken_configuration: 段階構成の誤りが実行前に拒否されることを検証する]
    #   処理: [1: 未登録の処理器名、型の繋がらない段階、空の段階列を渡す, 2: いずれも PostProcessorRuntimeError になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_pipeline_rejects_broken_configuration(self):
        registry = ProcessorRegistry()
        registry.register(CallablePostProcessor(_manifest("std"), _std_func))
        other = manifest_from_mapping(
            {
                "name": "other",
                "version": "1",
                "source": "s",
                "license": "MIT",
                "kind": "plugin",
                "input_type": "image",
                "output_type": "image",
                "timeout_seconds": 5,
            }
        )
        registry.register(CallablePostProcessor(other, _std_func))
        with self.assertRaises(PostProcessorRuntimeError):
            run_pipeline(registry, [PipelineStep("missing")], self.input_path, self.work_dir)
        with self.assertRaises(PostProcessorRuntimeError):
            run_pipeline(
                registry,
                [PipelineStep("std"), PipelineStep("other")],
                self.input_path,
                self.work_dir,
            )
        with self.assertRaises(PostProcessorRuntimeError):
            run_pipeline(registry, [], self.input_path, self.work_dir)


# {
#   責務: [ExternalProcessorTests: 外部exeとHTTP Processorの実行・タイムアウト・キャンセルを検証する]
#   フィールド: []
#   処理: [実際の子プロセスと一時HTTPサーバーで、成功・失敗・時間切れ・キャンセルを確かめる]
# }
class ExternalProcessorTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時ディレクトリと入力ファイルを用意する]
    #   処理: [1: 一時ディレクトリを作る, 2: 入力ファイルを書く]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.input_path = os.path.join(self._tmp.name, "in.bin")
        with open(self.input_path, "wb") as handle:
            handle.write(b"base")

    # {
    #   責務: [tearDown: 一時ディレクトリを片付ける]
    #   処理: [一時ディレクトリを削除する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    #   責務: [_exe: テスト用の exe Processor を作る]
    #   処理: [代表 exe を -I 付きで明示的に起動する処理器を作る]
    #   引数: [timeout: タイムアウト秒]
    #   戻り値: [processor: exe Processor]
    # }
    def _exe(self, timeout=10):
        return ExecutableProcessor(
            _manifest("exe", kind="exe", timeout=timeout, settings=_COMMON_SETTINGS),
            [sys.executable, "-I", EXE_FIXTURE],
        )

    # {
    #   責務: [_request: 入力から出力先を決めた処理要求を作る]
    #   処理: [作業ディレクトリ内の out.bin を出力先にする]
    #   引数: [settings: 設定の辞書]
    #   戻り値: [request: 処理要求]
    # }
    def _request(self, settings=None):
        return ProcessRequest(
            self.input_path, os.path.join(self._tmp.name, "out.bin"), settings or {}
        )

    # {
    #   責務: [test_exe_processor_runs_and_writes_output: 外部exeが入出力パス付きで起動され出力を作ることを検証する]
    #   処理: [1: exe Processor を実行する, 2: 成功と出力内容を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_runs_and_writes_output(self):
        request = self._request()
        result = self._exe().process(request)
        self.assertTrue(result.ok, result.error)
        with open(request.output_path, "rb") as handle:
            self.assertEqual(handle.read(), b"base|exe")

    # {
    #   責務: [test_exe_processor_reports_exit_code_failure: 終了コードが非0の時に失敗結果になることを検証する]
    #   処理: [1: fail 設定で実行する, 2: 失敗結果と終了コードの理由を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_reports_exit_code_failure(self):
        result = self._exe().process(self._request({"fail": True}))
        self.assertFalse(result.ok)
        self.assertIn("終了コード 3", result.error)

    # {
    #   責務: [test_exe_processor_times_out: 宣言したタイムアウトを超えた子プロセスが止められることを検証する]
    #   処理: [1: 長い遅延と短いタイムアウトで実行する, 2: タイムアウトの失敗になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_times_out(self):
        started = time.monotonic()
        result = self._exe(timeout=0.5).process(self._request({"sleep_seconds": 30}))
        self.assertFalse(result.ok)
        self.assertIn("タイムアウト", result.error)
        self.assertLess(time.monotonic() - started, 10)

    # {
    #   責務: [test_exe_processor_cancel_stops_running_process: 処理中の cancel で子プロセスが止まることを検証する]
    #   処理: [1: 長い遅延の処理を別スレッドで開始する, 2: cancel を呼ぶ, 3: キャンセルの失敗になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_cancel_stops_running_process(self):
        processor = self._exe(timeout=20)
        holder = {}
        worker = threading.Thread(
            target=lambda: holder.setdefault(
                "r", processor.process(self._request({"sleep_seconds": 30}))
            )
        )
        worker.start()
        time.sleep(0.7)
        processor.cancel()
        worker.join(15)
        self.assertFalse(worker.is_alive())
        self.assertFalse(holder["r"].ok)
        self.assertIn("キャンセル", holder["r"].error)

    # {
    #   責務: [test_exe_processor_missing_binary_is_failure: 存在しない実行ファイルが失敗結果になることを検証する]
    #   処理: [1: 存在しない実行ファイルの処理器を作る, 2: 健康確認と処理が失敗になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_missing_binary_is_failure(self):
        processor = ExecutableProcessor(
            _manifest("ghost", kind="exe"), ["/nonexistent/processor-binary"]
        )
        self.assertFalse(processor.health().ok)
        result = processor.process(self._request())
        self.assertFalse(result.ok)

    # {
    #   責務: [test_exe_processor_rejects_empty_argv: 空の起動コマンドが拒否されることを検証する]
    #   処理: [1: 空の argv を渡す, 2: PostProcessorRuntimeError になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_exe_processor_rejects_empty_argv(self):
        with self.assertRaises(PostProcessorRuntimeError):
            ExecutableProcessor(_manifest("e", kind="exe"), [])

    # {
    #   責務: [_http: テスト用の HTTP Processor と停止用サーバーを作る]
    #   処理: [1: 代表サーバーを起動する, 2: 接続先を指す HttpProcessor を作る]
    #   引数: [timeout: タイムアウト秒]
    #   戻り値: [pair: (処理器, サーバー)]
    # }
    def _http(self, timeout=10):
        server = make_server()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base_url = f"http://127.0.0.1:{server.server_address[1]}/"
        processor = HttpProcessor(
            _manifest("http", kind="http", timeout=timeout, settings=_COMMON_SETTINGS), base_url
        )
        return processor, server

    # {
    #   責務: [test_http_processor_runs_and_reports_warnings: HTTP Processor が処理して警告を返すことを検証する]
    #   処理: [1: 代表サーバーへ処理を依頼する, 2: 出力内容・警告・健康確認を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_runs_and_reports_warnings(self):
        processor, _server = self._http()
        self.assertTrue(processor.health().ok)
        request = ProcessRequest(self.input_path, os.path.join(self._tmp.name, "h.bin"))
        result = processor.process(request)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.warnings, ("http sample warning",))
        with open(request.output_path, "rb") as handle:
            self.assertEqual(handle.read(), b"base|http")

    # {
    #   責務: [test_http_processor_reports_failure_response: 応答の ok が false の時に失敗結果になることを検証する]
    #   処理: [1: fail 設定で依頼する, 2: 応答の error が理由として返ることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_reports_failure_response(self):
        processor, _server = self._http()
        request = ProcessRequest(
            self.input_path, os.path.join(self._tmp.name, "h.bin"), {"fail": True}
        )
        result = processor.process(request)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "意図的な失敗です")

    # {
    #   責務: [test_http_processor_times_out: 宣言したタイムアウトを超えた応答が失敗になることを検証する]
    #   処理: [1: 遅延のある依頼を短いタイムアウトで送る, 2: タイムアウトの失敗になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_times_out(self):
        processor, _server = self._http(timeout=0.3)
        request = ProcessRequest(
            self.input_path, os.path.join(self._tmp.name, "h.bin"), {"sleep_seconds": 2}
        )
        result = processor.process(request)
        self.assertFalse(result.ok)
        self.assertIn("タイムアウト", result.error)

    # {
    #   責務: [test_http_processor_cancel_notifies_server_and_discards_result: cancel が /cancel に届き、結果が採用されないことを検証する]
    #   処理: [1: 遅延のある依頼を別スレッドで開始する, 2: cancel を呼ぶ, 3: キャンセル件数と失敗結果を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_cancel_notifies_server_and_discards_result(self):
        processor, server = self._http(timeout=10)
        request = ProcessRequest(
            self.input_path, os.path.join(self._tmp.name, "h.bin"), {"sleep_seconds": 1.5}
        )
        holder = {}
        worker = threading.Thread(target=lambda: holder.setdefault("r", processor.process(request)))
        worker.start()
        time.sleep(0.5)
        processor.cancel()
        worker.join(15)
        self.assertFalse(holder["r"].ok)
        self.assertEqual(server.cancel_count, 1)

    # {
    #   責務: [test_http_processor_unreachable_is_failure: 接続できない接続先が失敗結果になることを検証する]
    #   処理: [1: 使われていない接続先を指す処理器を作る, 2: 健康確認と処理が失敗になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_unreachable_is_failure(self):
        processor = HttpProcessor(_manifest("dead", kind="http", timeout=2), "http://127.0.0.1:1")
        self.assertFalse(processor.health().ok)
        request = ProcessRequest(self.input_path, os.path.join(self._tmp.name, "d.bin"))
        result = processor.process(request)
        self.assertFalse(result.ok)

    # {
    #   責務: [test_http_processor_rejects_non_http_url: http・https 以外の接続先が拒否されることを検証する]
    #   処理: [1: file や空のURLを渡す, 2: PostProcessorRuntimeError になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_http_processor_rejects_non_http_url(self):
        for url in ("file:///tmp/x", "localhost:8000", ""):
            with self.subTest(url=url):
                with self.assertRaises(PostProcessorRuntimeError):
                    HttpProcessor(_manifest("h", kind="http"), url)


if __name__ == "__main__":
    unittest.main()
