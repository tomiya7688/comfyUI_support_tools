from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# 撮影モード（Issue #345 の Modes に対応。RAW は画素の由来 SOURCE_RAW として扱う）
MODE_SINGLE = "single"
MODE_BURST = "burst"
MODE_EXPOSURE_BRACKET = "exposure_bracket"
MODE_POLARIZATION = "polarization"
MODE_LIGHTING = "lighting"
KNOWN_MODES: frozenset[str] = frozenset(
    {MODE_SINGLE, MODE_BURST, MODE_EXPOSURE_BRACKET, MODE_POLARIZATION, MODE_LIGHTING}
)

# 画素の由来: 処理済みRGB画像
SOURCE_RGB = "rgb"
# 画素の由来: RAW/DNG のリニア信号（RGBとは別provenanceとして保持する）
SOURCE_RAW = "raw"
KNOWN_SOURCES: frozenset[str] = frozenset({SOURCE_RGB, SOURCE_RAW})

# 生成経路: 偏光入力を専用backendへ渡す
GENERATOR_POLARIZATION = "polarization"
# 生成経路: 複数フレームを通常のTouka入力として扱う
GENERATOR_BURST = "burst"
# 生成経路: 単一画像の通常入力
GENERATOR_SINGLE_IMAGE = "single_image"

# 判定コード: フレーム数が撮影モードの最低数に届かない
ISSUE_TOO_FEW_FRAMES = "too_few_frames"
# 判定コード: ぶれの大きいフレームがある
ISSUE_BLUR = "blur"
# 判定コード: 白飛びを、より暗い露出の観測で補えていない
ISSUE_EXPOSURE_CLIPPING = "exposure_clipping"
# 判定コード: 黒潰れを、より明るい露出の観測で補えていない
ISSUE_DARK_REGION = "dark_region"
# 判定コード: バーストの視点差（カメラ移動量）が不足している
ISSUE_VIEWPOINT_DIFFERENCE_INSUFFICIENT = "viewpoint_difference_insufficient"
# 判定コード: 露出ブラケットのフレームに露出メタデータが欠けている
ISSUE_MISSING_EXPOSURE_METADATA = "missing_exposure_metadata"
# 判定コード: 偏光の角度の種類が不足している
ISSUE_POLARIZATION_ANGLES_INSUFFICIENT = "polarization_angles_insufficient"

# 判定コードごとの利用者向け案内文（日本語）
ISSUE_GUIDANCE: dict[str, str] = {
    ISSUE_TOO_FEW_FRAMES: "フレーム数が足りません。もう少し連続して撮影してください。",
    ISSUE_BLUR: "ぶれたフレームがあります。被写体を固定して撮り直してください。",
    ISSUE_EXPOSURE_CLIPPING: "白飛びを補える、より暗い露出の撮影がありません。",
    ISSUE_DARK_REGION: "黒潰れを補える、より明るい露出の撮影がありません。",
    ISSUE_VIEWPOINT_DIFFERENCE_INSUFFICIENT: "カメラを少し動かして視点差を増やしてください。",
    ISSUE_MISSING_EXPOSURE_METADATA: "露出情報のないフレームがあります。露出を記録してください。",
    ISSUE_POLARIZATION_ANGLES_INSUFFICIENT: "偏光角度が3種類以上必要です。",
}

# バーストの最低フレーム数
MIN_BURST_FRAMES = 3
# 偏光入力の最低角度の種類数
MIN_POLARIZATION_ANGLES = 3
# 1つのCaptureSetが持てる最大フレーム数
MAX_CAPTURE_FRAMES = 64
# この値未満のシャープネスは「ぶれ」とみなす（0〜1）
BLUR_SHARPNESS_MIN = 0.2
# この値を超える白飛び比率のフレームは「白飛び」とみなす（0〜1）
CLIPPING_RATIO_MAX = 0.05
# この値を超える黒潰れ比率のフレームは「黒潰れ」とみなす（0〜1）
DARK_RATIO_MAX = 0.5
# バーストで視点差とみなす最小の移動量（画素）
MIN_VIEWPOINT_SPREAD_PX = 2.0
# 品質スコアで黒潰れ比率に掛ける重み（0〜1）
_DARK_SCORE_WEIGHT = 0.5
# ISO未指定時に用いる基準感度（EV計算用）
_DEFAULT_ISO = 100

