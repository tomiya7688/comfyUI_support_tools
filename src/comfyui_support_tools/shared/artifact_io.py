"""Shared artifact output policy: conflicts, atomic commit, validation, naming.

Application固有の処理を持たず、出力先のpath・既存ファイル・一時ファイルだけを扱う。
"""

import json
import os
import re
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

from comfyui_support_tools.shared.contracts.artifact_contracts import (
    ArtifactRef,
    ArtifactState,
    ConflictPolicy,
)

TEMP_PREFIX = ".tmp-artifact-"
TEMP_SUFFIX = ".part"
STEM_MAX_BYTES = 120
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{n}" for n in range(1, 10)}
    | {f"LPT{n}" for n in range(1, 10)}
)
_DEFAULT_STEM = "artifact"


# {
# 責務: [ _truncate_utf8: 文字を途中で割らずに、UTF-8の最大バイト数以内へ切り詰める ]
# 処理: [ 1: 先頭から文字を足していく, 2: 次の文字で上限を超えたら止める ]
# 引数: [ text: 切り詰める文字列, max_bytes: UTF-8での最大バイト数 ]
# 戻り値: [ truncated: 上限以内の文字列 ]
# }
def _truncate_utf8(text: str, max_bytes: int) -> str:
    result = ""
    used = 0
    for char in text:
        size = len(char.encode("utf-8"))
        if used + size > max_bytes:
            break
        result += char
        used += size
    return result


# {
# 責務: [ safe_stem: 任意の文字列を、Windowsでも安全に使えるファイル名の語幹にする ]
# 処理: [ 1: 使えない文字を_へ置換する, 2: 末尾の点と空白を除く, 3: 予約名なら接頭辞を付ける, 4: UTF-8のバイト数で長さを制限する, 5: 空なら既定名にする ]
# 引数: [ name: 元の文字列, max_bytes: 語幹のUTF-8での最大バイト数（拡張子と衝突時の番号の分を残す） ]
# 戻り値: [ stem: 安全な語幹 ]
# 補足: [ 日本語など非ASCIIはそのまま残す。文字数ではなくバイト数で制限する ]
# }
def safe_stem(name: str, max_bytes: int = STEM_MAX_BYTES) -> str:
    stem = _INVALID_CHARS.sub("_", name).rstrip(" .")
    if stem.split(".")[0].upper() in _RESERVED_NAMES:
        stem = "_" + stem
    stem = _truncate_utf8(stem, max_bytes).rstrip(" .")
    return stem or _DEFAULT_STEM


# {
# 責務: [ _candidate_paths: 衝突方針に従って、試す出力先を順に返す ]
# 処理: [ 1: 希望する出力先を最初に返す, 2: RENAME/VERSIONなら番号付きの名前を順に返す, 3: 番号が尽きたら終了する ]
# 引数: [ target: 希望する出力先, policy: 衝突時の方針, max_versions: 探す最大番号 ]
# 戻り値: [ candidates: 試す出力先の列 ]
# }
def _candidate_paths(target: Path, policy: ConflictPolicy, max_versions: int) -> Iterator[Path]:
    yield target
    if policy not in (ConflictPolicy.RENAME, ConflictPolicy.VERSION):
        return
    for number in range(2, max_versions + 1):
        if policy is ConflictPolicy.RENAME:
            yield target.with_name(f"{target.stem} ({number}){target.suffix}")
        else:
            yield target.with_name(f"{target.stem}_v{number:03d}{target.suffix}")


# {
# 責務: [ resolve_target: 出力先に既存ファイルがある時、ConflictPolicyに従い最終的な出力先を決める ]
# 処理: [ 1: 存在しなければそのまま返す, 2: FAILなら例外, 3: SKIPならNone, 4: OVERWRITEならそのまま返す, 5: RENAME/VERSIONなら空き番号の名前を探す ]
# 引数: [ target: 希望する出力先, policy: 衝突時の方針, max_versions: 探す最大番号 ]
# 戻り値: [ final: 書き込み先、またはSKIP時はNone ]
# エラー: [ FileExistsError: FAILの時、または空き番号が尽きた時 ]
# 補足: [ 事前の確認であり、同時書込みの競合はatomic_write_bytesのリンク確定で防ぐ ]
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
    for candidate in _candidate_paths(target, policy, max_versions):
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"空いている名前が見つかりません: {target}")


# {
# 責務: [ _claim_and_replace: 同名ファイルを排他的に確保してから、検証済みの一時ファイルへ置き換える ]
# 処理: [ 1: 排他作成で候補名を確保する, 2: 一時ファイルで置き換える, 3: 失敗したら確保した空ファイルを消す ]
# 引数: [ temp: 検証済みの一時ファイル, candidate: 公開先の候補 ]
# 戻り値: []
# 副作用: [ 候補名に空ファイルを作り、成功時は一時ファイルで置き換える ]
# エラー: [ FileExistsError: 候補名が既に存在する時 ]
# 補足: [ 同じ方式を使う書込み同士では、排他作成で既存ファイルを置き換えない ]
# }
def _claim_and_replace(temp: Path, candidate: Path) -> None:
    with open(candidate, "xb"):
        pass
    try:
        os.replace(temp, candidate)
    except BaseException:
        candidate.unlink(missing_ok=True)
        raise


