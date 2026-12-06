from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace


# {
#   責務: [StartWebUISettings: ローカル画像生成backendの起動設定をGUI非依存で表す]
#   フィールド: [cpu: 使用論理CPU数の入力文字列, ram: RAM上限GBの入力文字列（空は上限なし）, low_priority: 低優先度で起動するか, soft_stop: 通常停止待機秒の入力文字列, hard_kill: 強制終了待機秒の入力文字列, flags: 起動フラグの空白区切り文字列]
#   処理: [プリセットと相互変換し、欠けた項目は現在値を使う]
#   補足: [既定値は従来のTk変数の初期値に合わせる。backend固有の既定値はタブ側で上書きする]
# }
@dataclass(frozen=True)
class StartWebUISettings:
    cpu: str = "4"
    ram: str = ""
    low_priority: bool = True
    soft_stop: str = "4.0"
    hard_kill: str = "2.0"
    flags: str = ""

    # {
    #   責務: [from_preset: 保存済みdictから設定値を作る]
    #   処理: [1: 文字列項目は文字列・数値を文字列にして採用する, 2: 低優先度は真偽値・整数を採用する, 3: 採用しなかった項目は現在値を使う]
    #   引数: [values: 保存済みのdict, current: 現在の設定値]
    #   戻り値: [StartWebUISettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: StartWebUISettings
    ) -> StartWebUISettings:
        updates: dict[str, object] = {}
        for key in ("cpu", "ram", "soft_stop", "hard_kill", "flags"):
            value = values.get(key)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                updates[key] = str(value)
        low_priority = values.get("low_priority")
        if isinstance(low_priority, (bool, int)):
            updates["low_priority"] = bool(low_priority)
        return replace(current, **updates)

    # {
    #   責務: [to_preset: 設定値を保存用のdictへ変換する]
    #   処理: [従来の保存キーと型のままdictを作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict[str, object]: 保存用のdict]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "cpu": self.cpu,
            "ram": self.ram,
            "low_priority": self.low_priority,
            "soft_stop": self.soft_stop,
            "hard_kill": self.hard_kill,
            "flags": self.flags,
        }
