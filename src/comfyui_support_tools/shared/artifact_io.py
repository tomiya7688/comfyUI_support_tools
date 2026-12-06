"""Shared artifact output policy: conflicts, atomic commit, validation, naming.

Application固有の処理を持たず、出力先のpath・既存ファイル・一時ファイルだけを扱う。
"""

import json
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

from comfyui_support_tools.shared.contracts.artifact_contracts import (
    ArtifactRef,
    ArtifactState,
    ConflictPolicy,
)

TEMP_PREFIX = ".tmp-artifact-"
TEMP_SUFFIX = ".part"
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{n}" for n in range(1, 10)}
    | {f"LPT{n}" for n in range(1, 10)}
)
_DEFAULT_STEM = "artifact"


# {
# 責務: [ safe_stem: 任意の文字列を、Windowsでも安全に使えるファイル名の語幹にする ]
# 処理: [ 1: 使えない文字を_へ置換する, 2: 末尾の点と空白を除く, 3: 予約名なら接頭辞を付ける, 4: 長さを制限する, 5: 空なら既定名にする ]
# 引数: [ name: 元の文字列, max_length: 語幹の最大文字数 ]
# 戻り値: [ stem: 安全な語幹 ]
# 補足: [ 日本語など非ASCIIはそのまま残す ]
# }
def safe_stem(name: str, max_length: int = 120) -> str:
    stem = _INVALID_CHARS.sub("_", name).rstrip(" .")
    if stem.split(".")[0].upper() in _RESERVED_NAMES:
        stem = "_" + stem
    stem = stem[:max_length].rstrip(" .")
    return stem or _DEFAULT_STEM


# {
# 責務: [ resolve_target: 出力先に既存ファイルがある時、ConflictPolicyに従い最終的な出力先を決める ]
# 処理: [ 1: 存在しなければそのまま返す, 2: FAILなら例外, 3: SKIPならNone, 4: OVERWRITEならそのまま返す, 5: RENAME/VERSIONなら空き番号の名前を探す ]
# 引数: [ target: 希望する出力先, policy: 衝突時の方針, max_versions: 探す最大番号 ]
# 戻り値: [ final: 書き込み先、またはSKIP時はNone ]
# エラー: [ FileExistsError: FAILの時、または空き番号が尽きた時 ]
# }
def resolve_target(target: Path, policy: ConflictPolicy, max_versions: int = 999) -> Path | None:
    if not target.exists():
        return target
    if policy is ConflictPolicy.FAIL:
        raise FileExistsError(f"出力先が既に存在します: {target}")
    if policy is ConflictPolicy.SKIP:
        return None
    if policy is ConflictPolicy.OVERWRITE:
        return target
    for number in range(2, max_versions + 1):
        if policy is ConflictPolicy.RENAME:
            candidate = target.with_name(f"{target.stem} ({number}){target.suffix}")
        else:
            candidate = target.with_name(f"{target.stem}_v{number:03d}{target.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"空いている名前が見つかりません: {target}")


# {
# 責務: [ atomic_write_bytes: 一時ファイルへ書いて検証してから、完成名へ原子的に置き換える ]
# 処理: [ 1: 入力と出力先が同じならエラーにする, 2: 衝突方針で最終出力先を決める, 3: 同じフォルダに一時ファイルを作って書く, 4: fsyncしてから検証関数を呼ぶ, 5: os.replaceで完成名へ置き換える ]
# 引数: [ target: 希望する出力先, data: 書き込む内容, policy: 衝突時の方針, validate: 一時ファイルを検証する関数（省略可）, source: 入力ファイル（省略可、出力先と同一ならエラー） ]
# 戻り値: [ ref: 完成した成果物（COMPLETE）、SKIP時はNone ]
# 副作用: [ 出力先フォルダを作成する。失敗時は一時ファイルを削除し、完成名のファイルを残さない ]
# エラー: [ ValueError: 入力と出力先が同じ, FileExistsError: FAILの衝突, 検証関数の例外: 検証失敗時（一時ファイルは削除）, OSError: 書き込み失敗 ]
# }
def atomic_write_bytes(
    target: Path,
    data: bytes,
    policy: ConflictPolicy = ConflictPolicy.FAIL,
    validate: Callable[[Path], None] | None = None,
    source: Path | None = None,
) -> ArtifactRef | None:
    if source is not None and Path(source).resolve() == Path(target).resolve():
        raise ValueError(f"入力と同じ出力先への書き込みは禁止です: {target}")
    final = resolve_target(Path(target), policy)
    if final is None:
        return None
    final.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=final.parent, prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX)
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if validate is not None:
            validate(temp)
        os.replace(temp, final)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return ArtifactRef(path=final, state=ArtifactState.COMPLETE)


# {
# 責務: [ find_stale_temp_files: 異常終了で残った一時ファイルを起動時に検出する ]
# 処理: [ 1: フォルダ直下の一時ファイル名に一致するものを列挙する, 2: 見つかった一覧を返す ]
# 引数: [ directory: 検査するフォルダ ]
# 戻り値: [ stale: 残っている一時ファイルのpath一覧（削除はしない） ]
# 副作用: [ なし（削除は呼び出し側が判断する） ]
# }
def find_stale_temp_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.glob(f"{TEMP_PREFIX}*{TEMP_SUFFIX}") if path.is_file())


# {
# 責務: [ validate_json: 一時ファイルがJSONとして解析できることを確認する ]
# 処理: [ 1: ファイルを読む, 2: JSONとして解析する ]
# 引数: [ path: 検証するファイル ]
# 戻り値: []
# エラー: [ ValueError: JSONとして解析できない時 ]
# }
def validate_json(path: Path) -> None:
    try:
        json.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSONとして解析できません: {path}: {exc}") from exc


# {
# 責務: [ validate_nonempty: 一時ファイルが空でないことを確認する ]
# 処理: [ 1: サイズを調べる, 2: 0バイトなら例外にする ]
# 引数: [ path: 検証するファイル ]
# 戻り値: []
# エラー: [ ValueError: 0バイトの時 ]
# }
def validate_nonempty(path: Path) -> None:
    if path.stat().st_size == 0:
        raise ValueError(f"出力が空です: {path}")
