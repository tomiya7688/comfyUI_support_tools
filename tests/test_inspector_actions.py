import base64
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PIL import Image
from comfyui_support_tools.shared.contracts.media_item import MediaItem
from comfyui_support_tools.shared.contracts.inspector_contracts import ActionEvent, MediaNotes, ScoredLabel, TaggerSettings
from comfyui_support_tools.applications.main_gui.process.processing.inspector_state import InspectorState
from comfyui_support_tools.applications.main_gui.process.processing.media_actions import validate_settings
from comfyui_support_tools.applications.main_gui.process.processing.tag_result import parse_tags
from comfyui_support_tools.applications.main_gui.data.processing.tagger_transport import TaggerTransport
from comfyui_support_tools.applications.main_gui.data.processing.action_io import ActionIO
from comfyui_support_tools.entrypoints.inspector import create_inspector
from tests.inspector_http_fixture import TaggerFixture


# {
# 責務: [ sample: テスト用の画像ファイルを作成し、その MediaItem を返す補助関数の検証前提を作る ]
# 処理: [ 1: 一時ディレクトリに青い画像を保存する, 2: ファイルの大きさと更新時刻を取得する, 3: MediaItem を組み立てて返す ]
# 引数: [ root: 作成先ディレクトリ, name: 画像ファイル名 ]
# 戻り値: [ item: 作成した MediaItem ]
# }
def sample(root, name="画像 sample.png"):
    path = root/name
    Image.new("RGB", (40, 30), "blue").save(path)
    stat = path.stat()
    return MediaItem(name, str(path), name, "image", "library", stat.st_size, stat.st_mtime_ns)


# {
# 責務: [ drain: Commander の処理完了までメッセージを回収し、回収結果を返す補助関数を行う ]
# 処理: [ 1: 期限時刻を計算する, 2: メッセージを回収する, 3: 処理が終わったら回収結果を返す, 4: 期限を過ぎたら AssertionError を送出する ]
# 引数: [ commander: 検証対象の Commander, timeout: 待機上限秒数 ]
# 戻り値: [ messages: 回収したメッセージ一覧 ]
# }
def drain(commander, timeout=5):
    messages = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        messages.extend(commander.poll())
        if not commander.status().busy:
            return messages
        time.sleep(.01)
    raise AssertionError("Action timed out")


