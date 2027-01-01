from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.applications.main_gui.ui.messenger.process_messenger import ProcessMessenger
from comfyui_support_tools.applications.main_gui.ui.processing.status_text_processing import format_status_text


# {
# 責務: [ 起動状態の表示までの命令を、ProcessMessengerへ依頼するCommanderです ]
# フィールド: [ _process_messenger: 起動処理の依頼先（ProcessMessenger） ]
# 処理: [ 1: 設定読込と状態の文字列化を依頼する, 2: 文字列を返す ]
# }
class ShellCommander:
    """Directs initial shell state loading and UI formatting."""

    # {
    # 責務: [ 依頼先のProcessMessengerを受け取り保持する（省略時は既定値） ]
    # 処理: [ 1: 引数が無ければProcessMessengerを作る, 2: _process_messengerへ保存する ]
    # 引数: [ process_messenger: 依頼先（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, process_messenger: ProcessMessenger | None = None):
        self._process_messenger = process_messenger or ProcessMessenger()

    # {
    # 責務: [ 設定ファイルから起動し、表示用の状態文字列を返す ]
    # 処理: [ 1: ProcessMessengerのbootstrapで状態を得る, 2: format_status_textで文字列にする ]
    # 引数: [ config_path: 設定JSONのパス ]
    # 戻り値: [ str: 表示用の状態文字列 ]
    # }
    def initialize(self, config_path: Path) -> str:
        status = self._process_messenger.bootstrap(config_path)
        return format_status_text(status)