# {
# 責務: [ _exclusive_publish: 既存を上書きせずに、一時ファイルを候補名として公開する ]
# 処理: [ 1: ハードリンクを試す, 2: ハードリンク非対応のファイルシステムでは排他作成＋置換へ切り替える, 3: 公開後に一時ファイルを消す ]
# 引数: [ temp: 検証済みの一時ファイル, candidate: 公開先の候補 ]
# 戻り値: []
# 副作用: [ 候補名を作成し、一時ファイルを削除する ]
# エラー: [ FileExistsError: 候補名が既に存在する時 ]
# 補足: [ ハードリンクが使えない場合でも、既存の上書きを防ぐ保証は同じに保つ ]
# }
def _exclusive_publish(temp: Path, candidate: Path) -> None:
    try:
        os.link(temp, candidate)
    except FileExistsError:
        raise
    except OSError:
        _claim_and_replace(temp, candidate)
        return
    temp.unlink(missing_ok=True)


# {
# 責務: [ _publish_temp: 検証済みの一時ファイルを、衝突方針に従って完成名として公開する ]
# 処理: [ 1: OVERWRITEなら置換する, 2: それ以外は既存を上書きしない方式で公開する, 3: 同名が先に作られていたら方針に従って次の候補へ進むか、例外・スキップにする ]
# 引数: [ temp: 検証済みの一時ファイル, target: 希望する出力先, policy: 衝突時の方針, max_versions: 探す最大番号 ]
# 戻り値: [ final: 公開した出力先、SKIP時はNone ]
# エラー: [ FileExistsError: FAILで同名が存在する時、または空き番号が尽きた時 ]
# 副作用: [ 公開に成功したら一時ファイルを削除する ]
# 補足: [ 存在確認と公開の間に別の書込みが入っても、既存ファイルを置き換えない ]
# }
def _publish_temp(
    temp: Path, target: Path, policy: ConflictPolicy, max_versions: int = 999
) -> Path | None:
    for candidate in _candidate_paths(target, policy, max_versions):
        if policy is ConflictPolicy.OVERWRITE:
            os.replace(temp, candidate)
            return candidate
        try:
            _exclusive_publish(temp, candidate)
        except FileExistsError:
            if policy is ConflictPolicy.FAIL:
                raise
            if policy is ConflictPolicy.SKIP:
                return None
            continue
        return candidate
    raise FileExistsError(f"空いている名前が見つかりません: {target}")


# {
# 責務: [ atomic_write_bytes: 一時ファイルへ書いて検証してから、衝突方針に従って完成名として公開する ]
# 処理: [ 1: 入力と出力先が同じならエラーにする, 2: 同じフォルダに一時ファイルを作って書く, 3: fsyncしてから検証関数を呼ぶ, 4: _publish_tempで既存を上書きせず公開する ]
# 引数: [ target: 希望する出力先, data: 書き込む内容, policy: 衝突時の方針, validate: 一時ファイルを検証する関数（省略可）, source: 入力ファイル（省略可、出力先と同一ならエラー） ]
# 戻り値: [ ref: 完成した成果物（COMPLETE）、SKIP時はNone ]
# 副作用: [ 出力先フォルダを作成する。失敗時は一時ファイルを削除し、完成名のファイルを残さない ]
# エラー: [ ValueError: 入力と出力先が同じ, FileExistsError: 衝突（FAILまたは空き番号切れ）, 検証関数の例外: 検証失敗時（一時ファイルは削除）, OSError: 書き込み失敗 ]
# 補足: [ 非OVERWRITEの公開はリンクで行い、先に作られた同名ファイルを置き換えない ]
# }
def atomic_write_bytes(
    target: Path,
    data: bytes,
    policy: ConflictPolicy = ConflictPolicy.FAIL,
    validate: Callable[[Path], None] | None = None,
    source: Path | None = None,
) -> ArtifactRef | None:
    target = Path(target)
    if source is not None and Path(source).resolve() == target.resolve():
        raise ValueError(f"入力と同じ出力先への書き込みは禁止です: {target}")
    if policy in (ConflictPolicy.FAIL, ConflictPolicy.SKIP) and target.exists():
        return None if policy is ConflictPolicy.SKIP else _raise_exists(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=target.parent, prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX)
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if validate is not None:
            validate(temp)
        final = _publish_temp(temp, target, policy)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    if final is None:
        temp.unlink(missing_ok=True)
        return None
    return ArtifactRef(path=final, state=ArtifactState.COMPLETE)


# {
# 責務: [ _raise_exists: 既存ファイルがあることを、FileExistsErrorとして報告する ]
# 処理: [ 1: 出力先の存在を示す例外を作る ]
# 引数: [ target: 既存の出力先 ]
# 戻り値: []
# エラー: [ FileExistsError: 常に送出する ]
# }
def _raise_exists(target: Path) -> None:
    raise FileExistsError(f"出力先が既に存在します: {target}")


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