# 撮影モードごとの最低フレーム数
_MINIMUM_FRAMES: dict[str, int] = {
    MODE_SINGLE: 1,
    MODE_BURST: MIN_BURST_FRAMES,
    MODE_EXPOSURE_BRACKET: 2,
    MODE_POLARIZATION: MIN_POLARIZATION_ANGLES,
    MODE_LIGHTING: 2,
}


# {
# 責務: [ _check_finite: 値が有限の数値（bool以外）であることを検証して float を返す ]
# 処理: [ 1: bool・非数値を拒否する, 2: float へ変換する, 3: nan・無限大を拒否する ]
# 引数: [ name: エラー表示用の項目名, value: 検証する値 ]
# 戻り値: [ float: 検証済みの値 ]
# エラー: [ ValueError: 数値でない、または有限でない場合 ]
# }
def _check_finite(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name}は有限の数値で指定してください")
    return number


# {
# 責務: [ _check_unit_interval: 値が0〜1の有限な数値であることを検証する ]
# 処理: [ 1: 有限な数値か確認する, 2: 0以上1以下か確認する ]
# 引数: [ name: エラー表示用の項目名, value: 検証する値 ]
# 戻り値: [ float: 検証済みの値 ]
# エラー: [ ValueError: 数値でない、または0〜1の範囲外の場合 ]
# }
def _check_unit_interval(name: str, value: object) -> float:
    number = _check_finite(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name}は0〜1の範囲で指定してください: {number}")
    return number


# {
# 責務: [ ExposureMetadata: 1フレームの露出設定を保持する不変の記録 ]
# フィールド: [ shutter_seconds: シャッター秒数（未記録はNone）, iso: 感度（未記録はNone）, aperture: 絞りF値（未記録はNone） ]
# 処理: [ 1: 記録された値が正の数値かを検証する, 2: 露出値（EV）を、記録が揃う時だけ計算する ]
# 補足: [ 露出補正の値は記録せず、撮影時の実設定だけを保持する ]
# }
@dataclass(frozen=True)
class ExposureMetadata:
    shutter_seconds: float | None = None
    iso: int | None = None
    aperture: float | None = None

    # {
    # 責務: [ __post_init__: 記録された露出値が正の数値かを検証する ]
    # 処理: [ 1: シャッター秒数を確認する, 2: 感度を確認する, 3: 絞りを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 記録値が正の数値でない場合 ]
    # }
    def __post_init__(self) -> None:
        if self.shutter_seconds is not None:
            if _check_finite("shutter_seconds", self.shutter_seconds) <= 0:
                raise ValueError("shutter_secondsは0より大きい値で指定してください")
        if self.iso is not None:
            if isinstance(self.iso, bool) or not isinstance(self.iso, int) or self.iso <= 0:
                raise ValueError("isoは1以上の整数で指定してください")
        if self.aperture is not None:
            if _check_finite("aperture", self.aperture) <= 0:
                raise ValueError("apertureは0より大きい値で指定してください")

    # {
    # 責務: [ exposure_value: 記録から露出値（EV）を求める ]
    # 処理: [ 1: シャッターと絞りが揃っているか確認する, 2: 感度未記録なら基準感度を使う, 3: log2(N²/t) から感度分を引いて返す ]
    # 引数: [ なし ]
    # 戻り値: [ float | None: 露出値（揃っていない場合はNone） ]
    # }
    def exposure_value(self) -> float | None:
        if self.shutter_seconds is None or self.aperture is None:
            return None
        iso = self.iso if self.iso is not None else _DEFAULT_ISO
        return math.log2(self.aperture**2 / self.shutter_seconds) - math.log2(iso / _DEFAULT_ISO)


