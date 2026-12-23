"""動画バックエンドの候補列挙・優先順位・利用可否判定・解決（純粋ロジック）。

ファイルの存在確認は注入された `exists` で行い、外部プロセスや libav には触れない。
Built-in libav の実際の読み込み可否は呼び出し側が判定して `Availability` として渡す。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import PurePath

# バックエンドの種類。優先順位は Built-in libav > Bundled FFmpeg CLI > External FFmpeg CLI。
BACKEND_BUILT_IN_LIBAV = "built_in_libav"
BACKEND_BUNDLED_CLI = "bundled_cli"
BACKEND_EXTERNAL_CLI = "external_cli"
BACKEND_KINDS = (BACKEND_BUILT_IN_LIBAV, BACKEND_BUNDLED_CLI, BACKEND_EXTERNAL_CLI)

# 利用者が選ぶ方式。auto は候補を優先順位どおりに試し、個別の方式は他へフォールバックしない。
MODE_AUTO = "auto"
MODE_BUILT_IN_LIBAV = BACKEND_BUILT_IN_LIBAV
MODE_BUNDLED_CLI = BACKEND_BUNDLED_CLI
MODE_EXTERNAL_CLI = BACKEND_EXTERNAL_CLI
BACKEND_MODES = frozenset({MODE_AUTO, *BACKEND_KINDS})

# 機能（capability）。Built-in 対応の範囲は段階的に広げ、対象外の機能は CLI へ回す。
CAPABILITY_PROBE = "probe"
CAPABILITY_FRAME_EXTRACT = "frame_extract"
CAPABILITY_REENCODE = "reencode"
CAPABILITY_REMUX_REPAIR = "remux_repair"
CAPABILITIES = frozenset(
    {CAPABILITY_PROBE, CAPABILITY_FRAME_EXTRACT, CAPABILITY_REENCODE, CAPABILITY_REMUX_REPAIR}
)

# 実行ファイル名の基底。Windows では exe_suffix に ".exe" を渡す。
FFMPEG_EXECUTABLE_NAME = "ffmpeg"
FFPROBE_EXECUTABLE_NAME = "ffprobe"


# {
#   責務: [BackendCandidate: 1つのバックエンド候補と、その実行ファイルの配置を表す]
#   フィールド: [
#     kind: バックエンドの種類（BACKEND_KINDS の一つ）
#     ffmpeg_path: ffmpeg の実行ファイルパス（CLI 以外は None）
#     ffprobe_path: ffprobe の実行ファイルパス（CLI 以外は None）
#     source: 候補の由来の説明（表示用）
#   ]
#   補足: [ffmpeg_path が None の CLI 候補は「未設定」として扱う]
# }
@dataclass(frozen=True)
class BackendCandidate:
    kind: str
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None
    source: str = ""

    # {
    #   責務: [__post_init__: 候補の種類が既知であることを検証する]
    #   処理: [
    #     1: kind が BACKEND_KINDS に含まれるか確認する
    #     2: 含まれなければ例外にする
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 未知のバックエンド種類の場合]
    # }
    def __post_init__(self) -> None:
        if self.kind not in BACKEND_KINDS:
            raise ValueError(f"未知のバックエンド種類です: {self.kind!r}")


# {
#   責務: [Availability: 1つのバックエンドの利用可否と、提供可能な機能を表す判定結果]
#   フィールド: [
#     kind: バックエンドの種類
#     available: 実行可能かどうか
#     capabilities: 利用可能な機能の集合
#     reason: 利用不可の理由（利用可能なときは空文字）
#   ]
#   補足: [実際の探索・読み込みの結果は呼び出し側が作り、このロジックへ注入する]
# }
@dataclass(frozen=True)
class Availability:
    kind: str
    available: bool
    capabilities: frozenset[str] = field(default_factory=frozenset)
    reason: str = ""

    # {
    #   責務: [__post_init__: 判定結果の種類・機能・理由の整合性を検証する]
    #   処理: [
    #     1: kind が既知か確認する
    #     2: capabilities が既知の機能だけか確認する
    #     3: 利用不可なのに理由が空でないか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 種類・機能が未知、または利用不可で理由が空の場合]
    # }
    def __post_init__(self) -> None:
        if self.kind not in BACKEND_KINDS:
            raise ValueError(f"未知のバックエンド種類です: {self.kind!r}")
        unknown = self.capabilities - CAPABILITIES
        if unknown:
            raise ValueError(f"未知の機能です: {sorted(unknown)!r}")
        if not self.available and not self.reason:
            raise ValueError("利用不可の判定には理由が必要です")


# {
#   責務: [BackendJudgement: 解決時に1つの候補を採用対象として判定した結果を表す]
#   フィールド: [
#     kind: バックエンドの種類
#     usable: 要求された機能を満たして採用可能か
#     reason: 採用不可の理由（採用可能なときは空文字）
#   ]
# }
@dataclass(frozen=True)
class BackendJudgement:
    kind: str
    usable: bool
    reason: str = ""


# {
#   責務: [BackendUnavailableError: 要求を満たすバックエンドが無いことを呼び出し元へ明確に伝える]
#   処理: [1: 各候補の不採用理由を一覧にしてメッセージへ含める]
#   フィールド: [
#     judgements: 各候補の判定結果
#   ]
# }
class BackendUnavailableError(RuntimeError):
    # {
    #   責務: [__init__: 判定結果の一覧から利用不可の例外を作る]
    #   処理: [
    #     1: 各候補の種類と理由を1行ずつ並べる
    #     2: 例外メッセージとして保持する
    #   ]
    #   引数: [judgements: 各候補の判定結果のtuple]
    #   戻り値: []
    # }
    def __init__(self, judgements: tuple[BackendJudgement, ...]) -> None:
        self.judgements = judgements
        lines = [f"- {item.kind}: {item.reason or '利用不可'}" for item in judgements]
        message = "要求された機能を満たす動画バックエンドがありません\n" + "\n".join(lines)
        super().__init__(message)


# {
#   責務: [BackendResolution: 方式・要求機能・各候補の判定から決まった解決結果を表す]
#   フィールド: [
#     mode: 利用者が選んだ方式
#     required_capabilities: 要求された機能の集合
#     selected_kind: 採用されたバックエンドの種類（解決できなければ None）
#     judgements: 検討した各候補の判定結果（検討順）
#   ]
#   処理: [
#     1: 採用されたバックエンドの種類を返す
#     2: 解決できなければ BackendUnavailableError を送出する
#   ]
# }
@dataclass(frozen=True)
class BackendResolution:
    mode: str
    required_capabilities: frozenset[str]
    selected_kind: str | None
    judgements: tuple[BackendJudgement, ...] = field(default_factory=tuple)

    # {
    #   責務: [require_kind: 採用されたバックエンドの種類を返し、無ければ明確な例外にする]
    #   処理: [
    #     1: selected_kind が None なら BackendUnavailableError を送出する
    #     2: 採用された種類を返す
    #   ]
    #   引数: []
    #   戻り値: [採用されたバックエンドの種類]
    #   エラー: [BackendUnavailableError: 要求を満たすバックエンドが無い場合]
    # }
    def require_kind(self) -> str:
        if self.selected_kind is None:
            raise BackendUnavailableError(self.judgements)
        return self.selected_kind


# {
#   責務: [enumerate_backend_candidates: 優先順位どおりのバックエンド候補を、ファイルへ触れずに列挙する]
#   処理: [
#     1: Built-in libav の候補を先頭に置く（実行ファイルは持たない）
#     2: bundled_dir があれば同梱 ffmpeg / ffprobe の候補を作る
#     3: 外部指定のパスがあれば External 候補を作る（片方だけでも候補にする）
#     4: 指定の無い CLI 候補は ffmpeg_path を None にした候補として残す
#   ]
#   引数: [
#     bundled_dir: 同梱 FFmpeg のディレクトリ（未同梱なら None）
#     custom_ffmpeg: ユーザー指定の ffmpeg パス（未指定なら None）
#     custom_ffprobe: ユーザー指定の ffprobe パス（未指定なら None）
#     exe_suffix: 実行ファイルの拡張子（Windows は ".exe"、それ以外は空文字）
#   ]
#   戻り値: [優先順位順の BackendCandidate のtuple]
# }
def enumerate_backend_candidates(
    bundled_dir: str | None,
    custom_ffmpeg: str | None,
    custom_ffprobe: str | None,
    exe_suffix: str = "",
) -> tuple[BackendCandidate, ...]:
    built_in = BackendCandidate(kind=BACKEND_BUILT_IN_LIBAV, source="built-in libav")
    if bundled_dir is None:
        bundled = BackendCandidate(kind=BACKEND_BUNDLED_CLI, source="bundled (未同梱)")
    else:
        bundled_root = PurePath(bundled_dir)
        bundled = BackendCandidate(
            kind=BACKEND_BUNDLED_CLI,
            ffmpeg_path=str(bundled_root / f"{FFMPEG_EXECUTABLE_NAME}{exe_suffix}"),
            ffprobe_path=str(bundled_root / f"{FFPROBE_EXECUTABLE_NAME}{exe_suffix}"),
            source="bundled",
        )
    external = BackendCandidate(
        kind=BACKEND_EXTERNAL_CLI,
        ffmpeg_path=custom_ffmpeg,
        ffprobe_path=custom_ffprobe,
        source="external (ユーザー指定)"
        if custom_ffmpeg or custom_ffprobe
        else "external (未設定)",
    )
    return (built_in, bundled, external)


# {
#   責務: [evaluate_cli_candidate: CLI 候補の実行ファイルが存在するかを注入された判定で確かめ、利用可否を返す]
#   処理: [
#     1: ffmpeg_path が未設定なら利用不可（未設定）にする
#     2: ffmpeg_path が存在しなければ利用不可にする
#     3: ffprobe_path が未設定または存在しなければ利用不可にする
#     4: 両方そろえば宣言された機能を持つ利用可能な判定を返す
#   ]
#   引数: [
#     candidate: 判定する CLI 候補（BACKEND_BUNDLED_CLI か BACKEND_EXTERNAL_CLI）
#     exists: パスの存在を返す注入関数（ファイルシステムへの依存を外に出す）
#     declared_capabilities: この CLI が提供すると宣言された機能の集合
#   ]
#   戻り値: [CLI 候補の Availability]
#   エラー: [ValueError: built-in 候補を渡した場合]
# }
def evaluate_cli_candidate(
    candidate: BackendCandidate,
    exists: Callable[[str], bool],
    declared_capabilities: frozenset[str],
) -> Availability:
    if candidate.kind == BACKEND_BUILT_IN_LIBAV:
        raise ValueError("built-in 候補は evaluate_cli_candidate では判定しません")
    label = "同梱 FFmpeg" if candidate.kind == BACKEND_BUNDLED_CLI else "ユーザー指定の FFmpeg"
    for name, path in (("ffmpeg", candidate.ffmpeg_path), ("ffprobe", candidate.ffprobe_path)):
        if path is None:
            return Availability(
                kind=candidate.kind, available=False, reason=f"{label} の {name} が未設定です"
            )
        if not exists(path):
            return Availability(
                kind=candidate.kind,
                available=False,
                reason=f"{label} の {name} が見つかりません: {path}",
            )
    return Availability(kind=candidate.kind, available=True, capabilities=declared_capabilities)


# {
#   責務: [evaluate_builtin_candidate: Built-in libav の読み込み結果を利用可否の判定へ変換する]
#   処理: [
#     1: 読み込みに成功していれば宣言された機能を持つ利用可能な判定を返す
#     2: 失敗していれば注入された理由で利用不可の判定を返す
#   ]
#   引数: [
#     loaded: libav の読み込みに成功したか（呼び出し側が判定する）
#     declared_capabilities: 読み込み成功時に提供する機能の集合
#     failure_reason: 読み込み失敗時の理由
#   ]
#   戻り値: [Built-in libav の Availability]
# }
def evaluate_builtin_candidate(
    loaded: bool,
    declared_capabilities: frozenset[str],
    failure_reason: str = "libav を読み込めません",
) -> Availability:
    if loaded:
        return Availability(
            kind=BACKEND_BUILT_IN_LIBAV, available=True, capabilities=declared_capabilities
        )
    return Availability(kind=BACKEND_BUILT_IN_LIBAV, available=False, reason=failure_reason)


# {
#   責務: [_judge_one: 1つの候補が要求機能を満たして採用可能かを判定する]
#   処理: [
#     1: 判定結果が無ければ「未評価」として不採用にする
#     2: 利用不可ならその理由で不採用にする
#     3: 要求機能が不足していれば不足分を理由にして不採用にする
#     4: すべて満たせば採用可能にする
#   ]
#   引数: [
#     kind: 判定するバックエンドの種類
#     availabilities: 種類ごとの利用可否判定
#     required: 要求された機能の集合
#   ]
#   戻り値: [BackendJudgement]
# }
def _judge_one(
    kind: str,
    availabilities: Mapping[str, Availability],
    required: frozenset[str],
) -> BackendJudgement:
    availability = availabilities.get(kind)
    if availability is None:
        return BackendJudgement(kind=kind, usable=False, reason="未評価です")
    if not availability.available:
        return BackendJudgement(kind=kind, usable=False, reason=availability.reason)
    missing = required - availability.capabilities
    if missing:
        return BackendJudgement(
            kind=kind, usable=False, reason=f"必要な機能が不足しています: {sorted(missing)!r}"
        )
    return BackendJudgement(kind=kind, usable=True)


# {
#   責務: [resolve_backend: 方式と要求機能に従い、優先順位どおりに採用するバックエンドを決める]
#   処理: [
#     1: 方式と要求機能の値が既知か検証する
#     2: auto なら優先順位どおりの全種類、個別指定ならその1種類だけを検討対象にする
#     3: 検討対象を順に判定し、最初に採用可能なものを選ぶ
#     4: 個別指定は他の方式へフォールバックせず、採用できなければ解決失敗にする
#     5: 判定の一覧と採用結果を BackendResolution として返す
#   ]
#   引数: [
#     mode: 利用者が選んだ方式（MODE_AUTO または個別のバックエンド種類）
#     required_capabilities: 要求された機能の集合
#     availabilities: 種類ごとの利用可否判定（無い種類は未評価として扱う）
#   ]
#   戻り値: [BackendResolution: 採用結果と各候補の判定]
#   エラー: [ValueError: 未知の方式、未知の機能、または未知の種類の判定を渡した場合]
# }
def resolve_backend(
    mode: str,
    required_capabilities: frozenset[str],
    availabilities: Mapping[str, Availability],
) -> BackendResolution:
    if mode not in BACKEND_MODES:
        raise ValueError(f"未知の方式です: {mode!r}")
    unknown_required = required_capabilities - CAPABILITIES
    if unknown_required:
        raise ValueError(f"未知の機能です: {sorted(unknown_required)!r}")
    unknown_kinds = set(availabilities) - set(BACKEND_KINDS)
    if unknown_kinds:
        raise ValueError(f"未知のバックエンド種類です: {sorted(unknown_kinds)!r}")

    kinds = BACKEND_KINDS if mode == MODE_AUTO else (mode,)
    judgements: list[BackendJudgement] = []
    selected: str | None = None
    for kind in kinds:
        judgement = _judge_one(kind, availabilities, required_capabilities)
        judgements.append(judgement)
        if judgement.usable:
            selected = kind
            break
    return BackendResolution(
        mode=mode,
        required_capabilities=required_capabilities,
        selected_kind=selected,
        judgements=tuple(judgements),
    )
