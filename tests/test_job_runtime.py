from pathlib import Path
import sys
import tempfile
from threading import Event, Thread
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image
from comfyui_support_tools.applications.main_gui.data.processing.action_io import ActionIO
from comfyui_support_tools.applications.main_gui.data.processing.job_runtime import JobRuntime
from comfyui_support_tools.applications.main_gui.data.processing.media_io import MediaIO
from comfyui_support_tools.shared.contracts.inspector_contracts import ActionRequest, TaggerSettings


# {
# 責務: [ wait_for: 述語が真になるまで上限秒数の範囲で待機する補助関数の検証用待ち処理を行う ]
# 処理: [ 1: 期限時刻を計算する, 2: 述語を短い間隔で確認する, 3: 真になったら戻り、期限を過ぎたら AssertionError を送出する ]
# 引数: [ predicate: 真偽を返す判定関数, timeout: 待機上限秒数 ]
# 戻り値: [ ]
# }
def wait_for(predicate, timeout=4):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


# {
# 責務: [ JobRuntimeTests: ジョブ実行基盤のライフサイクル、並行数制限、キャンセル、履歴上限の振る舞いを検証する ]
# フィールド: [ ]
# }
class JobRuntimeTests(unittest.TestCase):
    # {
    # 責務: [ test_lifecycle_progress_logs_times_backend_id_and_error: ジョブの開始から完了・失敗までの進捗、ログ、時刻、バックエンド ID、エラーが記録されることを確認する ]
    # 処理: [ 1: ジョブを登録して実行する, 2: 進捗とログの記録を待つ, 3: 時刻とバックエンド ID を確認する, 4: 失敗時のエラー内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_lifecycle_progress_logs_times_backend_id_and_error(self):
        runtime = JobRuntime(max_concurrent=1)
        job = runtime.create(
            "generation",
            "Generate",
            source_ids=("a",),
            source_names=("image.png",),
        )
        before = runtime.snapshots()[0]
        self.assertEqual(before.state, "queued")
        self.assertIsNone(before.started_at)
        self.assertTrue(runtime.wait_start(job))
        runtime.update(job, 0.5, "half", "step 1")
        runtime.set_backend_job_id(job, "backend-123")
        middle = runtime.snapshots()[0]
        self.assertEqual(middle.state, "running")
        self.assertEqual(middle.progress, 0.5)
        self.assertEqual(middle.backend_job_id, "backend-123")
        self.assertIn("step 1", middle.logs)
        runtime.finish(job, "done", "complete")
        after = runtime.snapshots()[0]
        self.assertEqual(after.state, "done")
        self.assertEqual(after.progress, 1.0)
        self.assertIsNotNone(after.started_at)
        self.assertIsNotNone(after.finished_at)
        self.assertGreaterEqual(after.finished_at, after.started_at)

        failed = runtime.create("api", "Backend call")
        self.assertTrue(runtime.wait_start(failed))
        runtime.finish(failed, "error", "Backend disconnected", "HTTP timeout")
        error = next(item for item in runtime.snapshots() if item.id == failed)
        self.assertEqual(error.state, "error")
        self.assertIn("HTTP timeout", error.error)
        runtime.close()

    # {
    # 責務: [ test_concurrency_limit_keeps_second_queued_and_queued_cancel_wakes_waiter: 並行数上限を超えたジョブが待機状態に留まり、待機中のキャンセルが待機者を起こすことを確認する ]
    # 処理: [ 1: 上限数のジョブを実行中にする, 2: 2件目を待機状態にする, 3: 待機中のジョブをキャンセルする, 4: 待機者が解放されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_concurrency_limit_keeps_second_queued_and_queued_cancel_wakes_waiter(self):
        runtime = JobRuntime(max_concurrent=1)
        cancel_one, cancel_two = Event(), Event()
        first = runtime.create("one", "first", cancel_event=cancel_one)
        second = runtime.create("two", "second", cancel_event=cancel_two)
        release = Event()
        results = {}

        # {
        # 責務: [ worker: 模擬の実行中ジョブを作り、解放イベントまで処理を保留する ]
        # 処理: [ 1: 解放イベントを待つ, 2: 解放後に完了する ]
        # 引数: [ job: 模擬対象のジョブ, release_event: 解放を通知するイベント ]
        # 戻り値: [ ]
        # }
        def worker(job, release_event=None):
            results[job] = runtime.wait_start(job)
            if results[job] and release_event is not None:
                release_event.wait(3)
                runtime.finish(job, "done", "done")

        t1 = Thread(target=worker, args=(first, release))
        t2 = Thread(target=worker, args=(second,))
        t1.start()
        wait_for(lambda: next(item for item in runtime.snapshots() if item.id == first).state == "running")
        t2.start()
        wait_for(lambda: next(item for item in runtime.snapshots() if item.id == second).state == "queued")
        self.assertTrue(runtime.cancel(second))
        t2.join(2)
        self.assertFalse(t2.is_alive())
        self.assertFalse(results[second])
        self.assertTrue(cancel_two.is_set())
        release.set()
        t1.join(2)
        states = {item.id: item.state for item in runtime.snapshots()}
        self.assertEqual(states[first], "done")
        self.assertEqual(states[second], "cancelled")
        runtime.close()

    # {
    # 責務: [ test_running_cancel_is_cooperative_and_shutdown_never_waits: 実行中ジョブのキャンセルが協調的に行われ、停止処理が待ち続けないことを確認する ]
    # 処理: [ 1: 長時間ジョブを実行中にする, 2: キャンセルを要求する, 3: 終了処理が待たずに戻ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_running_cancel_is_cooperative_and_shutdown_never_waits(self):
        runtime = JobRuntime(max_concurrent=1)
        cancel = Event()
        job = runtime.create("slow", "slow io", cancel_event=cancel)
        self.assertTrue(runtime.wait_start(job))
        self.assertTrue(runtime.cancel(job))
        current = runtime.snapshots()[0]
        self.assertEqual(current.state, "running")
        self.assertTrue(cancel.is_set())
        self.assertIn("停止要求", current.message)
        start = time.monotonic()
        runtime.close()
        self.assertLess(time.monotonic() - start, 0.2)

    # {
    # 責務: [ test_history_is_bounded_and_progress_validation_is_strict: 履歴が上限件数で打ち切られ、不正な進捗値が拒否されることを確認する ]
    # 処理: [ 1: 履歴上限を超える件数のジョブを記録する, 2: 古い履歴が除外されることを確認する, 3: 範囲外の進捗値で例外になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_history_is_bounded_and_progress_validation_is_strict(self):
        runtime = JobRuntime(max_concurrent=1, history_limit=10)
        for index in range(12):
            job = runtime.create("test", f"job {index}")
            self.assertTrue(runtime.wait_start(job))
            runtime.finish(job, "done")
        snapshots = runtime.snapshots()
        self.assertEqual(len(snapshots), 10)
        self.assertEqual(snapshots[0].action, "job 11")
        job = runtime.create("bad-progress", "bad")
        self.assertTrue(runtime.wait_start(job))
        for value in (-0.1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                runtime.update(job, value)
        runtime.finish(job, "cancelled")
        runtime.close()

    # {
    # 責務: [ test_contract_reserves_retry_lineage_without_claiming_handler: 再試行の系譜を契約として保持し、処理ハンドラーの存在を主張しないことを確認する ]
    # 処理: [ 1: 再試行用の契約データを作る, 2: 系譜の項目が保持されることを確認する, 3: ハンドラーが登録されていないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_contract_reserves_retry_lineage_without_claiming_handler(self):
        runtime = JobRuntime()
        original = runtime.create("tag", "tag", retryable=False)
        self.assertTrue(runtime.wait_start(original))
        runtime.finish(original, "error", error="temporary")
        retry = runtime.create("tag", "tag retry", retry_of=original, retryable=False)
        snapshot = next(item for item in runtime.snapshots() if item.id == retry)
        self.assertEqual(snapshot.retry_of, original)
        self.assertFalse(snapshot.retryable)
        runtime.cancel(retry)
        runtime.close()


# {
# 責務: [ SharedExistingProcessJobTests: メディア走査とタガー処理が同じジョブモデルを共有することを検証する ]
# フィールド: [ ]
# }
class SharedExistingProcessJobTests(unittest.TestCase):
    # {
    # 責務: [ test_media_scan_and_tagger_actions_share_one_job_model: メディア走査とタガーの操作が同一のジョブモデルで実行されることを確認する ]
    # 処理: [ 1: 模擬トランスポートを用意する, 2: 走査とタグ付けの操作をジョブとして実行する, 3: 両者が同じジョブ種別で記録されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_media_scan_and_tagger_actions_share_one_job_model(self):
        # {
        # 責務: [ FakeTransport: タガー通信の代わりに呼び出しを記録する模擬トランスポートを表す ]
        # フィールド: [ ]
        # }
        class FakeTransport:
            # {
            # 責務: [ probe: タガー接続の確認要求に対して模擬応答を返す ]
            # 処理: [ 1: 接続確認の要求を受け取る, 2: 模擬応答を返す ]
            # 引数: [ _settings: 接続設定（未使用） ]
            # 戻り値: [ ]
            # }
            def probe(self, _settings):
                return ("fixture-model",)

            # {
            # 責務: [ tag: 画像のタグ付け要求に対して模擬応答を返す ]
            # 処理: [ 1: タグ付けの要求を受け取る, 2: 模擬応答を返す ]
            # 引数: [ _item: 対象の画像, _settings: 接続設定（未使用） ]
            # 戻り値: [ ]
            # }
            def tag(self, _item, _settings):
                return {"tags": {"fixture": 0.99}}

        runtime = JobRuntime(max_concurrent=2)
        media = MediaIO(runtime)
        action = ActionIO(FakeTransport(), runtime)
        try:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = root / "画像.png"
                Image.new("RGB", (20, 20), "blue").save(path)
                media.scan(str(root), "library")
                media_items = []
                done = False
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline and not done:
                    for event in media.poll():
                        media_items.extend(event.items)
                        done = done or event.kind in ("done", "error")
                    time.sleep(0.01)
                self.assertTrue(done)
                self.assertEqual(len(media_items), 1)

                settings = TaggerSettings(
                    "http://127.0.0.1:1/pixai/v1/interrogate",
                    "fixture-model",
                )
                action.start(ActionRequest(1, "probe", settings))
                probe_done = False
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline and not probe_done:
                    probe_done = any(event.kind == "done" for event in action.poll())
                    time.sleep(0.01)
                self.assertTrue(probe_done)

                action.start(ActionRequest(2, "tag", settings, tuple(media_items)))
                tag_done = False
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline and not tag_done:
                    tag_done = any(event.kind == "done" for event in action.poll())
                    time.sleep(0.01)
                self.assertTrue(tag_done)

            snapshots = runtime.snapshots()
            kinds = {job.kind for job in snapshots}
            self.assertTrue({"media_scan", "tagger_probe", "tagger_tag"}.issubset(kinds))
            self.assertTrue(all(job.state == "done" for job in snapshots))
            tag = next(job for job in snapshots if job.kind == "tagger_tag")
            self.assertEqual(tag.progress, 1.0)
            self.assertEqual(tag.source_names, ("画像.png",))
            scan = next(job for job in snapshots if job.kind == "media_scan")
            self.assertIn("読込完了", scan.message)
        finally:
            action.close()
            media.close()
            runtime.close()


if __name__ == "__main__":
    unittest.main()
