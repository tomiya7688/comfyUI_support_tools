from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path, PurePosixPath

# Context Optimizer の共通設定。
# 生成物はすべてリポジトリ直下の .codex/ 配下に限定し、Git 管理外にする。
# 外部送信はしない（ローカルのファイル読込と生成のみ）。

CODEX_DIR_NAME = ".codex"
CONFIG_FILE_NAME = "context_config.json"


# {
#   責務: [ContextConfig: Context Optimizer の各最適化ON/OFFと上限値を保持する]
#   フィールド: [task_packet/repo_map/diff_context/select_task: bool, max_patch_lines: int]
# }
@dataclass(frozen=True)
class ContextConfig:
    # 各最適化の ON/OFF。既定はすべて ON（Issue #43 の完了条件: 設定で ON/OFF できる）。
    task_packet: bool = True
    repo_map: bool = True
    diff_context: bool = True
    select_task: bool = True
    max_patch_lines: int = 80


# {
#   責務: [load_config: .codex/context_config.json から設定を読み、既定値で補う]
#   処理: [1: 設定ファイルの有無を確認する, 2: 未存在なら既定値を返す, 3: JSONを読み既知のキーだけ反映する, 4: 型と範囲を検証する]
#   引数: [root: リポジトリのルートPath]
#   戻り値: [config: 検証済みのContextConfig]
#   エラー: [ValueError: JSONが不正、未知のキー、型または範囲が不正]
#   副作用: [ファイルを読むだけで書き込まない]
# }
def load_config(root: Path) -> ContextConfig:
    path = root / CODEX_DIR_NAME / CONFIG_FILE_NAME
    try:
        if not path.exists():
            return ContextConfig()
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"設定ファイルを読めません: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"設定ファイルはJSONオブジェクトである必要があります: {path}")
    known = {item.name for item in fields(ContextConfig)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"未知の設定キーがあります: {', '.join(unknown)}")
    defaults = asdict(ContextConfig())
    merged: dict[str, object] = {}
    for key, default in defaults.items():
        value = data.get(key, default)
        if isinstance(default, bool):
            if not isinstance(value, bool):
                raise ValueError(f"{key} は true/false で指定してください")
        elif not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{key} は1以上の整数で指定してください")
        merged[key] = value
    return ContextConfig(**merged)


# {
#   責務: [resolve_output_path: 生成物の出力先を .codex/ 配下の安全なパスに限定する]
#   処理: [1: 相対パスとして検証する, 2: 絶対パスと .. を拒否する, 3: .codex/ 配下のPathを組み立てる, 4: 実パスへ解決し .codex/ の実パス配下であることを確認する]
#   引数: [root: リポジトリのルートPath, relative: .codex/ からの相対パス文字列]
#   戻り値: [path: .codex/ 配下の絶対Path（シンボリックリンク・ジャンクションを含まない解決前のPath）]
#   エラー: [ValueError: 空・絶対パス・バックスラッシュ・.. を含むパス、または実パスが .codex/ の外へ出る場合]
#   副作用: [なし（ディレクトリは作らない）]
# }
def resolve_output_path(root: Path, relative: str) -> Path:
    if not relative or "\\" in relative or ":" in relative:
        raise ValueError(f"出力パスが不正です: {relative!r}")
    posix = PurePosixPath(relative)
    if posix.is_absolute() or ".." in posix.parts or relative.startswith("/"):
        raise ValueError(f"出力先は .codex/ 配下の相対パスにしてください: {relative!r}")
    codex_dir = root / CODEX_DIR_NAME
    path = codex_dir / Path(*posix.parts)
    # 実パス比較の基準。.codex 自体がリンクでルート外を指す場合も拒否するため、ルート直下の .codex の実パスと比べる。
    expected_codex = root.resolve() / CODEX_DIR_NAME
    if codex_dir.resolve() != expected_codex:
        raise ValueError(f".codex がリポジトリ外へのリンクになっています: {codex_dir}")
    # 中間のリンクやジャンクションも解決した実パスで、.codex 配下かを判定する。
    if not path.resolve().is_relative_to(expected_codex):
        raise ValueError(f"出力先がリンク経由で .codex/ の外に出ています: {relative!r}")
    return path


# {
#   責務: [main: 有効な Context Optimizer 設定を表示する]
#   処理: [1: 引数を解析する, 2: 設定を読む, 3: JSONで標準出力へ表示する]
#   引数: [argv: コマンドライン引数の配列、省略時は sys.argv]
#   戻り値: [exit_code: 成功0、設定不正1]
#   副作用: [標準出力へ表示する]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Context Optimizer の有効な設定を表示します。")
    parser.add_argument("--root", default=".", help="リポジトリのルート")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        config = load_config(Path(args.root).resolve())
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(config), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