# {
# 責務: [ FrameObservation: 撮影された1フレームの観測（画素ではなく評価に使う数値と由来）を保持する不変の記録 ]
# フィールド: [ frame_id: フレームID, timestamp_seconds: 撮影時刻（秒）, sharpness: シャープネス（0〜1）, source_kind: 画素の由来（rgb / raw）, exposure: 露出記録, polarization_angle_deg: 偏光角度（度、未記録はNone）, clipped_ratio: 白飛び画素の比率, dark_ratio: 黒潰れ画素の比率, offset_px: 基準フレームからの移動量（x, y）（画素） ]
# 処理: [ 1: 各項目の型と範囲を検証する, 2: 移動量をtupleの数値へ正規化する ]
# 補足: [ 画素データは保持しない。値の算出は外部の前処理が行い、本クラスは判定だけに使う ]
# }
@dataclass(frozen=True)
class FrameObservation:
    frame_id: str
    timestamp_seconds: float
    sharpness: float
    source_kind: str = SOURCE_RGB
    exposure: ExposureMetadata | None = None
    polarization_angle_deg: float | None = None
    clipped_ratio: float = 0.0
    dark_ratio: float = 0.0
    offset_px: tuple[float, float] = (0.0, 0.0)

    # {
    # 責務: [ __post_init__: フレームの各項目が有効な範囲かを検証し、移動量を正規化する ]
    # 処理: [ 1: フレームIDと時刻を確認する, 2: 由来と露出記録を確認する, 3: 偏光角度を0以上180未満か確認する, 4: 比率・シャープネスを0〜1か確認する, 5: 移動量を数値2要素のtupleにする ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 項目の型または範囲が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.frame_id, str) or not self.frame_id.strip():
            raise ValueError("frame_idは空でない文字列で指定してください")
        if _check_finite("timestamp_seconds", self.timestamp_seconds) < 0:
            raise ValueError("timestamp_secondsは0以上で指定してください")
        _check_unit_interval("sharpness", self.sharpness)
        if self.source_kind not in KNOWN_SOURCES:
            raise ValueError(f"source_kindは{sorted(KNOWN_SOURCES)}のいずれかで指定してください")
        if self.exposure is not None and not isinstance(self.exposure, ExposureMetadata):
            raise ValueError("exposureはExposureMetadataで指定してください")
        if self.polarization_angle_deg is not None:
            angle = _check_finite("polarization_angle_deg", self.polarization_angle_deg)
            if not 0.0 <= angle < 180.0:
                raise ValueError("polarization_angle_degは0以上180未満で指定してください")
        _check_unit_interval("clipped_ratio", self.clipped_ratio)
        _check_unit_interval("dark_ratio", self.dark_ratio)
        if len(self.offset_px) != 2:
            raise ValueError("offset_pxは(x, y)の2要素で指定してください")
        dx = _check_finite("offset_px[0]", self.offset_px[0])
        dy = _check_finite("offset_px[1]", self.offset_px[1])
        object.__setattr__(self, "offset_px", (dx, dy))


# {
# 責務: [ score_frame_quality: 1フレームの観測から品質スコア（0〜1）を決定的に求める ]
# 処理: [ 1: シャープネスに、白飛びの残存率を掛ける, 2: 黒潰れ比率の重み付き減点を掛ける, 3: 0〜1に収めて返す ]
# 引数: [ frame: 評価するフレーム観測 ]
# 戻り値: [ float: 品質スコア（高いほど良い） ]
# 補足: [ 経験的な重み付けの簡易指標であり、画質の絶対評価ではない ]
# }
def score_frame_quality(frame: FrameObservation) -> float:
    score = (
        frame.sharpness
        * (1.0 - frame.clipped_ratio)
        * (1.0 - _DARK_SCORE_WEIGHT * frame.dark_ratio)
    )
    return min(1.0, max(0.0, score))


