from __future__ import annotations

import re
from pathlib import Path


# ワイルドカード参照 __name__ の名前部分を捉える正規表現
REFERENCE_PATTERN = re.compile(r"__([^\r\n]+?)__")


# {
#   責務: [reference_key: ワイルドカード参照の名前を正規化し、照合用のキーを作る]
#   処理: [1: 区切りを/へ統一し前後の/と空白を除く, 2: 空・LORA_接頭辞・.や..を含む名前は無効とする, 3: 大小文字を無視したキーを作る]
#   引数: [value: 参照名（__と__の間の文字列）]
#   戻り値: [tuple[str, str]: (正規化名, 照合キー)。無効な場合は("", "")]
# }
def reference_key(value: str) -> tuple[str, str]:
    normalized = value.strip().replace("\\", "/").strip("/")
    if not normalized or normalized.startswith("LORA_"):
        return "", ""
    if any(part in {"", ".", ".."} for part in normalized.split("/")):
        return "", ""
    return normalized, normalized.casefold()


# {
#   責務: [build_reference_index: wildcardファイルとフォルダから照合キーと正式名の対応表を作る]
#   処理: [1: 各txtの拡張子を除いた相対名を登録する, 2: 上位フォルダ名も登録する, 3: 同じキーは最初の登録を優先する]
#   引数: [root: wildcardルートフォルダ, files: root配下のtxtファイルlist]
#   戻り値: [dict[str, str]: 照合キーから正式名への対応表]
#   補足: [ファイルの読み書きを行わず、与えられたパスだけから計算する]
# }
def build_reference_index(root: Path, files: list[Path]) -> dict[str, str]:
    index: dict[str, str] = {}
    for path in files:
        relative = path.relative_to(root).with_suffix("").as_posix()
        index.setdefault(relative.casefold(), relative)
        for parent in path.relative_to(root).parents:
            if parent == Path("."):
                continue
            directory = parent.as_posix()
            index.setdefault(directory.casefold(), directory)
    return index
