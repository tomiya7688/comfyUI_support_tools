from pathlib import Path
import sys
import tempfile
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

from diff_context import DiffContext  # noqa: E402
import task_packet  # noqa: E402
from select_task import Issue  # noqa: E402


# {
# 責務: [ TaskPacketTests: タスクパケットの作成で、本文と差分の圧縮、Issue 用ディレクトリの作成を検証する ]
# フィールド: [ ]
# }
class TaskPacketTests(unittest.TestCase):
    # {
    # 責務: [ issue: テスト用の Issue 本文を組み立てる ]
    # 処理: [ 1: 本文から Issue 情報を組み立てる, 2: Issue 情報を返す ]
    # 引数: [ body: Issue 本文 ]
    # 戻り値: [ issue: 組み立てた Issue 情報 ]
    # }
    def issue(self, body: str) -> Issue:
        return Issue(44, "[P0] Example task", body, "https://example.invalid/44")

    # {
    # 責務: [ test_sections_and_diff_are_compacted: セクションと差分が圧縮されて記録されることを確認する ]
    # 処理: [ 1: 長い本文と差分を用意する, 2: パケットを作成する, 3: 圧縮されていることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_sections_and_diff_are_compacted(self):
        issue = self.issue(
            "## 目的\nReduce context.\n\n"
            "## 必須要件\n- create packet\n- keep it small\n\n"
            "## 完了条件\n- packet is written\n"
        )
        diff = DiffContext(
            ["tools/context/task_packet.py"],
            ["build_packet"],
            ["@@ def build_packet", "+    compact_patch: list[str]"],
        )
        packet = task_packet.build_packet(issue, diff)
        self.assertEqual(packet.goal, ["Reduce context."])
        self.assertEqual(packet.required, ["create packet", "keep it small"])
        self.assertEqual(packet.acceptance, ["packet is written"])
        self.assertEqual(packet.changed_files, ["tools/context/task_packet.py"])
        self.assertEqual(packet.changed_symbols, ["build_packet"])
        self.assertEqual(len(packet.compact_patch), 2)

    # {
    # 責務: [ test_write_packet_creates_issue_directory: パケットの書き出しで Issue 用ディレクトリが作られることを確認する ]
    # 処理: [ 1: 書き出し先を用意する, 2: パケットを書き出す, 3: ディレクトリが作られることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_write_packet_creates_issue_directory(self):
        packet = task_packet.build_packet(self.issue("## 目的\nTest."))
        with tempfile.TemporaryDirectory() as temp_dir:
            path = task_packet.write_packet(packet, Path(temp_dir))
            self.assertEqual(path.name, "task.json")
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