# {
# 責務: [ CaptureSet: 1回の撮影セッションのフレーム群と保存条件を保持する不変のデータセット ]
# フィールド: [ capture_id: セッションID, mode: 撮影モード, frames: 撮影時刻順のフレーム観測, local_only: 外部へ送信しない（既定はTrue） ]
# 処理: [ 1: IDとモードを確認する, 2: フレーム数と重複IDを確認する, 3: 時刻が単調増加かを確認する, 4: 単一画像モードは1フレームだけかを確認する ]
# 補足: [ 既定でlocal_onlyとし、外部送信は明示的な許可が無い限り行わない ]
# }
@dataclass(frozen=True)
class CaptureSet:
    capture_id: str
    mode: str
    frames: tuple[FrameObservation, ...]
    local_only: bool = True

    # {
    # 責務: [ __post_init__: CaptureSetの構造（ID・モード・フレーム数・時刻順）を検証する ]
    # 処理: [ 1: IDとモードを確認する, 2: framesをtupleにしてフレーム数を確認する, 3: フレームIDの重複を確認する, 4: 時刻の単調性を確認する, 5: 単一画像モードの枚数を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 構造が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.capture_id, str) or not self.capture_id.strip():
            raise ValueError("capture_idは空でない文字列で指定してください")
        if self.mode not in KNOWN_MODES:
            raise ValueError(f"modeは{sorted(KNOWN_MODES)}のいずれかで指定してください")
        if not isinstance(self.local_only, bool):
            raise ValueError("local_onlyは真偽値で指定してください")
        frames = tuple(self.frames)
        object.__setattr__(self, "frames", frames)
        if not 1 <= len(frames) <= MAX_CAPTURE_FRAMES:
            raise ValueError(
                f"フレーム数は1〜{MAX_CAPTURE_FRAMES}で指定してください: {len(frames)}"
            )
        for frame in frames:
            if not isinstance(frame, FrameObservation):
                raise ValueError("framesはFrameObservationの列で指定してください")
        frame_ids = [frame.frame_id for frame in frames]
        if len(set(frame_ids)) != len(frame_ids):
            raise ValueError("frame_idが重複しています")
        for previous, current in zip(frames, frames[1:], strict=False):
            if current.timestamp_seconds < previous.timestamp_seconds:
                raise ValueError("framesは撮影時刻の昇順で指定してください")
        if self.mode == MODE_SINGLE and len(frames) != 1:
            raise ValueError("単一画像モードはフレームを1枚だけ持ちます")


# {
# 責務: [ import_capture_set: 未整列のフレーム群を撮影時刻順のCaptureSetへ取り込む ]
# 処理: [ 1: 撮影時刻・フレームIDの順に安定ソートする, 2: モードの最低フレーム数を確認する, 3: CaptureSetを作る ]
# 引数: [ capture_id: セッションID, mode: 撮影モード, frames: 取り込むフレーム観測, local_only: 外部送信の禁止（既定True） ]
# 戻り値: [ CaptureSet: 取り込んだデータセット ]
# エラー: [ ValueError: フレーム数が最低数に届かない、または構造が不正な場合 ]
# }
def import_capture_set(
    capture_id: str,
    mode: str,
    frames: Sequence[FrameObservation],
    local_only: bool = True,
) -> CaptureSet:
    ordered = sorted(frames, key=lambda frame: (frame.timestamp_seconds, frame.frame_id))
    if mode not in _MINIMUM_FRAMES:
        raise ValueError(f"modeは{sorted(KNOWN_MODES)}のいずれかで指定してください")
    minimum = _MINIMUM_FRAMES[mode]
    if len(ordered) < minimum:
        raise ValueError(f"{mode}モードは{minimum}枚以上のフレームが必要です: {len(ordered)}")
    return CaptureSet(
        capture_id=capture_id,
        mode=mode,
        frames=tuple(ordered),
        local_only=local_only,
    )