# {
# 責務: [ InspectorStateTests: インスペクターの選択、アクション可否、メモ、結果反映の状態遷移を検証する ]
# フィールド: [ state: 検証対象のインスペクター状態, a: 基準となる MediaItem, b: a を複製した別 MediaItem ]
# }
class InspectorStateTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に、設定済みで対象を選択したインスペクター状態を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.state = InspectorState()
        self.a = MediaItem("a", "/a.png", "a.png", "image", "library", 1, 1)
        self.b = replace(self.a, id="b", path="/b.png", name="b.png")
        self.state.configure(TaggerSettings("http://localhost:7861/pixai/v1/interrogate", "test"))
        self.state.models, self.state.ready = ("test",), True
        self.state.select((self.a,))

    # {
    # 責務: [ test_all_expected_actions_exist_and_placeholders_explain_why: 想定どおりのアクションが揃い、未実装のアクションは理由付きで無効になることを確認する ]
    # 処理: [ 1: アクション一覧を取得する, 2: ID 集合を期待値と比べる, 3: 未実装アクションの理由を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_all_expected_actions_exist_and_placeholders_explain_why(self):
        options = self.state.options()
        self.assertEqual({o.definition.id for o in options}, {"tag", "style", "img2img", "dataset", "character", "variations", "video"})
        self.assertTrue(options[0].enabled)
        self.assertTrue(all(not o.enabled and "未実装" in o.reason for o in options[1:]))

    # {
    # 責務: [ test_no_selection_mixed_video_and_unknown_action_blocked: 未選択、動画の混在、未知のアクションがいずれも実行前にブロックされることを確認する ]
    # 処理: [ 1: 空の選択、動画を含む選択、混在した選択を順に試す, 2: 各アクションが拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_no_selection_mixed_video_and_unknown_action_blocked(self):
        for items in ((), (replace(self.a, kind="video"),), (self.a, replace(self.b, kind="video"))):
            self.state.select(items)
            with self.assertRaises(ValueError):
                self.state.begin("tag")
        with self.assertRaises(ValueError):
            self.state.begin("unknown")

    # {
    # 責務: [ test_selection_cannot_exceed_sixty_or_duplicate_ids: 選択数の上限と ID の重複が拒否されることを確認する ]
    # 処理: [ 1: 上限を超える選択を試す, 2: 同じ ID を含む選択を試す, 3: いずれも拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selection_cannot_exceed_sixty_or_duplicate_ids(self):
        for items in ((self.a, self.a), tuple(replace(self.a, id=str(i)) for i in range(61))):
            with self.assertRaises(ValueError):
                self.state.select(items)

    # {
    # 責務: [ test_notes_are_separate_and_tag_result_preserves_other_fields: メモが項目ごとに分かれ、タグ結果の更新が他の項目を壊さないことを確認する ]
    # 処理: [ 1: メモを項目ごとに設定する, 2: タグ結果を反映する, 3: 他の項目が保持されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_notes_are_separate_and_tag_result_preserves_other_fields(self):
        notes = MediaNotes(("old",), ("watercolor",), "prompt", "negative", "character", "dataset")
        self.state.save_notes(notes)
        request = self.state.begin("tag")
        self.state.accept((ActionEvent(request.token, "result", self.a, message='{"tags":{"sky":0.9}}'),
                           ActionEvent(request.token, "done")))
        self.assertEqual(
            self.state.current_notes(),
            replace(
                notes,
                content_tags=("sky",),
                tagger_backend="pixai_http",
                tagger_model="test",
                content_scores=(ScoredLabel("sky", 0.9),),
            ),
        )

    # {
    # 責務: [ test_immutable_batch_snapshot_and_results_do_not_follow_new_selection: 一括実行の対象は開始時点の不変なスナップショットであり、後の選択変更に影響されないことを確認する ]
    # 処理: [ 1: 一括実行を開始する, 2: 選択を変更する, 3: 結果が開始時の対象に対応することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_immutable_batch_snapshot_and_results_do_not_follow_new_selection(self):
        self.state.select((self.a, self.b))
        request = self.state.begin("tag")
        self.state.select((self.b,))
        self.assertEqual(request.items, (self.a, self.b))
        self.state.accept((ActionEvent(request.token, "result", self.a, message='{"tags":"landscape"}'),))
        self.assertEqual(self.state.current_notes(), MediaNotes())
        self.state.select((self.a,))
        self.assertEqual(self.state.current_notes().content_tags, ("landscape",))

    # {
    # 責務: [ test_pending_actions_cannot_be_double_submitted_or_edit_notes: 実行中のアクションは二重送信されず、実行中はメモを編集できないことを確認する ]
    # 処理: [ 1: アクションを実行中にする, 2: 同じアクションを再送する, 3: メモ編集を試す, 4: いずれも拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_pending_actions_cannot_be_double_submitted_or_edit_notes(self):
        self.state.begin("tag")
        for call in (lambda: self.state.begin("tag"), lambda: self.state.save_notes(MediaNotes()),
                     lambda: self.state.configure(self.state.settings)):
            with self.assertRaises(ValueError):
                call()

    # {
    # 責務: [ test_failed_and_stale_duplicate_results_do_not_corrupt_notes: 失敗した結果や古い重複結果がメモを壊さないことを確認する ]
    # 処理: [ 1: 失敗結果を反映する, 2: 古い重複結果を反映する, 3: メモが変わらないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_failed_and_stale_duplicate_results_do_not_corrupt_notes(self):
        request = self.state.begin("tag")
        self.state.accept((ActionEvent(request.token-1, "result", self.a, message='{"tags":"stale"}'),))
        self.assertEqual(self.state.current_notes(), MediaNotes())
        bad = ActionEvent(request.token, "result", self.a, message='{"error":"server secret"}')
        messages = self.state.accept((bad, bad, ActionEvent(request.token, "done")))
        self.assertEqual(self.state.failures, 1)
        self.assertNotIn("server secret", str(messages))
        self.assertFalse(self.state.busy)

    # {
    # 責務: [ test_url_change_invalidates_probe_model_change_requires_supported_model: 接続 URL の変更で確認結果が無効になり、モデル変更は対応モデルに限られることを確認する ]
    # 処理: [ 1: 接続 URL を変更する, 2: 確認結果が無効になることを確認する, 3: 未対応モデルへの変更が拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_url_change_invalidates_probe_model_change_requires_supported_model(self):
        self.state.configure(replace(self.state.settings, model="missing"))
        self.assertFalse(self.state.ready)
        self.state.configure(replace(self.state.settings, model="test"))
        self.assertTrue(self.state.ready)
        self.state.configure(replace(self.state.settings, url="http://localhost:9999/tagger/v1/interrogate"))
        self.assertEqual(self.state.models, ())
        self.assertFalse(self.state.ready)

    # {
    # 責務: [ test_probe_auto_selects_first_model_and_failure_disables_action: 接続確認で最初のモデルが自動選択され、失敗時にはアクションが無効になることを確認する ]
    # 処理: [ 1: 成功する接続確認を反映する, 2: 最初のモデルが選ばれることを確認する, 3: 失敗時にアクションが無効になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_probe_auto_selects_first_model_and_failure_disables_action(self):
        self.state.configure(replace(self.state.settings, model=""))
        req = self.state.begin("probe")
        self.state.accept((ActionEvent(req.token, "models", models=("first",)), ActionEvent(req.token, "done", message="完了")))
        self.assertEqual(self.state.settings.model, "first")
        self.assertTrue(self.state.ready)
        req = self.state.begin("probe")
        self.state.accept((ActionEvent(req.token, "error", message="not installed"), ActionEvent(req.token, "done", message="完了")))
        self.assertFalse(self.state.ready)
        self.assertIn("not installed", self.state.message)

    # {
    # 責務: [ test_modified_file_invalidates_notes_and_rejects_old_tag_result: 画像ファイルが変更されるとメモが無効になり、古いタグ結果が拒否されることを確認する ]
    # 処理: [ 1: ファイルの更新時刻を変える, 2: メモの無効化を確認する, 3: 古いタグ結果の反映が拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_modified_file_invalidates_notes_and_rejects_old_tag_result(self):
        self.state.save_notes(MediaNotes(content_tags=("old",)))
        request = self.state.begin("tag")
        updated = replace(self.a, modified_ns=2)
        self.state.select((updated,))
        self.assertEqual(self.state.current_notes(), MediaNotes())
        self.state.accept((ActionEvent(request.token, "result", self.a, message='{"tags":"stale"}'),))
        self.assertEqual(self.state.current_notes(), MediaNotes())
        self.assertEqual(self.state.failures, 1)

    # {
    # 責務: [ test_session_notes_limit_and_validation: セッション内メモの件数上限と入力検証が働くことを確認する ]
    # 処理: [ 1: 上限を超えるメモを追加する, 2: 不正なメモの入力を試す, 3: 上限と検証の結果を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_session_notes_limit_and_validation(self):
        with self.assertRaises(ValueError):
            self.state.save_notes(MediaNotes(prompt="x"*8193))
        self.state.notes = {str(i): MediaNotes() for i in range(4096)}
        with self.assertRaises(ValueError):
            self.state.save_notes(MediaNotes())


