import unittest
from hashlib import sha256
from io import BytesIO
import ssl
from unittest.mock import patch

from tools.context import select_task
from tools.security.check_python_ca import AFFECTED_CERTIFICATES


# {
# 責務: [ SelectTaskTests: タスク選択の優先度、番号順、ロードマップ除外、受け入れ条件の圧縮を検証する ]
# フィールド: [ ]
# }
class SelectTaskTests(unittest.TestCase):
    # {
    # 責務: [ issue: テスト用の Issue 情報を組み立てる ]
    # 処理: [ 1: 番号、タイトル、本文を設定する, 2: Issue 情報を返す ]
    # 引数: [ number: Issue 番号, title: タイトル, body: 本文 ]
    # 戻り値: [ issue: 組み立てた Issue 情報 ]
    # }
    def issue(self, number: int, title: str, body: str = ""):
        return select_task.Issue(number, title, body, f"https://example.invalid/{number}")

    # {
    # 責務: [ test_p0_wins_over_lower_priority: P0 の Issue が低い優先度より先に選ばれることを確認する ]
    # 処理: [ 1: 優先度の異なる Issue を並べる, 2: 選択を実行する, 3: P0 が選ばれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_p0_wins_over_lower_priority(self):
        issues = [
            self.issue(2, "[P1] Later"),
            self.issue(8, "[P0] Important"),
        ]
        self.assertEqual(select_task.select_issue(issues).number, 8)

    # {
    # 責務: [ test_oldest_number_wins_with_same_priority: 同じ優先度なら番号の古い Issue が選ばれることを確認する ]
    # 処理: [ 1: 同じ優先度の Issue を並べる, 2: 選択を実行する, 3: 番号の古い Issue が選ばれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_oldest_number_wins_with_same_priority(self):
        issues = [
            self.issue(9, "[P0] Newer"),
            self.issue(4, "[P0] Older"),
        ]
        self.assertEqual(select_task.select_issue(issues).number, 4)

    # {
    # 責務: [ test_roadmap_is_skipped: ロードマップの Issue が選択から除外されることを確認する ]
    # 処理: [ 1: ロードマップの Issue を含める, 2: 選択を実行する, 3: 除外されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_roadmap_is_skipped(self):
        issues = [
            self.issue(1, "[P0] 開発ロードマップ / Issue索引"),
            self.issue(3, "[P1] Implement feature"),
        ]
        self.assertEqual(select_task.select_issue(issues).number, 3)

    # {
    # 責務: [ test_acceptance_is_compacted: 受け入れ条件が圧縮された形で出力されることを確認する ]
    # 処理: [ 1: 長い受け入れ条件を含む Issue を用意する, 2: 選択結果を出力する, 3: 受け入れ条件が圧縮されていることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_acceptance_is_compacted(self):
        issue = self.issue(
            5,
            "[P1] Task",
            "## 完了条件\n- alpha\n- beta\n\n## Other\n- ignored",
        )
        packet = select_task.compact_packet(issue)
        self.assertEqual(packet["acceptance"], ["alpha", "beta"])

    # {
    #   責務: [test_request_uses_managed_ca_bundle: GitHub API通信で管理対象CA bundleを使う]
    #   処理: [1: API応答を模擬する, 2: urlopenへ渡されたTLS contextを確認する]
    #   引数: [self: テストインスタンス]
    #   戻り値: []
    # }
    def test_request_uses_managed_ca_bundle(self):
        with patch(
            "tools.context.select_task.urllib.request.urlopen",
            return_value=BytesIO(b"{}"),
        ) as urlopen:
            select_task._request_json("https://api.github.com/test")

        context = urlopen.call_args.kwargs["context"]
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        fingerprints = {
            sha256(certificate).hexdigest()
            for certificate in context.get_ca_certs(binary_form=True)
        }
        self.assertTrue(fingerprints)
        self.assertFalse(fingerprints & set(AFFECTED_CERTIFICATES))


if __name__ == "__main__":
    unittest.main()