# {
# 責務: [ build_single_image_set: 1枚の画像を単一画像モードのCaptureSetとして包む ]
# 処理: [ 1: フレームを1枚のtupleにする, 2: 単一画像モードのCaptureSetを作る ]
# 引数: [ capture_id: セッションID, frame: 単一画像のフレーム観測 ]
# 戻り値: [ CaptureSet: 単一画像モードのデータセット ]
# エラー: [ ValueError: 構造が不正な場合 ]
# }
def build_single_image_set(capture_id: str, frame: FrameObservation) -> CaptureSet:
    return CaptureSet(capture_id=capture_id, mode=MODE_SINGLE, frames=(frame,))


# {
# 責務: [ ExposureSummary: 露出ブラケットの被覆状況と白飛び・黒潰れの解消可否を保持する不変の要約 ]
# フィールド: [ frames_with_exposure: 露出値を求められたフレーム数, ev_spread: 露出値の最大と最小の差（求められない場合はNone）, highlight_clipped_frame_ids: 白飛びのフレームID, dark_frame_ids: 黒潰れのフレームID, highlight_covered: 白飛びを、より暗い露出の観測で補えるか, shadow_covered: 黒潰れを、より明るい露出の観測で補えるか ]
# }
@dataclass(frozen=True)
class ExposureSummary:
    frames_with_exposure: int
    ev_spread: float | None
    highlight_clipped_frame_ids: tuple[str, ...]
    dark_frame_ids: tuple[str, ...]
    highlight_covered: bool
    shadow_covered: bool


# {
# 責務: [ _resolved_by_bracket: 影響を受けたフレームを、露出の違う別フレームで補えるかを判定する ]
# 処理: [ 1: 影響フレームが無ければ補えているとする, 2: 影響フレームの露出値が全て求められるか確認する, 3: 白飛びは最も低い露出より暗い、黒潰れは最も高い露出より明るい観測があるかを確認する ]
# 引数: [ affected: 影響を受けたフレーム, others: 影響を受けていないフレーム, ev_by_id: フレームIDから露出値への対応, need_lower: 白飛び判定ならTrue、黒潰れ判定ならFalse ]
# 戻り値: [ bool: 補えるならTrue ]
# }
def _resolved_by_bracket(
    affected: Sequence[FrameObservation],
    others: Sequence[FrameObservation],
    ev_by_id: dict[str, float],
    need_lower: bool,
) -> bool:
    if not affected:
        return True
    affected_values = [ev_by_id.get(frame.frame_id) for frame in affected]
    if any(value is None for value in affected_values):
        return False
    other_values = [ev_by_id[frame.frame_id] for frame in others if frame.frame_id in ev_by_id]
    if need_lower:
        return any(value < min(affected_values) for value in other_values)
    return any(value > max(affected_values) for value in other_values)


# {
# 責務: [ summarize_exposure: CaptureSetの露出情報を集計し、白飛び・黒潰れが露出違いで補えるかを求める ]
# 処理: [ 1: 露出値を求められるフレームを集める, 2: 露出値の幅を求める, 3: 白飛び・黒潰れのフレームを分ける, 4: 露出違いで補えるかを判定する ]
# 引数: [ capture_set: 集計するデータセット ]
# 戻り値: [ ExposureSummary: 露出の要約 ]
# }
def summarize_exposure(capture_set: CaptureSet) -> ExposureSummary:
    ev_by_id: dict[str, float] = {}
    for frame in capture_set.frames:
        if frame.exposure is None:
            continue
        value = frame.exposure.exposure_value()
        if value is not None:
            ev_by_id[frame.frame_id] = value
    values = list(ev_by_id.values())
    spread = max(values) - min(values) if values else None
    clipped = [f for f in capture_set.frames if f.clipped_ratio > CLIPPING_RATIO_MAX]
    dark = [f for f in capture_set.frames if f.dark_ratio > DARK_RATIO_MAX]
    clipped_ids = {f.frame_id for f in clipped}
    dark_ids = {f.frame_id for f in dark}
    clean = [f for f in capture_set.frames if f.frame_id not in clipped_ids]
    bright_ok = [f for f in capture_set.frames if f.frame_id not in dark_ids]
    return ExposureSummary(
        frames_with_exposure=len(ev_by_id),
        ev_spread=spread,
        highlight_clipped_frame_ids=tuple(f.frame_id for f in clipped),
        dark_frame_ids=tuple(f.frame_id for f in dark),
        highlight_covered=_resolved_by_bracket(clipped, clean, ev_by_id, need_lower=True),
        shadow_covered=_resolved_by_bracket(dark, bright_ok, ev_by_id, need_lower=False),
    )


