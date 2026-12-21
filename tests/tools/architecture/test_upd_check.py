from pathlib import Path
import sys
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import upd_check  # noqa: E402


# {
# 責務: [ UpdCheckTests: UPD 検査で、標準構成の合格と層をまたぐ依存や Commander の違反の検出を検証する ]
# フィールド: [ ]
# }
class UpdCheckTests(unittest.TestCase):
    # {
    # 責務: [ test_clean_repository_scaffold_has_no_findings: 標準構成の雛形に指摘が無いことを確認する ]
    # 処理: [ 1: 標準構成の雛形を用意する, 2: 検査を実行する, 3: 指摘が無いことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_clean_repository_scaffold_has_no_findings(self):
        root = Path(__file__).parents[3]
        self.assertEqual(upd_check.scan_repository(root), [])

    # {
    # 責務: [test_allows_plain_ui_to_process_dependency: Commander/Messengerなしの普通のUPDでUI->Processを許可する]
    # 処理: [1: roleなしUI moduleからroleなしProcess moduleをimportする, 2: findingがないことを確認する]
    # 引数: [self: test instance]
    # 戻り値: []
    # }
    def test_allows_plain_ui_to_process_dependency(self):
        path = "src/comfyui_support_tools/applications/main/ui/view.py"
        source = (
            "from comfyui_support_tools.applications.main.process.service import run\n"
        )
        self.assertEqual(upd_check.scan_source(path, source), [])

    # {
    # 責務: [test_allows_plain_process_to_data_dependency: Commander/Messengerなしの普通のUPDでProcess->Dataを許可する]
    # 処理: [1: roleなしProcess moduleからroleなしData moduleをimportする, 2: findingがないことを確認する]
    # 引数: [self: test instance]
    # 戻り値: []
    # }
    def test_allows_plain_process_to_data_dependency(self):
        path = "src/comfyui_support_tools/applications/main/process/service.py"
        source = (
            "from comfyui_support_tools.applications.main.data.store import load\n"
        )
        self.assertEqual(upd_check.scan_source(path, source), [])

    # {
    # 責務: [test_plain_upd_still_rejects_reverse_dependency: 普通のUPDでもData->Process逆依存を拒否する]
    # 処理: [1: roleなしData moduleからProcess moduleをimportする, 2: UPD101を確認する]
    # 引数: [self: test instance]
    # 戻り値: []
    # }
    def test_plain_upd_still_rejects_reverse_dependency(self):
        path = "src/comfyui_support_tools/applications/main/data/store.py"
        source = (
            "from comfyui_support_tools.applications.main.process.service import run\n"
        )
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertIn("UPD101", rules)

    # {
    # 責務: [ test_detects_ui_to_data_direct_dependency: UI からデータ層への直接の依存が検出されることを確認する ]
    # 処理: [ 1: UI からデータ層への依存を含む構成を用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_ui_to_data_direct_dependency(self):
        path = "src/comfyui_support_tools/applications/main/ui/processing/view.py"
        source = (
            "from comfyui_support_tools.applications.main.data.processing.store import load\n"
            "def render(): return load()\n"
        )
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertIn("UPD101", rules)

    # {
    # 責務: [ test_detects_cross_application_internal_dependency: アプリをまたぐ内部への依存が検出されることを確認する ]
    # 処理: [ 1: 別アプリの内部を参照する構成を用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_cross_application_internal_dependency(self):
        path = "src/comfyui_support_tools/applications/main/process/processing/job.py"
        source = (
            "from comfyui_support_tools.applications.tagger.process.processing.engine import run\n"
        )
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertIn("UPD102", rules)

    # {
    # 責務: [ test_allows_adjacent_messenger_to_commander_boundary: 隣接する Messenger から Commander への境界の依存が許可されることを確認する ]
    # 処理: [ 1: 許可される依存の構成を用意する, 2: 検査を実行する, 3: 違反にならないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_allows_adjacent_messenger_to_commander_boundary(self):
        path = "src/comfyui_support_tools/applications/main/ui/messenger/process.py"
        source = (
            "from comfyui_support_tools.applications.main.process.commander.bootstrap import BootstrapCommander\n"
        )
        self.assertEqual(upd_check.scan_source(path, source), [])

    # {
    # 責務: [ test_detects_direct_work_in_commander: Commander の中で直接の処理が行われていることが検出されることを確認する ]
    # 処理: [ 1: Commander に処理を含む構成を用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_direct_work_in_commander(self):
        path = "src/comfyui_support_tools/applications/main/data/commander/config.py"
        source = "def run(path):\n    return open(path).read()\n"
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertIn("UPD203", rules)

    # {
    # 責務: [test_allows_loop_in_process_processing: workflow loopをProcess Processingでは許可する]
    # 処理: [1: Process Processingにstep loopを定義する, 2: UPD201/202が出ないことを確認する]
    # 引数: [self: test instance]
    # 戻り値: []
    # }
    def test_allows_loop_in_process_processing(self):
        path = "src/comfyui_support_tools/applications/main/process/processing/workflow.py"
        source = (
            "def run(steps):\n"
            "    results = []\n"
            "    for step in steps:\n"
            "        results.append(step)\n"
            "    return results\n"
        )
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertNotIn("UPD201", rules)
        self.assertNotIn("UPD202", rules)

    # {
    # 責務: [ test_detects_loop_and_calculation_in_commander: Commander の中でループと計算が行われていることが検出されることを確認する ]
    # 処理: [ 1: Commander にループと計算を含む構成を用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_loop_and_calculation_in_commander(self):
        path = "src/comfyui_support_tools/applications/main/process/commander/work.py"
        source = "def run(values):\n    total = 0\n    for value in values:\n        total = total + value\n"
        rules = [item.rule for item in upd_check.scan_source(path, source)]
        self.assertIn("UPD201", rules)
        self.assertIn("UPD202", rules)


if __name__ == "__main__":
    unittest.main()
