from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [RandomLinePickerSettings: ランダム行抽出タブの処理設定をGUI非依存で表す]
#   フィールド: [input_file: 入力テキストのパス, output_file: 出力ファイルまたはフォルダのパス, loops: 生成回数の文字列, root_dir: ワイルドカード展開の基準フォルダ, auto_root_dir: input_fileのフォルダをroot_dirへ自動反映するか, show_each_line: 各行をログへ表示するか]
#   処理: [プリセットのキーとの相互変換を行う]
#   補足: [パスの既定値は実行環境の設定に依存するため、タブ側が既定値を渡す。ここでは空文字を既定とする]
# }
@dataclass(frozen=True)
class RandomLinePickerSettings:
    input_file: str = ""
    output_file: str = ""
    loops: str = "100000"
    root_dir: str = ""
    auto_root_dir: bool = True
    show_each_line: bool = True

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーは欠けた時に現在値を使う, 2: loopsは文字列へ, 3: 真偽値は bool へ変換する]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [RandomLinePickerSettings: 復元した設定値]
    #   補足: [旧load_presetと同じく、欠損時は現在値を使い、loopsとチェック欄は型を揃える]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: RandomLinePickerSettings
    ) -> RandomLinePickerSettings:
        return cls(
            input_file=values.get("input_file", current.input_file),
            output_file=values.get("output_file", current.output_file),
            loops=str(values.get("loops", current.loops)),
            root_dir=values.get("root_dir", current.root_dir),
            auto_root_dir=bool(values.get("auto_root_dir", current.auto_root_dir)),
            show_each_line=bool(values.get("show_each_line", current.show_each_line)),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [従来のsave_presetと同じ6キーの辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict[str, object]: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_file": self.input_file,
            "output_file": self.output_file,
            "loops": self.loops,
            "root_dir": self.root_dir,
            "auto_root_dir": self.auto_root_dir,
            "show_each_line": self.show_each_line,
        }