# {
# 責務: [ _viewpoint_spread: フレーム群の移動量のうち最大の2点間距離を求める ]
# 処理: [ 1: フレームが2枚未満なら0を返す, 2: 全ての組の移動量の距離を求める, 3: 最大値を返す ]
# 引数: [ frames: 移動量を比べるフレーム ]
# 戻り値: [ float: 最大の視点差（画素） ]
# }
def _viewpoint_spread(frames: Sequence[FrameObservation]) -> float:
    if len(frames) < 2:
        return 0.0
    spread = 0.0
    for i, first in enumerate(frames):
        for second in frames[i + 1 :]:
            spread = max(spread, math.dist(first.offset_px, second.offset_px))
    return spread


# {
# 責務: [ _distinct_polarization_angles: 偏光角度の種類数を求める ]
# 処理: [ 1: 角度を記録したフレームの角度を集める, 2: 重複を除いた種類数を返す ]
# 引数: [ frames: 偏光角度を見るフレーム ]
# 戻り値: [ int: 角度の種類数 ]
# }
def _distinct_polarization_angles(frames: Sequence[FrameObservation]) -> int:
    angles = {f.polarization_angle_deg for f in frames if f.polarization_angle_deg is not None}
    return len(angles)


# {
# 責務: [ CaptureAssessment: CaptureSetの判定結果（問題コード・使えるフレーム・品質スコア）を保持する不変の結果 ]
# フィールド: [ capture_id: セッションID, issues: 判定コードの一覧, usable_frame_ids: ぶれていないフレームID, quality_scores: フレームIDと品質スコアの組 ]
# 処理: [ 1: 判定コードが無ければ準備完了と判定する ]
# }
@dataclass(frozen=True)
class CaptureAssessment:
    capture_id: str
    issues: tuple[str, ...]
    usable_frame_ids: tuple[str, ...]
    quality_scores: tuple[tuple[str, float], ...]

    # {
    # 責務: [ is_ready: 撮影が追加の撮り直し無しで使える状態かを返す ]
    # 処理: [ 1: 判定コードが空かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ bool: 問題が無ければTrue ]
    # }
    @property
    def is_ready(self) -> bool:
        return not self.issues


