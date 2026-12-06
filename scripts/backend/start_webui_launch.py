"""ローカル画像生成backendの起動引数と起動コマンドをTkinter非依存で組み立てる。"""

from __future__ import annotations

from comfyui_support_tools.shared.contracts.start_webui_settings import StartWebUISettings


# {
#   責務: [parse_launch_args: 起動設定の入力文字列を起動引数の値へ変換する]
#   処理: [1: フラグを空白で分割する, 2: CPU数を整数にする, 3: RAM上限を空なら無し・それ以外は小数にする, 4: 待機秒を小数にする]
#   引数: [settings: 起動設定]
#   戻り値: [tuple: (フラグlist, CPU数, RAM上限GBまたはNone, 低優先度, 通常停止待機秒, 強制終了待機秒)]
#   エラー: [ValueError: 数値として解釈できない入力がある場合]
# }
def parse_launch_args(settings: StartWebUISettings) -> tuple:
    flags = settings.flags.strip().split() if settings.flags.strip() else []
    return (
        flags,
        int(settings.cpu),
        float(settings.ram) if settings.ram.strip() else None,
        bool(settings.low_priority),
        float(settings.soft_stop),
        float(settings.hard_kill),
    )


# {
#   責務: [build_launch_command: Python実行ファイル・起動スクリプト・フラグから起動コマンドを組み立てる]
#   処理: [実行ファイル、起動スクリプト、フラグの順に並べる]
#   引数: [python_path: 仮想環境のPythonパス, launch_script: 起動スクリプトのパス, flags: 起動フラグlist]
#   戻り値: [list[str]: 起動コマンドの引数列]
# }
def build_launch_command(python_path: str, launch_script: str, flags: list[str]) -> list[str]:
    return [python_path, launch_script, *flags]