# {
# 責務: [ TagProtocolTests: タガー設定の検証とタグ結果の形式、信頼度による絞り込みを検証する ]
# フィールド: [ ]
# }
class TagProtocolTests(unittest.TestCase):
    # {
    # 責務: [ test_settings_reject_wrong_schemes_credentials_queries_and_bad_numbers: 不正なスキーム、認証情報、クエリ、数値の設定が拒否されることを確認する ]
    # 処理: [ 1: 不正な URL の設定を順に試す, 2: 不正な数値の設定を試す, 3: いずれも拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_settings_reject_wrong_schemes_credentials_queries_and_bad_numbers(self):
        for url in ("", "file:///tmp/image", "http://u:p@localhost/pixai/v1/interrogate",
                    "http://localhost/pixai/v1/interrogate?token=secret", "http://localhost/wrong", "http://localhost:99999/pixai/v1/interrogate"):
            with self.assertRaises(ValueError):
                validate_settings(TaggerSettings(url))
        valid = TaggerSettings("https://example.org/pixai/v1/interrogate", "test")
        validate_settings(valid)
        for settings in (replace(valid, threshold=float("nan")), replace(valid, timeout=0), replace(valid, character_threshold=2)):
            with self.assertRaises(ValueError):
                validate_settings(settings)

    # {
    # 責務: [ test_tag_shapes_and_confidence_filter: タグ結果の形式が解釈され、信頼度の閾値で絞り込まれることを確認する ]
    # 処理: [ 1: タグ結果を解析する, 2: 閾値を指定して絞り込む, 3: 残ったタグを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_tag_shapes_and_confidence_filter(self):
        for response in ({"tag": {"sky": .9, "low": .1}}, {"tags": [{"name": "sky", "confidence": .9}]},
                         {"caption": "sky, sky"}, ["sky"]):
            self.assertEqual(parse_tags(response, .35), ("sky",))
        self.assertEqual(parse_tags({"tags": [], "style": ["not content"]}, .35), ())
        for response in ({"error":"bad"}, {"sky": float("nan")}, {"sky":True}, {"sky":2}, {"unknown": {"nested":5}}, [42]):
            with self.assertRaises(ValueError):
                parse_tags(response, .35)