# {
# 責務: [ assess_capture: CaptureSetを撮影条件の観点（枚数・ぶれ・露出・視点差・偏光角度）で判定する ]
# 処理: [ 1: ぶれていないフレームを集める, 2: 枚数の最低数を確認する, 3: 露出の補えなさを確認する, 4: バーストの視点差を確認する, 5: 露出記録と偏光角度を確認する, 6: 各フレームの品質スコアを求める ]
# 引数: [ capture_set: 判定するデータセット ]
# 戻り値: [ CaptureAssessment: 判定結果 ]
# 補足: [ 画素を見ず、外部で求めた数値だけで判定する。判定コードは決定的な順序で並ぶ ]
# }
def assess_capture(capture_set: CaptureSet) -> CaptureAssessment:
    frames = capture_set.frames
    mode = capture_set.mode
    issues: list[str] = []
    sharp = [f for f in frames if f.sharpness >= BLUR_SHARPNESS_MIN]
    if len(sharp) < len(frames):
        issues.append(ISSUE_BLUR)
    if len(sharp) < _MINIMUM_FRAMES[mode]:
        issues.append(ISSUE_TOO_FEW_FRAMES)
    summary = summarize_exposure(capture_set)
    if summary.highlight_clipped_frame_ids and not summary.highlight_covered:
        issues.append(ISSUE_EXPOSURE_CLIPPING)
    if summary.dark_frame_ids and not summary.shadow_covered:
        issues.append(ISSUE_DARK_REGION)
    if mode == MODE_BURST and _viewpoint_spread(sharp) < MIN_VIEWPOINT_SPREAD_PX:
        issues.append(ISSUE_VIEWPOINT_DIFFERENCE_INSUFFICIENT)
    if mode == MODE_EXPOSURE_BRACKET and summary.frames_with_exposure < len(frames):
        issues.append(ISSUE_MISSING_EXPOSURE_METADATA)
    if (
        mode == MODE_POLARIZATION
        and _distinct_polarization_angles(frames) < MIN_POLARIZATION_ANGLES
    ):
        issues.append(ISSUE_POLARIZATION_ANGLES_INSUFFICIENT)
    return CaptureAssessment(
        capture_id=capture_set.capture_id,
        issues=tuple(issues),
        usable_frame_ids=tuple(f.frame_id for f in sharp),
        quality_scores=tuple((f.frame_id, score_frame_quality(f)) for f in frames),
    )


# {
# 責務: [ describe_issues: 判定コードを利用者向けの案内文へ変換する ]
# 処理: [ 1: 判定コードの順に案内文を引く, 2: 未知のコードはそのまま返す ]
# 引数: [ assessment: 判定結果 ]
# 戻り値: [ tuple[str, ...]: 案内文の一覧 ]
# }
def describe_issues(assessment: CaptureAssessment) -> tuple[str, ...]:
    return tuple(ISSUE_GUIDANCE.get(code, code) for code in assessment.issues)


# {
# 責務: [ CaptureAvailability: 撮影から使える入力の有無を保持する不変の情報 ]
# フィールド: [ polarization_available: 偏光入力が使えるか, burst_available: 複数フレームが使えるか, raw_available: RAW入力が使えるか ]
# }
@dataclass(frozen=True)
class CaptureAvailability:
    polarization_available: bool
    burst_available: bool
    raw_available: bool


# {
# 責務: [ GeneratorRoute: 選んだ生成経路と、退避（フォールバック）の理由を保持する不変の結果 ]
# フィールド: [ generator: 生成経路, source_kind: 使う画素の由来, fallbacks: 退避した理由の一覧（決定的な順序） ]
# }
@dataclass(frozen=True)
class GeneratorRoute:
    generator: str
    source_kind: str
    fallbacks: tuple[str, ...]


# {
# 責務: [ choose_generator_route: 使える入力に応じて生成経路と画素の由来を退避付きで選ぶ ]
# 処理: [ 1: 偏光が無ければバーストへ退避する, 2: バーストも無ければ単一画像へ退避する, 3: RAWが無ければRGBへ退避する, 4: 経路と退避理由を返す ]
# 引数: [ availability: 使える入力の有無 ]
# 戻り値: [ GeneratorRoute: 選んだ経路 ]
# }
def choose_generator_route(availability: CaptureAvailability) -> GeneratorRoute:
    fallbacks: list[str] = []
    if availability.polarization_available:
        generator = GENERATOR_POLARIZATION
    else:
        fallbacks.append("polarization_unavailable")
        if availability.burst_available:
            generator = GENERATOR_BURST
        else:
            fallbacks.append("burst_unavailable")
            generator = GENERATOR_SINGLE_IMAGE
    if availability.raw_available:
        source_kind = SOURCE_RAW
    else:
        fallbacks.append("raw_unavailable")
        source_kind = SOURCE_RGB
    return GeneratorRoute(generator=generator, source_kind=source_kind, fallbacks=tuple(fallbacks))


