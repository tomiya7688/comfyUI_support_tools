from __future__ import annotations

from dataclasses import dataclass


# {
#   責務: [DocstringAuditSettings: docstring検査タブの処理設定をGUI非依存で表す]
#   フィールド: [target: 検査対象のPythonファイルまたはフォルダ, output: 出力Markdownのパス, recursive: サブフォルダも検査するか]
#   処理: [画面の入力値を保持し、検査処理へ渡す設定値の入れ物になる]
#   補足: [このタブにはプリセット保存機能がないため、プリセット変換は持たない]
# }
@dataclass(frozen=True)
class DocstringAuditSettings:
    target: str = ""
    output: str = ""
    recursive: bool = True