# {
# 責務: [ TagTransportTests: タガー転送の HTTP 要求内容、リダイレクト、画像検証、キャンセル、バッチ処理を検証する ]
# フィールド: [ ]
# }
class TagTransportTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に一時ディレクトリと転送設定を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.fixture = TaggerFixture()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.fixture.close)
        self.addCleanup(self.tmp.cleanup)
        self.item = sample(Path(self.tmp.name))
        self.settings = TaggerSettings(self.fixture.url, "fixture-model")
        self.transport = TaggerTransport()

    # {
    # 責務: [ test_real_http_payload_and_models_match_existing_folder_tagger_contract: 実際の HTTP 要求内容とモデル一覧が既存のフォルダタガー契約と一致することを確認する ]
    # 処理: [ 1: 要求内容を組み立てる, 2: モデル一覧を取得する, 3: 既存契約と一致することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_real_http_payload_and_models_match_existing_folder_tagger_contract(self):
        self.assertEqual(self.transport.probe(self.settings), ("fixture-model",))
        self.transport.tag(self.item, self.settings)
        verb, path, payload = self.fixture.requests[-1]
        self.assertEqual((verb,path), ("POST", "/pixai/v1/interrogate"))
        self.assertEqual(base64.b64decode(payload["image"]), Path(self.item.path).read_bytes())
        self.assertEqual(payload["character_threshold"], .85)
        self.assertEqual(payload["model"], "fixture-model")

    # {
    # 責務: [ test_generic_tagger_payload_omits_pixai_only_field: 汎用タガーの要求から PixAI 専用の項目が省かれることを確認する ]
    # 処理: [ 1: 汎用タガー向けの要求を組み立てる, 2: PixAI 専用項目が無いことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_generic_tagger_payload_omits_pixai_only_field(self):
        self.transport.tag(self.item, replace(self.settings, url=self.fixture.url.replace("pixai", "tagger")))
        self.assertNotIn("character_threshold", self.fixture.requests[-1][2])

    # {
    # 責務: [ test_redirect_never_forwards_image_to_another_target: リダイレクト先に画像を転送しないことを確認する ]
    # 処理: [ 1: リダイレクトを返す応答を用意する, 2: 画像が別の宛先へ送られないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_redirect_never_forwards_image_to_another_target(self):
        self.fixture.code, self.fixture.redirect = 302, self.fixture.url+"/leak"
        with self.assertRaises(ValueError):
            self.transport.tag(self.item, self.settings)
        self.assertEqual(len(self.fixture.requests), 1)

    # {
    # 責務: [ test_missing_changed_corrupt_and_oversized_images_never_post: 存在しない、変更された、壊れた、過大な画像は送信されないことを確認する ]
    # 処理: [ 1: 各種の不正な画像を用意する, 2: 送信が行われないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_missing_changed_corrupt_and_oversized_images_never_post(self):
        path=Path(self.item.path)
        path.write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            self.transport.tag(self.item,self.settings)
        stat=path.stat()
        broken=replace(self.item,size=stat.st_size,modified_ns=stat.st_mtime_ns)
        with self.assertRaises(ValueError):
            self.transport.tag(broken,self.settings)
        path.unlink()
        with self.assertRaises(ValueError):
            self.transport.tag(self.item,self.settings)
        item=sample(Path(self.tmp.name))
        from comfyui_support_tools.applications.main_gui.data.processing import tagger_transport
        with mock.patch.object(tagger_transport,"MAX_IMAGE_BYTES",1), self.assertRaises(ValueError):
            self.transport.tag(item,self.settings)
        self.assertEqual(self.fixture.requests, [])

    # {
    # 責務: [ test_bad_or_empty_models_fail: 不正または空のモデル一覧が失敗として扱われることを確認する ]
    # 処理: [ 1: 不正なモデル一覧を返す応答を用意する, 2: 空のモデル一覧を返す応答を用意する, 3: いずれも失敗することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_bad_or_empty_models_fail(self):
        for response in ({"models":[]}, {"models":[42]}, {"error":"oops"}):
            self.fixture.models=response
            with self.assertRaises(ValueError):
                self.transport.probe(self.settings)

    # {
    # 責務: [ test_disconnected_backend_returns_explicit_error: バックエンドに接続できない時、明確なエラーが返ることを確認する ]
    # 処理: [ 1: 接続できない宛先を指定する, 2: 明確なエラーが返ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_disconnected_backend_returns_explicit_error(self):
        with mock.patch.object(self.transport._opener,"open",side_effect=TimeoutError):
            with self.assertRaisesRegex(ValueError,"timeout"):
                self.transport.probe(self.settings)

    # {
    # 責務: [ test_response_limit: 応答サイズの上限を超えると拒否されることを確認する ]
    # 処理: [ 1: 上限を超える応答を用意する, 2: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_response_limit(self):
        self.fixture.models={"models":["x"*(1024*1024)]}
        with self.assertRaisesRegex(ValueError,"上限"):
            self.transport.probe(self.settings)

    # {
    # 責務: [ test_gui_free_facade_runs_real_batch_and_keeps_partial_failures: GUI を使わない窓口で実際のバッチ処理を実行し、一部の失敗を保持することを確認する ]
    # 処理: [ 1: GUI を使わない窓口を作る, 2: 成功と失敗を含むバッチを実行する, 3: 一部の失敗が結果に残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_gui_free_facade_runs_real_batch_and_keeps_partial_failures(self):
        controller=create_inspector()
        self.addCleanup(controller.close)
        controller.configure(self.settings)
        controller.start("probe")
        drain(controller)
        second=sample(Path(self.tmp.name), "second.png")
        bad=replace(self.item,id="missing",path=self.item.path+".missing")
        controller.select((self.item,second,bad))
        controller.start("tag")
        messages=drain(controller)
        self.assertIn("成功2 / 失敗1",controller.status().message)
        controller.select((second,))
        self.assertEqual(controller.notes().content_tags,("landscape","sky"))
        self.assertTrue(any("missing" in text or "ありません" in text for text in messages))

    # {
    # 責務: [ test_cancellation_prevents_later_batch_items_and_close_is_nonblocking: キャンセル後の後続バッチ項目が実行されず、close が待たずに戻ることを確認する ]
    # 処理: [ 1: バッチを開始する, 2: 途中でキャンセルする, 3: 後続項目が実行されず close が待たずに戻ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_cancellation_prevents_later_batch_items_and_close_is_nonblocking(self):
        entered,release=Event(),Event()
        transport=mock.Mock()
        # {
        # 責務: [ slow: キャンセル検証用に応答を遅らせる模擬処理を行う ]
        # 処理: [  ]
        # 引数: [ ]
        # 戻り値: [ ]
        # }
        def slow(*args):
            entered.set(); release.wait(3); return {"tags":["sky"]}
        transport.tag.side_effect=slow
        io=ActionIO(transport)
        state=InspectorState();state.configure(self.settings);state.ready=True
        state.select((self.item,replace(self.item,id="second")))
        try:
            io.start(state.begin("tag"))
            self.assertTrue(entered.wait(2))
            io.cancel();release.set()
            io._thread.join(3)
            self.assertFalse(io._thread.is_alive())
            self.assertEqual(transport.tag.call_count,1)
            events=io.poll()
            self.assertEqual(events[-1].kind,"done")
            self.assertIn("停止",events[-1].message)
        finally:
            release.set();io.close()
        self.assertEqual(io._events.maxsize,64)
        with self.assertRaises(ValueError):
            io.start(state.request)


if __name__ == "__main__":
    unittest.main()
