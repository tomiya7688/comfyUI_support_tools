"""subprocess系タブ共通のCPU制限計画（論理CPU数の検証とaffinity mask算出）。

OS呼び出し（SetProcessAffinityMask など）と実際のプロセス起動は行わない純粋ロジック。
論理CPU数とOS名は呼び出し側から渡し、このモジュール内で環境を読まない。
"""

from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.contracts.cpu_limit_settings import CpuLimitSettings

# 計画の状態。実際のaffinity設定が必要なのは STATUS_APPLY だけ
STATUS_NONE = "none"  # 制限なし（空欄）
STATUS_APPLY = "apply"  # 指定コア数で制限する
STATUS_UNSUPPORTED = "unsupported"  # このOSは未対応のため制限を適用しない
STATUS_INVALID = "invalid"  # 入力が不正なため制限を適用しない

# 単一のprocessor groupで表せる上限（64ビットのaffinity maskの幅）
MAX_AFFINITY_CORES = 64
# Windowsのプラットフォーム名（os.name の値）
WINDOWS_OS_NAME = "nt"


# {
#   責務: [AffinityPlan: CPU制限の判定結果と、適用に必要な値を保持する]
#   フィールド: [
#     status: 計画の状態（none / apply / unsupported / invalid）
#     cores: 使用コア数（制限なし・無効時はNone）
#     mask: 連続した論理CPUのaffinity mask（適用しない場合はNone）
#     message: 利用者へ表示する説明
#   ]
#   処理: [なし]
#   補足: [OS呼び出しは持たない。適用段階は status が apply の時だけ mask を使う]
# }
@dataclass(frozen=True)
class AffinityPlan:
    status: str
    cores: int | None
    mask: int | None
    message: str


# {
#   責務: [parse_cpu_cores: 入力文字列を使用コア数へ変換し、範囲を検証する]
#   処理: [
#     1: 前後の空白を除き、空欄なら無制限としてNoneを返す
#     2: ASCIIの数字だけからなるか検証する
#     3: 整数へ変換する
#     4: 1以上か検証する
#     5: 論理CPU数と MAX_AFFINITY_CORES の小さい方へ丸める
#   ]
#   引数: [
#     text: 入力文字列（空欄は無制限）
#     logical_cpu_count: 利用可能な論理CPU数（1以上）
#   ]
#   戻り値: [cores: 使用コア数。無制限の場合はNone]
#   エラー: [ValueError: 整数でない、または1未満の場合]
# }
def parse_cpu_cores(text: str, logical_cpu_count: int) -> int | None:
    stripped = text.strip()
    if stripped == "":
        return None
    # 符号・小数点・全角数字・下線を通さないようASCIIの数字だけを許可する
    if not (stripped.isascii() and stripped.isdigit()):
        raise ValueError(f"CPU論理数は整数で指定してください ({text})")
    requested = int(stripped)
    if requested < 1:
        raise ValueError(f"CPU論理数は1以上で指定してください ({text})")
    return min(requested, logical_cpu_count, MAX_AFFINITY_CORES)


# {
#   責務: [build_affinity_plan: CPU制限設定から適用計画を組み立てる。OS呼び出しは行わない]
#   処理: [
#     1: 論理CPU数が1以上か検証する（呼び出し側の誤りとして例外にする）
#     2: 入力文字列を parse_cpu_cores で検証する
#     3: 不正な入力は制限を適用しない invalid の計画を返す
#     4: 空欄は制限なしの計画を返す
#     5: 非対応OSは制限を適用しない unsupported の計画を返す
#     6: コア数から連続した論理CPUのaffinity maskを作って apply の計画を返す
#   ]
#   引数: [
#     settings: CPU制限設定
#     logical_cpu_count: 利用可能な論理CPU数（1以上）
#     os_name: OS名（Windowsは "nt"）
#   ]
#   戻り値: [plan: 適用計画]
#   エラー: [ValueError: logical_cpu_count が1未満の場合（入力値ではなく呼び出し側の誤り）]
# }
def build_affinity_plan(
    settings: CpuLimitSettings, *, logical_cpu_count: int, os_name: str
) -> AffinityPlan:
    if logical_cpu_count < 1:
        raise ValueError(f"論理CPU数は1以上である必要があります ({logical_cpu_count})")
    try:
        cores = parse_cpu_cores(settings.cpu_cores, logical_cpu_count)
    except ValueError as exc:
        return AffinityPlan(STATUS_INVALID, None, None, f"CPU制限を適用しません: {exc}")
    if cores is None:
        return AffinityPlan(STATUS_NONE, None, None, "CPU制限: なし")
    if os_name != WINDOWS_OS_NAME:
        return AffinityPlan(STATUS_UNSUPPORTED, None, None, "CPU制限はこのOSでは未対応です")
    # 論理CPU 0 から cores 個を使う連続マスク
    mask = (1 << cores) - 1
    return AffinityPlan(STATUS_APPLY, cores, mask, f"CPU制限: 論理CPU 0-{cores - 1}")
