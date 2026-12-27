from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# 保存プリセットのキー。既存タブ（動画再エンコード・FFmpeg修復など）が使う名前をそのまま保つ
CPU_CORES_PRESET_KEY = "cpu_cores"


# {
#   責務: [CpuLimitSettings: subprocess系タブ共通のCPU制限設定をGUI非依存で表す]
#   フィールド: [cpu_cores: 使用CPU論理数の入力文字列。空欄は無制限]
#   処理: [保存キーとの相互変換を行い、欠けた項目や型の合わない項目は現在値のまま残す]
#   補足: [数値への変換と範囲の検証は shared/cpu_limit/affinity_plan.py が行う]
# }
@dataclass(frozen=True)
class CpuLimitSettings:
    cpu_cores: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットからCPU制限設定を作る]
    #   処理: [
    #     1: cpu_coresキーの値を読む
    #     2: 値が文字列でなければ現在値を使う
    #     3: 新しい設定を返す
    #   ]
    #   引数: [
    #     values: プリセットのdict
    #     current: 現在の設定値
    #   ]
    #   戻り値: [settings: 復元したCPU制限設定]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: CpuLimitSettings
    ) -> CpuLimitSettings:
        value = values.get(CPU_CORES_PRESET_KEY, current.cpu_cores)
        return cls(cpu_cores=value if isinstance(value, str) else current.cpu_cores)

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [1: 既存のキー名 cpu_cores で辞書を作る]
    #   引数: [self: CPU制限設定]
    #   戻り値: [preset: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {CPU_CORES_PRESET_KEY: self.cpu_cores}
