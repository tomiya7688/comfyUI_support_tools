from __future__ import annotations

from comfyui_support_tools.applications.main_gui.ui.commander.shell_commander import ShellCommander


# {
# 責務: [ create_shell_commander: 新Main GUIのShellCommanderを作る（legacy UIは起動しない） ]
# 処理: [ 1: ShellCommanderを生成して返す ]
# 引数: [ なし ]
# 戻り値: [ commander: ShellCommander ]
# }
def create_shell_commander() -> ShellCommander:
    """Build the new Main GUI application boundary without starting legacy UI."""
    return ShellCommander()
