"""delegate_impl フックの sonnet 割合上限（3%以下）を検証するテスト。"""

import importlib.util
import json
import os
import tempfile
import unittest


# {
#   責務: [
#     load_hook: delegate_impl フックを、ファイルパスから読み込む
#   ]
#   処理: [
#     1: テストファイルの隣の .claude/hooks/delegate_impl.py を指す
#     2: importlib でモジュールとして読み込む
#   ]
#   引数: []
#   戻り値: [
#     module: 読み込んだ delegate_impl モジュール
#   ]
# }
def load_hook():
    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "hooks", "delegate_impl.py"
    )
    spec = importlib.util.spec_from_file_location("delegate_impl", os.path.normpath(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HOOK = load_hook()


# {
#   責務: [
#     write_transcript: Agent 呼び出しを並べた JSONL の transcript を一時フォルダに書く
#   ]
#   処理: [
#     1: haiku の呼び出しを指定数だけ行に書く
#     2: sonnet の呼び出しを指定数だけ行に書く
#     3: 解析できない行を1つ混ぜる
#   ]
#   引数: [
#     folder: 書き込み先の一時フォルダ
#     haiku: haiku の呼び出し数
#     sonnet: sonnet の呼び出し数
#   ]
#   戻り値: [
#     path: 作成した transcript のパス
#   ]
# }
def write_transcript(folder, haiku, sonnet):
    path = os.path.join(folder, "transcript.jsonl")
    lines = ["not json {"]
    number = 0
    for model, count in (("haiku", haiku), ("sonnet", sonnet)):
        for _ in range(count):
            number += 1
            block = {
                "type": "tool_use",
                "id": f"toolu_{number:04d}",
                "name": "Agent",
                "input": {"subagent_type": "implementer", "model": model},
            }
            lines.append(json.dumps({"type": "assistant", "message": {"content": [block]}}))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# {
#   責務: [
#     AgentRatioGuardTest: sonnet の割合上限と、失敗時に拒否すること（fail closed）を確かめる
#   ]
#   フィールド: [
#     folder: テストごとに作る一時フォルダのパス
#     _tmp: 一時フォルダの管理オブジェクト（tearDown で後始末する）
#   ]
# }
class AgentRatioGuardTest(unittest.TestCase):
    """sonnet の割合上限と、失敗時に拒否すること（fail closed）を確かめる。"""

    # {
    #   責務: [
    #     setUp: テストごとに一時フォルダを用意する
    #   ]
    #   処理: [
    #     1: 一時フォルダを作る
    #     2: folder にそのパスを保持する
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name

    # {
    #   責務: [
    #     tearDown: テストごとの一時フォルダを削除する
    #   ]
    #   処理: [
    #     1: 一時フォルダを片付ける
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    #   責務: [
    #     sonnet_data: transcript_path を含むフックの入力を組み立てる
    #   ]
    #   処理: [
    #     1: 空の入力を作る
    #     2: transcript が None でなければ transcript_path を入れる
    #   ]
    #   引数: [
    #     transcript: transcript のパス。None なら入れない
    #   ]
    #   戻り値: [
    #     data: フックに渡す入力
    #   ]
    # }
    def sonnet_data(self, transcript):
        data = {}
        if transcript is not None:
            data["transcript_path"] = transcript
        return data

    # {
    #   責務: [
    #     test_haiku_is_always_allowed: haiku は割合の制限を受けず通すことを確かめる
    #   ]
    #   処理: [
    #     1: transcript が無い haiku の呼び出しを判定する
    #     2: 拒否理由が None であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_haiku_is_always_allowed(self):
        # haiku は割合の制限を受けず、transcript が無くても通す
        tool_input = {"subagent_type": "implementer", "model": "haiku"}
        self.assertIsNone(HOOK.check_agent({}, tool_input))

    # {
    #   責務: [
    #     test_first_sonnet_denied_with_empty_transcript: 空の transcript では最初の sonnet を拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 0件の transcript を書く
    #     2: sonnet の呼び出しを判定する
    #     3: 拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_first_sonnet_denied_with_empty_transcript(self):
        # total 0 のとき (0+1)*100 <= 3*(0+1) は成り立たないので、最初の sonnet は拒否する
        path = write_transcript(self.folder, 0, 0)
        reason = HOOK.check_agent(self.sonnet_data(path), {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_sonnet_denied_after_one_in_forty_one: 40 haiku と 1 sonnet の後の sonnet を拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 40 haiku と 1 sonnet の transcript を書く
    #     2: sonnet の呼び出しを判定する
    #     3: 拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_sonnet_denied_after_one_in_forty_one(self):
        # 40 haiku + 1 sonnet: (1+1)*100=200 <= 3*(41+1)=126 は偽なので拒否
        path = write_transcript(self.folder, 40, 1)
        reason = HOOK.check_agent(self.sonnet_data(path), {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_sonnet_boundary_100_haiku_2_sonnet: 境界の 100 haiku と 2 sonnet で sonnet を通すことを確かめる
    #   ]
    #   処理: [
    #     1: 100 haiku と 2 sonnet の transcript を書く
    #     2: sonnet の呼び出しを判定する
    #     3: 拒否理由が None であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_sonnet_boundary_100_haiku_2_sonnet(self):
        # 100 haiku + 2 sonnet: (2+1)*100=300 <= 3*(102+1)=309 は真なので通す
        path = write_transcript(self.folder, 100, 2)
        self.assertIsNone(HOOK.check_agent(self.sonnet_data(path), {"model": "sonnet"}))

    # {
    #   責務: [
    #     test_sonnet_denied_at_100_haiku_3_sonnet: 境界を超える 100 haiku と 3 sonnet で sonnet を拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 100 haiku と 3 sonnet の transcript を書く
    #     2: sonnet の呼び出しを判定する
    #     3: 拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_sonnet_denied_at_100_haiku_3_sonnet(self):
        # 100 haiku + 3 sonnet: (3+1)*100=400 <= 3*(103+1)=312 は偽なので拒否
        path = write_transcript(self.folder, 100, 3)
        reason = HOOK.check_agent(self.sonnet_data(path), {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_subagent_type_implementer_sonnet_is_also_limited: subagent_type 指定の sonnet も同じ上限で拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 40 haiku と 1 sonnet の transcript を書く
    #     2: subagent_type が implementer-sonnet の呼び出しを判定する
    #     3: 拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_subagent_type_implementer_sonnet_is_also_limited(self):
        # subagent_type が implementer-sonnet でも sonnet として同じ上限を使う
        path = write_transcript(self.folder, 40, 1)
        tool_input = {"subagent_type": "implementer-sonnet"}
        reason = HOOK.check_agent(self.sonnet_data(path), tool_input)
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_full_sonnet_model_id_denied_with_zero_calls: 完全なモデルID の sonnet を 0件の transcript で拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 0件の transcript を書く
    #     2: model が claude-sonnet-5-5 の呼び出しを判定する
    #     3: 拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_full_sonnet_model_id_denied_with_zero_calls(self):
        # 完全なモデルID でも sonnet として扱い、最初の呼び出しは拒否する
        path = write_transcript(self.folder, 0, 0)
        reason = HOOK.check_agent(self.sonnet_data(path), {"model": "claude-sonnet-5-5"})
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_full_haiku_model_id_allowed_with_zero_calls: 完全なモデルID の haiku を 0件の transcript で許可することを確かめる
    #   ]
    #   処理: [
    #     1: 0件の transcript を書く
    #     2: model が claude-haiku-5-5 の呼び出しを判定する
    #     3: 拒否理由が None であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_full_haiku_model_id_allowed_with_zero_calls(self):
        # haiku の完全なモデルID は割合の制限を受けず通す
        path = write_transcript(self.folder, 0, 0)
        reason = HOOK.check_agent(self.sonnet_data(path), {"model": "claude-haiku-5-5"})
        self.assertIsNone(reason)

    # {
    #   責務: [
    #     test_sonnet_denied_when_transcript_path_missing: transcript_path が無い sonnet を拒否することを確かめる
    #   ]
    #   処理: [
    #     1: transcript_path を含まない入力で sonnet を判定する
    #     2: 拒否理由が RATIO_UNVERIFIED_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_sonnet_denied_when_transcript_path_missing(self):
        # transcript_path が無い sonnet は割合を確認できないので拒否する
        reason = HOOK.check_agent({}, {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_UNVERIFIED_REASON)

    # {
    #   責務: [
    #     test_sonnet_denied_when_transcript_unreadable: 読めない transcript の sonnet を拒否することを確かめる
    #   ]
    #   処理: [
    #     1: 存在しないパスを transcript として渡す
    #     2: sonnet を判定する
    #     3: 拒否理由が RATIO_UNVERIFIED_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_sonnet_denied_when_transcript_unreadable(self):
        # 存在しない transcript も割合を確認できないので拒否する
        missing = os.path.join(self.folder, "no-such-file.jsonl")
        reason = HOOK.check_agent(self.sonnet_data(missing), {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_UNVERIFIED_REASON)

    # {
    #   責務: [
    #     test_non_sonnet_allowed_when_transcript_missing: sonnet 以外は transcript が無くても通すことを確かめる
    #   ]
    #   処理: [
    #     1: transcript が無い haiku の呼び出しを判定する
    #     2: 拒否理由が None であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_non_sonnet_allowed_when_transcript_missing(self):
        # sonnet 以外は transcript が無くても、このガードでは拒否しない
        self.assertIsNone(HOOK.check_agent({}, {"model": "haiku"}))

    # {
    #   責務: [
    #     test_current_sonnet_already_in_transcript_is_not_counted: 判定中の sonnet を二重に数えないことを確かめる
    #   ]
    #   処理: [
    #     1: 判定中の sonnet(cur1) だけを含む transcript を書く
    #     2: 数えた結果が (0, 0) であることを確かめる
    #     3: sonnet を判定し、拒否理由が RATIO_REASON であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_current_sonnet_already_in_transcript_is_not_counted(self):
        # transcript に判定中の sonnet(cur1) だけがある場合、直前は0件として数える。
        # 0件でも (0+1)*100 <= 3*(0+1) は偽なので拒否のまま（現在の呼び出しを二重に数えない確認）
        path = os.path.join(self.folder, "current_only.jsonl")
        block = {"type": "tool_use", "id": "cur1", "name": "Agent", "input": {"model": "sonnet"}}
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"message": {"content": [block]}}) + "\n")
        data = {"transcript_path": path, "tool_use_id": "cur1"}
        self.assertEqual(HOOK.count_agent_calls(path, "cur1"), (0, 0))
        reason = HOOK.check_agent(data, {"model": "sonnet"})
        self.assertEqual(reason, HOOK.RATIO_REASON)

    # {
    #   責務: [
    #     test_current_sonnet_in_transcript_allowed_at_boundary: transcript に載った現在の sonnet を除いて境界で通すことを確かめる
    #   ]
    #   処理: [
    #     1: 100 haiku と 2 prior sonnet に、現在の sonnet(cur2) を追記する
    #     2: 数えた結果が (102, 2) であることを確かめる
    #     3: sonnet を判定し、拒否理由が None であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_current_sonnet_in_transcript_allowed_at_boundary(self):
        # 100 haiku + 2 prior sonnet と、transcript に既に載った現在の sonnet(cur2) を並べる。
        # 現在の呼び出しを除くと 総数102・sonnet 2: (2+1)*100=300 <= 3*(102+1)=309 は真なので通す
        path = write_transcript(self.folder, 100, 2)
        block = {"type": "tool_use", "id": "cur2", "name": "Agent", "input": {"model": "sonnet"}}
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"message": {"content": [block]}}) + "\n")
        data = {"transcript_path": path, "tool_use_id": "cur2"}
        self.assertEqual(HOOK.count_agent_calls(path, "cur2"), (102, 2))
        self.assertIsNone(HOOK.check_agent(data, {"model": "sonnet"}))

    # {
    #   責務: [
    #     test_duplicate_tool_use_ids_are_counted_once: 同じ id の tool_use を1回として数えることを確かめる
    #   ]
    #   処理: [
    #     1: 同じ tool_use を3行書いた transcript を作る
    #     2: 数えた結果が (1, 0) であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [
    #     none: なし
    #   ]
    # }
    def test_duplicate_tool_use_ids_are_counted_once(self):
        # 同じ id の tool_use が複数行にあっても1回として数える
        path = os.path.join(self.folder, "dup.jsonl")
        block = {"type": "tool_use", "id": "toolu_x", "name": "Agent", "input": {"model": "haiku"}}
        line = json.dumps({"message": {"content": [block]}})
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join([line, line, line]) + "\n")
        total, sonnet = HOOK.count_agent_calls(path)
        self.assertEqual((total, sonnet), (1, 0))


if __name__ == "__main__":
    unittest.main()
