"""Move known third-party applications under external/ without moving their data roots."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


APP_NAMES = (
    "ComfyUI",
    "stable-diffusion-webui",
    "pixai_tagger",
    "taggui",
    "wd14-tagger-standalone",
    "CLIP",
)
PRESERVED_CHILDREN = {
    "ComfyUI": ("models", "output"),
    "stable-diffusion-webui": ("models", "outputs"),
}
PATH_KEYS = ("a1111_dir", "comfyui_dir", "pixai_tagger_dir", "taggui_dir")


# {
# 責務: [ MigrationError: データを失う恐れがあり移行を続けられない状態を表す例外 ]
# フィールド: []
# }
class MigrationError(RuntimeError):
    """Raised when the migration cannot proceed without risking user data."""


# {
# 責務: [ MigrationPlan: 移動・リンク作成・設定更新の予定を保持する ]
# フィールド: [ moves: (移動元, 移動先)のlist, links: (外部側のリンクpath, 元の場所のpath)のlist, app_roots: (元のアプリdirectory, 移動先)のlist, config_path: paths.jsonのpath（無ければNone）, config: 参照を書き替えた設定（無ければNone） ]
# }
@dataclass
class MigrationPlan:
    moves: list[tuple[Path, Path]]
    links: list[tuple[Path, Path]]
    app_roots: list[tuple[Path, Path]]
    config_path: Path | None
    config: dict | None


# {
# 責務: [ _is_reparse_point: pathがWindowsのreparse point（junction等）か判定する ]
# 処理: [ 1: lstatの属性を読む, 2: FILE_ATTRIBUTE_REPARSE_POINTの有無を返す ]
# 引数: [ path: 判定するpath ]
# 戻り値: [ result: reparse pointならtrue ]
# }
def _is_reparse_point(path: Path) -> bool:
    attributes = getattr(path.lstat(), "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


# {
# 責務: [ _same_or_child: 設定値のpathが移動元directoryまたはその配下か判定する ]
# 処理: [ 1: ~を展開し、相対pathならrootを基準にする, 2: 両方を解決する, 3: 配下かどうかを判定する ]
# 引数: [ path_text: 設定値のpath, source: 移動元directory, root: repository root ]
# 戻り値: [ result: 同じか配下ならtrue ]
# エラー: [ OSError・ValueError: 判定できない場合はfalseを返す ]
# }
def _same_or_child(path_text: str, source: Path, root: Path) -> bool:
    candidate = Path(path_text).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        candidate.resolve(strict=False).relative_to(source.resolve(strict=False))
        return True
    except (OSError, ValueError):
        return False


# {
# 責務: [ _remap_path: 移動元配下のpathを移動先のpathへ写し替える ]
# 処理: [ 1: ~を展開し、相対pathならrootを基準にする, 2: 移動元からの相対pathを求める, 3: 移動先と連結して文字列で返す ]
# 引数: [ path_text: 設定値のpath, source: 移動元directory, destination: 移動先directory, root: repository root ]
# 戻り値: [ path: 移動後のpath文字列 ]
# }
def _remap_path(path_text: str, source: Path, destination: Path, root: Path) -> str:
    candidate = Path(path_text).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    relative = candidate.resolve(strict=False).relative_to(source.resolve(strict=False))
    return str(destination / relative)


# {
# 責務: [ _config_path: 既存のpaths.jsonの場所を返す ]
# 処理: [ 1: 2つの候補を順に確認する, 2: 最初に存在するfileを返す ]
# 引数: [ root: repository root ]
# 戻り値: [ path: paths.jsonのpath、無ければNone ]
# }
def _config_path(root: Path) -> Path | None:
    candidates = (
        root / "user_data" / "input" / "config" / "common" / "paths.json",
        root / "user_data" / "paths.json",
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


# {
# 責務: [ _load_and_remap_config: paths.jsonを読み、移動先を指す設定を返す ]
# 処理: [ 1: 設定fileの有無を確認する, 2: JSONとして読む, 3: objectか確認する, 4: PATH_KEYSの値を移動先へ写す, 5: 設定fileとその内容を返す ]
# 引数: [ root: repository root, app_roots: (移動元, 移動先)のlist ]
# 戻り値: [ result: (設定pathまたはNone, 設定辞書またはNone)のtuple ]
# エラー: [ MigrationError: 読めない、またはobjectではない（何も変更しない） ]
# }
def _load_and_remap_config(root: Path, app_roots: list[tuple[Path, Path]]) -> tuple[Path | None, dict | None]:
    config_path = _config_path(root)
    if config_path is None:
        return None, None
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MigrationError(f"設定JSONを読み込めません。何も変更していません: {config_path}: {exc}") from exc
    if not isinstance(config, dict):
        raise MigrationError(f"設定JSONの形式がオブジェクトではありません: {config_path}")
    for key in PATH_KEYS:
        value = config.get(key)
        if not isinstance(value, str):
            continue
        for source, destination in app_roots:
            if _same_or_child(value, source, root):
                config[key] = _remap_path(value, source, destination, root)
                break
    return config_path, config


# {
# 責務: [ build_plan: 既知の外部アプリの移動計画を作る ]
# 処理: [ 1: APP_NAMESを順に確認する, 2: 通常directoryか確認する（reparse pointは拒否）, 3: 移動先が既にあれば拒否する, 4: 子をfile移動かデータ参照linkかに振り分ける, 5: リンク先の既存を確認する, 6: 設定を書き替えた計画を返す ]
# 引数: [ root: repository root ]
# 戻り値: [ plan: MigrationPlan ]
# エラー: [ MigrationError: 移動元が通常directoryでない、または移動先・リンク先が既に存在する ]
# 補足: [ ファイルは変更しない（計画のみ） ]
# }
def build_plan(root: Path) -> MigrationPlan:
    root = root.resolve()
    external = root / "external"
    moves: list[tuple[Path, Path]] = []
    links: list[tuple[Path, Path]] = []
    app_roots: list[tuple[Path, Path]] = []
    for name in APP_NAMES:
        source = root / name
        if not source.exists():
            continue
        if not source.is_dir() or _is_reparse_point(source):
            raise MigrationError(f"移動対象が通常のフォルダではありません: {source}")
        destination = external / name
        if destination.exists():
            raise MigrationError(f"移動先が既に存在します。何も変更していません: {destination}")
        app_roots.append((source, destination))
        preserved = {child.casefold() for child in PRESERVED_CHILDREN.get(name, ())}
        for child in source.iterdir():
            if child.name.casefold() in preserved:
                links.append((destination / child.name, child))
            else:
                moves.append((child, destination / child.name))

    for link, _target in links:
        if link.exists() or link.is_symlink():
            raise MigrationError(f"データ参照先が既に存在します。何も変更していません: {link}")
    config_path, config = _load_and_remap_config(root, app_roots)
    return MigrationPlan(moves, links, app_roots, config_path, config)


# {
# 責務: [ _create_directory_link: directory linkを作る ]
# 処理: [ 1: Windowsではcmd.exeのmklink /Jでjunctionを作る, 2: 失敗したらOSErrorにする, 3: それ以外ではsymlinkを作る ]
# 引数: [ link: 作るlink path, target: リンク先directory ]
# 戻り値: []
# エラー: [ OSError: junction作成に失敗 ]
# 副作用: [ link pathを作成する, Windowsではcmd.exeを起動する ]
# }
def _create_directory_link(link: Path, target: Path) -> None:
    if os.name == "nt":
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise OSError(result.stderr.strip() or result.stdout.strip() or "junction作成に失敗しました")
    else:
        os.symlink(target, link, target_is_directory=True)


# {
# 責務: [ _remove_directory_link: directory link（symlinkまたはreparse point）だけを削除する ]
# 処理: [ 1: symlinkまたはreparse pointか確認する, 2: directoryならrmdir、それ以外はunlinkする ]
# 引数: [ link: 削除するlink path ]
# 戻り値: []
# 副作用: [ linkを削除する（参照先の実体は削除しない） ]
# }
def _remove_directory_link(link: Path) -> None:
    if link.is_symlink() or _is_reparse_point(link):
        if link.is_dir():
            link.rmdir()
        else:
            link.unlink()


# {
# 責務: [ _write_config_atomically: 設定JSONを一時fileから置き換えて書く ]
# 処理: [ 1: 同じdirectoryに一時fileを作る, 2: JSONをUTF-8で書く, 3: os.replaceで置き換える, 4: 一時fileを削除する ]
# 引数: [ path: 置き換える設定file, config: 書き込む設定辞書 ]
# 戻り値: []
# エラー: [ OSError: 書き込みまたは置換に失敗 ]
# 副作用: [ paths.jsonを置換する, 一時fileを作成・削除する ]
# }
def _write_config_atomically(path: Path, config: dict) -> None:
    handle, temporary_name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as output:
            json.dump(config, output, ensure_ascii=False, indent=2)
            output.write("\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# {
# 責務: [ _safe_print: 表示できない文字を置換して出力する ]
# 処理: [ 1: 出力先を決める, 2: 通常どおり出力する, 3: UnicodeEncodeErrorならbackslash置換して出力する ]
# 引数: [ message: 表示する文字列, stream: 出力先（Noneなら標準出力） ]
# 戻り値: []
# 副作用: [ 出力先へ表示する ]
# }
def _safe_print(message: str, stream=None) -> None:
    stream = stream or sys.stdout
    try:
        print(message, file=stream)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        safe_message = message.encode(encoding, errors="backslashreplace").decode(encoding)
        print(safe_message, file=stream)


# {
# 責務: [ _apply_plan: 移動計画を実行し、失敗時は可能な範囲で元へ戻す ]
# 処理: [ 1: 外部アプリ用directoryを作る, 2: fileを移動する, 3: データ参照linkを作る, 4: 空になった元directoryを削除する, 5: 設定を置き換える, 6: 失敗時は逆順に巻き戻す, 7: 巻き戻し結果を含むMigrationErrorを送出する ]
# 引数: [ plan: MigrationPlan ]
# 戻り値: []
# エラー: [ MigrationError: 処理に失敗（自動復旧できなかった項目を含む） ]
# 副作用: [ directory・file・linkの作成、移動、削除を行う, paths.jsonを書き換える ]
# }
def _apply_plan(plan: MigrationPlan) -> None:
    moved: list[tuple[Path, Path]] = []
    created_links: list[Path] = []
    try:
        for _source, app_root in plan.app_roots:
            app_root.mkdir(parents=True, exist_ok=False)
        for source, destination in plan.moves:
            shutil.move(str(source), str(destination))
            moved.append((source, destination))
        for link, target in plan.links:
            _create_directory_link(link, target)
            created_links.append(link)
        for source, _destination in plan.app_roots:
            if source.exists() and not any(source.iterdir()):
                source.rmdir()
        if plan.config_path is not None and plan.config is not None:
            _write_config_atomically(plan.config_path, plan.config)
    except Exception as exc:
        rollback_errors = []
        for link in reversed(created_links):
            try:
                _remove_directory_link(link)
            except OSError as rollback_exc:
                rollback_errors.append(f"リンク {link}: {rollback_exc}")
        for source, destination in reversed(moved):
            try:
                source.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(destination), str(source))
            except OSError as rollback_exc:
                rollback_errors.append(f"{destination} -> {source}: {rollback_exc}")
        for _source, app_root in reversed(plan.app_roots):
            try:
                if app_root.exists() and not any(app_root.iterdir()):
                    app_root.rmdir()
            except OSError as rollback_exc:
                rollback_errors.append(f"空フォルダ {app_root}: {rollback_exc}")
        details = f"処理に失敗したため可能な範囲で元へ戻しました: {exc}"
        if rollback_errors:
            details += "。自動復旧できなかったもの: " + "; ".join(rollback_errors)
        raise MigrationError(details) from exc


# {
# 責務: [ migrate: 外部アプリ移行の計画を表示し、指定時だけ実行する ]
# 処理: [ 1: build_planで計画を作る, 2: 移動・リンク・設定更新を表示する, 3: applyがFalseなら計画を返す, 4: applyならapply_planで実行する ]
# 引数: [ root: repository root, apply: 実行するならtrue（既定false） ]
# 戻り値: [ plan: MigrationPlan ]
# エラー: [ MigrationError: 計画または実行に失敗 ]
# 副作用: [ 標準出力へ表示する, applyの時はfileとlinkを変更する ]
# }
def migrate(root: Path, apply: bool = False) -> MigrationPlan:
    plan = build_plan(root)
    for source, destination in plan.app_roots:
        _safe_print(f"外部アプリ: {source} -> {destination}")
    for link, target in plan.links:
        _safe_print(f"データは元の場所に保持: {link} => {target}")
    if plan.config_path is not None:
        _safe_print(f"設定参照を更新: {plan.config_path}")
    if not apply:
        _safe_print("確認のみです。実際に移動するには --apply を指定してください。")
        return plan
    _apply_plan(plan)
    return plan


# {
# 責務: [ main: 外部アプリ移行CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: migrateを呼ぶ, 3: MigrationErrorを標準エラーへ出す, 4: 終了codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]）, --root: repository root（既定は上位2階層）, --apply: 指定時だけ実際に移動する（無指定は確認のみ） ]
# 戻り値: [ code: 0は成功、1はMigrationError ]
# 副作用: [ 標準出力・標準エラーへ表示する, --apply指定時はfileとlinkを変更する ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="既知の外部アプリだけを external/ へ移します")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--apply", action="store_true", help="事前確認後にフォルダと paths.json を更新する")
    args = parser.parse_args(argv)
    try:
        migrate(args.root, apply=args.apply)
    except MigrationError as exc:
        _safe_print(f"エラー: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