# {
# 責務: [ derive_availability: CaptureSetから使える入力の有無を求める ]
# 処理: [ 1: 偏光角度の種類数が最低数に届くか確認する, 2: フレーム数が最低数に届くか確認する, 3: RAWフレームがあるか確認する ]
# 引数: [ capture_set: 判定するデータセット ]
# 戻り値: [ CaptureAvailability: 使える入力の有無 ]
# }
def derive_availability(capture_set: CaptureSet) -> CaptureAvailability:
    frames = capture_set.frames
    return CaptureAvailability(
        polarization_available=_distinct_polarization_angles(frames) >= MIN_POLARIZATION_ANGLES,
        burst_available=len(frames) >= MIN_BURST_FRAMES,
        raw_available=any(f.source_kind == SOURCE_RAW for f in frames),
    )


# {
# 責務: [ GeneratorInputs: 生成経路へ渡すフレームIDと偏光角度を保持する不変の入力 ]
# フィールド: [ generator: 生成経路, source_kind: 画素の由来, frame_ids: 渡すフレームID（撮影時刻順、偏光は角度順）, polarization_angles_deg: 偏光経路の角度（度）の一覧 ]
# }
@dataclass(frozen=True)
class GeneratorInputs:
    generator: str
    source_kind: str
    frame_ids: tuple[str, ...]
    polarization_angles_deg: tuple[float, ...]


# {
# 責務: [ build_generator_inputs: 選んだ経路に合わせ、同じ由来のフレームだけを生成側の入力として組み立てる ]
# 処理: [ 1: 偏光経路なら角度付きの同由来フレームを角度順にする, 2: 偏光の角度種類が足りなければ拒否する, 3: それ以外は同由来のフレームを時刻順に集める, 4: 単一画像経路は先頭の1枚に絞る ]
# 引数: [ capture_set: 元のデータセット, route: 選んだ生成経路 ]
# 戻り値: [ GeneratorInputs: 生成側への入力 ]
# エラー: [ ValueError: 対象の由来のフレームが無い、または偏光の角度種類が足りない場合 ]
# 補足: [ RGBとRAWは混ぜず、由来ごとに別の入力として扱う（別provenance） ]
# }
def build_generator_inputs(capture_set: CaptureSet, route: GeneratorRoute) -> GeneratorInputs:
    same_source = [f for f in capture_set.frames if f.source_kind == route.source_kind]
    if route.generator == GENERATOR_POLARIZATION:
        angled = sorted(
            (f for f in same_source if f.polarization_angle_deg is not None),
            key=lambda f: (f.polarization_angle_deg, f.frame_id),
        )
        if _distinct_polarization_angles(angled) < MIN_POLARIZATION_ANGLES:
            raise ValueError("偏光入力の角度の種類が足りません")
        return GeneratorInputs(
            generator=route.generator,
            source_kind=route.source_kind,
            frame_ids=tuple(f.frame_id for f in angled),
            polarization_angles_deg=tuple(f.polarization_angle_deg for f in angled),
        )
    if not same_source:
        raise ValueError(f"{route.source_kind}の入力がありません")
    selected = same_source[:1] if route.generator == GENERATOR_SINGLE_IMAGE else same_source
    return GeneratorInputs(
        generator=route.generator,
        source_kind=route.source_kind,
        frame_ids=tuple(f.frame_id for f in selected),
        polarization_angles_deg=(),
    )


# {
# 責務: [ ensure_remote_transfer_allowed: local_onlyのCaptureSetを外部へ送ろうとした時に拒否する ]
# 処理: [ 1: 外部送信が要求されていなければ何もしない, 2: local_onlyなら拒否する ]
# 引数: [ capture_set: 送信対象のデータセット, remote_requested: 外部送信が要求されたか ]
# 戻り値: [ なし ]
# エラー: [ PermissionError: local_onlyのデータセットを外部へ送ろうとした場合 ]
# }
def ensure_remote_transfer_allowed(capture_set: CaptureSet, remote_requested: bool) -> None:
    if remote_requested and capture_set.local_only:
        raise PermissionError("local_onlyのCaptureSetは外部へ送信できません")
