"""Zipper の 7-Zip 実行ファイル解決（候補の組み立てと解決順序）の純粋ロジック。

ファイルの存在確認や subprocess 起動は行わない。存在確認は呼び出し側が
is_available 関数として注入する。解決順は、指定パス（custom）→ 同梱版（bundled）
→ 移行期間のみの既存インストール（legacy_system）→ 利用不可、とする。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PureWindowsPath

# 候補の出所。ユーザー指定・同梱版・移行期間のみの既存インストール。
SOURCE_CUSTOM = "custom"
SOURCE_BUNDLED = "bundled"
SOURCE_LEGACY_SYSTEM = "legacy_system"
CANDIDATE_SOURCES = frozenset({SOURCE_CUSTOM, SOURCE_BUNDLED, SOURCE_LEGACY_SYSTEM})

# 解決結果の状態。解決成功・指定パスが無効で停止・候補なし/全て利用不可。
STATUS_RESOLVED = "resolved"
STATUS_INVALID_CUSTOM = "invalid_custom"
STATUS_UNAVAILABLE = "unavailable"

# 同梱版の配置（onedir配布物のアプリ直下からの相対位置）。配置は後段の段階で確定する。
BUNDLED_RELATIVE_DIR = ("tools", "7zip")
BUNDLED_EXECUTABLE_NAME = "7z.exe"

# 利用者向けの出所名（通知文に使う）。
SOURCE_LABELS = {
    SOURCE_CUSTOM: "指定の7-Zip",
    SOURCE_BUNDLED: "同梱の7-Zip",
    SOURCE_LEGACY_SYSTEM: "既存インストールの7-Zip",
}


# {
#   責務: [SevenZipCandidate: 解決候補1件（出所と実行ファイルのパス）を表す]
#   フィールド: [
#     source: 候補の出所（custom / bundled / legacy_system）,
#     path: 実行ファイルのパス（空でない文字列）
#   ]
#   処理: [1: 生成直後に出所とパスを検証する]
#   エラー: [ValueError: 出所が未知、またはパスが空の場合]
# }
@dataclass(frozen=True)
class SevenZipCandidate:
    source: str
    path: str

    # {
    #   責務: [__post_init__: 候補の出所とパスの妥当性を検証する]
    #   処理: [
    #     1: sourceが既知の出所か確認する
    #     2: pathが空でないか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 出所が未知、またはパスが空の場合]
    # }
    def __post_init__(self) -> None:
        # 既知の出所以外は解決順序を決められないため拒否する
        if self.source not in CANDIDATE_SOURCES:
            raise ValueError(f"unknown candidate source: {self.source!r}")
        # 空パスは実行できないため拒否する
        if not self.path:
            raise ValueError("candidate path must not be empty")


# {
#   責務: [SevenZipResolutionPolicy: 指定パス無効時と既存インストール利用の方針を保持する]
#   フィールド: [
#     fallback_to_bundled_on_invalid_custom: 指定パスが無効なとき同梱版へ進むか（既定false: 明示的に停止する）,
#     allow_legacy_system_fallback: 移行期間のみ既存インストールを候補に含めるか（既定false）
#   ]
#   処理: []
# }
@dataclass(frozen=True)
class SevenZipResolutionPolicy:
    fallback_to_bundled_on_invalid_custom: bool = False
    allow_legacy_system_fallback: bool = False


# {
#   責務: [SevenZipCandidateCheck: 候補1件の検証結果（利用可否）を表す]
#   フィールド: [
#     candidate: 検証した候補,
#     available: 実行ファイルとして利用可能な場合true
#   ]
#   処理: []
# }
@dataclass(frozen=True)
class SevenZipCandidateCheck:
    candidate: SevenZipCandidate
    available: bool


# {
#   責務: [SevenZipResolution: 解決の結果（状態・選択候補・検証履歴・通知文）を表す]
#   フィールド: [
#     status: 解決状態（resolved / invalid_custom / unavailable）,
#     selected: 選ばれた候補。解決できない場合はNone,
#     checks: 検証した候補の順序付き履歴,
#     message: 利用者へ示す通知文。通知が不要な場合は空文字
#   ]
#   処理: []
# }
@dataclass(frozen=True)
class SevenZipResolution:
    status: str
    selected: SevenZipCandidate | None
    checks: tuple[SevenZipCandidateCheck, ...]
    message: str


# {
#   責務: [bundled_executable_path: アプリ配置先から同梱7-Zipの実行ファイルパスを組み立てる]
#   処理: [
#     1: app_dirが空ならNoneを返す
#     2: Windows形式のパスとして tools/7zip と実行ファイル名を連結する
#   ]
#   引数: [
#     app_dir: 配布物のアプリ直下のフォルダ（None または空文字は同梱版なし）,
#     executable_name: 同梱する実行ファイル名
#   ]
#   戻り値: [path: 同梱版の実行ファイルのパス、同梱版が無い場合はNone]
# }
def bundled_executable_path(
    app_dir: str | None, executable_name: str = BUNDLED_EXECUTABLE_NAME
) -> str | None:
    # 空のアプリ配置先は同梱版が存在しない扱いにする
    if app_dir is None or not app_dir.strip():
        return None
    # 配布先はWindowsのため、区切り文字を含む空白・日本語を含むパスもWindows形式で組み立てる
    return str(PureWindowsPath(app_dir.strip()).joinpath(*BUNDLED_RELATIVE_DIR, executable_name))


# {
#   責務: [build_candidates: 解決順の7-Zip候補列を組み立てる]
#   処理: [
#     1: 指定パスを前後の空白を除いて、空でなければ先頭の候補にする
#     2: 同梱版のパスが空でなければ次の候補にする
#     3: 方針で許可されている場合のみ既存インストールを最後の候補にする
#   ]
#   引数: [
#     custom_path: ユーザーが指定した実行ファイルのパス（空文字は未指定）,
#     bundled_path: 同梱版の実行ファイルのパス（Noneは同梱版なし）,
#     legacy_system_path: 既存インストールの実行ファイルのパス（Noneは未指定）,
#     policy: 解決時の方針
#   ]
#   戻り値: [candidates: 解決順に並んだ候補のtuple]
# }
def build_candidates(
    custom_path: str,
    bundled_path: str | None,
    legacy_system_path: str | None,
    policy: SevenZipResolutionPolicy,
) -> tuple[SevenZipCandidate, ...]:
    candidates: list[SevenZipCandidate] = []
    # 指定パスは前後の空白を除いて判定する（空白のみは未指定扱い）
    stripped_custom = custom_path.strip()
    if stripped_custom:
        candidates.append(SevenZipCandidate(SOURCE_CUSTOM, stripped_custom))
    if bundled_path:
        candidates.append(SevenZipCandidate(SOURCE_BUNDLED, bundled_path))
    # 既存インストールは移行期間の方針が許可した場合だけ最後に加える
    if policy.allow_legacy_system_fallback and legacy_system_path:
        candidates.append(SevenZipCandidate(SOURCE_LEGACY_SYSTEM, legacy_system_path))
    return tuple(candidates)


# {
#   責務: [resolve_seven_zip: 候補列を順に検証し、利用する7-Zip実行ファイルを決める]
#   処理: [
#     1: 候補を先頭から順に is_available で検証し、履歴へ記録する
#     2: 利用可能な候補が見つかったら、指定パス無効時の通知文を添えて解決済みにする
#     3: 指定パスが無効で方針が同梱版への進行を許さない場合は、同梱版を検証せずに停止する
#     4: 候補が尽きたら利用不可として通知文を作る
#   ]
#   引数: [
#     candidates: build_candidates が作った解決順の候補列,
#     is_available: 実行ファイルパスを受け取り利用可否を返す関数（呼び出し側が注入する）,
#     policy: 解決時の方針
#   ]
#   戻り値: [resolution: 解決結果（状態・選択候補・検証履歴・通知文）]
# }
def resolve_seven_zip(
    candidates: Sequence[SevenZipCandidate],
    is_available: Callable[[str], bool],
    policy: SevenZipResolutionPolicy,
) -> SevenZipResolution:
    checks: list[SevenZipCandidateCheck] = []
    # 無効だった指定パス（同梱版へ進んだ場合に通知するため保持する）
    invalid_custom: SevenZipCandidate | None = None
    for candidate in candidates:
        available = bool(is_available(candidate.path))
        checks.append(SevenZipCandidateCheck(candidate, available))
        if available:
            # 指定パスが無効で同梱版などへ進んだ場合は、無効だったことを必ず通知する
            message = ""
            if invalid_custom is not None:
                message = (
                    f"指定の7-Zipが利用できないため{SOURCE_LABELS[candidate.source]}を使用します: "
                    f"{invalid_custom.path}"
                )
            return SevenZipResolution(STATUS_RESOLVED, candidate, tuple(checks), message)
        if candidate.source == SOURCE_CUSTOM:
            invalid_custom = candidate
            # 方針が許さない場合は黙って別の候補へ進まず、明示的に停止する
            if not policy.fallback_to_bundled_on_invalid_custom:
                return SevenZipResolution(
                    STATUS_INVALID_CUSTOM,
                    None,
                    tuple(checks),
                    f"指定された7-Zip実行ファイルが見つからないか利用できません: {candidate.path}",
                )
    message = "利用可能な7-Zip実行ファイルがありません"
    if invalid_custom is not None:
        message = f"{message}（指定された7-Zipも利用できません: {invalid_custom.path}）"
    return SevenZipResolution(STATUS_UNAVAILABLE, None, tuple(checks), message)
