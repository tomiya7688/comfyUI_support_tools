from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any

import numpy as np

# 解析用に正規化した輝度の表現名。出力encode形式とは分離した、SDR非線形の0〜1輝度を表す
ANALYSIS_COLORSPACE = "canonical_luma_sdr_nonlinear_0_1"

# decode結果の状態値（error contract）。ok 以外は輝度を持たず、解析対象外になる
DECODE_STATUS_OK = "ok"
DECODE_STATUS_DECODE_FAILED = "decode_failed"
DECODE_STATUS_INVALID_FRAME = "invalid_frame"
DECODE_STATUS_UNSUPPORTED_PIXEL_FORMAT = "unsupported_pixel_format"
DECODE_STATUS_CORRUPTED = "corrupted"
DECODE_STATUS_TIMESTAMP_UNRESOLVED = "timestamp_unresolved"
DECODE_STATUSES = (
    DECODE_STATUS_OK,
    DECODE_STATUS_DECODE_FAILED,
    DECODE_STATUS_INVALID_FRAME,
    DECODE_STATUS_UNSUPPORTED_PIXEL_FORMAT,
    DECODE_STATUS_CORRUPTED,
    DECODE_STATUS_TIMESTAMP_UNRESOLVED,
)

# 第1段階で扱う色範囲・色行列・伝達関数・ビット深度。HDR（PQ/HLG）は第2段階の対象
_SUPPORTED_RANGES = ("limited", "full")
_SUPPORTED_TRANSFERS = ("sdr",)
_SUPPORTED_BIT_DEPTHS = (8, 10, 12)
# RGBから輝度（Y）を求める係数（Kr, Kg, Kb）
_LUMA_COEFFICIENTS = {
    "bt601": (0.299, 0.587, 0.114),
    "bt709": (0.2126, 0.7152, 0.0722),
    "bt2020": (0.2627, 0.6780, 0.0593),
}


# {
#   責務: [
#     UnsupportedFrameFormatError: 第1段階で扱えない色範囲・伝達関数・ビット深度の画素を拒否する
#   ]
#   フィールド: [
#     なし（ValueErrorのメッセージのみを持つ）
#   ]
#   補足: [
#     呼び出し元はこの例外を decode_status の unsupported_pixel_format に対応づける
#   ]
# }
class UnsupportedFrameFormatError(ValueError):
    pass


# {
#   責務: [
#     ActivePictureRect: 映像の実画面（黒帯を除いた領域）の矩形と、その決定根拠を保持する
#   ]
#   フィールド: [
#     top: 実画面の上端の行番号（含む）
#     bottom: 実画面の下端の行番号（含まない）
#     left: 実画面の左端の列番号（含む）
#     right: 実画面の右端の列番号（含まない）
#     frame_width: 元フレームの幅
#     frame_height: 元フレームの高さ
#     source: 決定方法（detected / temporal / user_override / full_frame のいずれか）
#     reason: 決定理由の短い説明
#   ]
#   補足: [
#     座標は元フレーム内の画素単位。矩形は正の面積を持ち、フレームの外へはみ出さない
#   ]
# }
@dataclass(frozen=True)
class ActivePictureRect:
    top: int
    bottom: int
    left: int
    right: int
    frame_width: int
    frame_height: int
    source: str
    reason: str

    # {
    #   責務: [__post_init__: 矩形がフレーム内で正の面積を持つことを検証する]
    #   処理: [
    #     1: 座標がフレームの範囲内かを確認する
    #     2: 上端<下端、左端<右端であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [なし（不正な場合は ValueError を送出する）]
    # }
    def __post_init__(self) -> None:
        if self.frame_width <= 0 or self.frame_height <= 0:
            raise ValueError("フレームの幅と高さは正の整数である必要があります")
        if not (0 <= self.top < self.bottom <= self.frame_height):
            raise ValueError("実画面の上下の範囲がフレーム内に収まっていません")
        if not (0 <= self.left < self.right <= self.frame_width):
            raise ValueError("実画面の左右の範囲がフレーム内に収まっていません")

    # {
    #   責務: [full_frame: 黒帯が無いものとして、フレーム全体を実画面とする矩形を作る]
    #   処理: [
    #     1: フレーム全体を覆う矩形を作る
    #     2: 決定方法を full_frame として記録する
    #   ]
    #   引数: [
    #     frame_width: 元フレームの幅
    #     frame_height: 元フレームの高さ
    #     reason: 全体を実画面とした理由
    #   ]
    #   戻り値: [フレーム全体を表す ActivePictureRect]
    #   エラー: [ValueError: フレーム寸法が正でない場合]
    # }
    @classmethod
    def full_frame(cls, frame_width: int, frame_height: int, reason: str) -> ActivePictureRect:
        return cls(
            top=0,
            bottom=frame_height,
            left=0,
            right=frame_width,
            frame_width=frame_width,
            frame_height=frame_height,
            source="full_frame",
            reason=reason,
        )


# {
#   責務: [
#     FrameMatch: 要求時刻に最も近いフレームの照合結果を保持する
#   ]
#   フィールド: [
#     index: 照合されたフレームの番号（timestamps 上の位置）
#     actual_seconds: そのフレームの実際のPTS秒
#     deviation_seconds: 要求時刻と実際の時刻の差（実際 - 要求）
#   ]
#   補足: [
#     秒は Fraction で保持し、VFRの丸め誤差を持ち込まない
#   ]
# }
@dataclass(frozen=True)
class FrameMatch:
    index: int
    actual_seconds: Fraction
    deviation_seconds: Fraction


# {
#   責務: [
#     FrameAnalysisInput: 解析用に正規化されたフレーム1枚と、そのメタデータ・decode状態を保持する共通契約
#   ]
#   フィールド: [
#     width: 元フレームの幅
#     height: 元フレームの高さ
#     pixel_format: 元の画素形式の名前（backend由来の文字列）
#     analysis_colorspace: 輝度の表現名（ANALYSIS_COLORSPACE）
#     luminance: 正規化輝度（float32、2次元、0〜1）。ok 以外の状態では None
#     active_picture: 実画面の矩形。未決定なら None
#     requested_timestamp_s: 要求した時刻（秒）。無ければ None
#     actual_timestamp_s: PTS と time_base から求めた実際の時刻（秒）。解決できなければ None
#     pts: 生の PTS 値
#     time_base: (分子, 分母) の time_base。無ければ None
#     decode_status: decode結果の状態値（DECODE_STATUSES のいずれか）
#     source_metadata: backend由来のストリーム情報（色範囲・色行列などの読み取り専用の写し）
#   ]
#   補足: [
#     libav と FFmpeg CLI のどちらの経路でも、同じ項目で組み立てる前提の契約
#   ]
# }
@dataclass(frozen=True, eq=False)
class FrameAnalysisInput:
    width: int
    height: int
    pixel_format: str
    analysis_colorspace: str
    luminance: np.ndarray | None
    active_picture: ActivePictureRect | None
    requested_timestamp_s: Fraction | None
    actual_timestamp_s: Fraction | None
    pts: int | None
    time_base: tuple[int, int] | None
    decode_status: str
    source_metadata: Mapping[str, Any]


# {
#   責務: [_require_luma_2d: 輝度配列が空でない2次元の numpy 配列であることを検証する]
#   処理: [
#     1: numpy.ndarray かを確認する
#     2: 2次元かつ要素を持つかを確認する
#   ]
#   引数: [
#     luminance: 検証対象の輝度配列
#   ]
#   戻り値: [検証済みの同じ配列]
#   エラー: [ValueError: 配列の型・次元・大きさが不正な場合]
# }
def _require_luma_2d(luminance: Any) -> np.ndarray:
    if not isinstance(luminance, np.ndarray):
        raise ValueError("輝度は numpy 配列で渡してください")
    if luminance.ndim != 2 or luminance.size == 0:
        raise ValueError("輝度は空でない2次元配列である必要があります")
    return luminance


# {
#   責務: [_require_unit_fraction: 0以上1以下の比率引数であることを検証する]
#   処理: [
#     1: 数値であることを確認する
#     2: 0以上1以下であることを確認する
#   ]
#   引数: [
#     value: 検証対象の値
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [検証済みの float 値]
#   エラー: [ValueError: 数値でない、または範囲外の場合]
# }
def _require_unit_fraction(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not 0.0 <= float(value) <= 1.0:
        raise ValueError(f"{name} は0以上1以下で指定してください")
    return float(value)


# {
#   責務: [_leading_run: 先頭から連続して真になっている要素数を、上限付きで数える]
#   処理: [
#     1: 上限と配列長の小さい方まで先頭から走査する
#     2: 偽になった時点で数えるのを止める
#   ]
#   引数: [
#     flags: 行または列ごとの真偽値配列
#     limit: 数える最大数
#   ]
#   戻り値: [連続する真の数（上限以下）]
# }
def _leading_run(flags: np.ndarray, limit: int) -> int:
    run = 0
    for flag in flags[: max(0, limit)]:
        if not flag:
            break
        run += 1
    return run


# {
#   責務: [
#     detect_active_picture: 1枚の正規化輝度から上下左右の黒帯を保守的に検出し、実画面の矩形を求める
#   ]
#   処理: [
#     1: 輝度が dark_threshold 以下の画素の比率を行と列ごとに求める
#     2: 暗い画素の比率が dark_ratio 以上の行・列を黒帯の候補にする
#     3: 全行または全列が暗い場合は黒フレームとみなし、全体を実画面にする
#     4: 上・下・左・右それぞれ端から連続する黒帯を、max_bar_ratio までの範囲で数える
#     5: 黒帯が無い場合は全体を実画面にする
#     6: 残りの領域も暗い場合は暗い映像の内容とみなし、切り抜かず全体を実画面にする
#     7: 残りの領域を実画面の矩形として返す
#   ]
#   引数: [
#     luminance: 正規化輝度の2次元配列（0〜1）
#     dark_threshold: 暗い画素とみなす輝度の上限（既定 0.06）
#     dark_ratio: 行・列を暗いと判定する暗い画素の比率の下限（既定 0.98）
#     max_bar_ratio: 片側の黒帯として認める最大比率（既定 0.45）
#   ]
#   戻り値: [単一フレームの検出結果としての ActivePictureRect（source は detected または full_frame）]
#   エラー: [ValueError: 輝度配列や引数が不正な場合]
#   補足: [
#     単一フレームでは強制決定しない。呼び出し元は choose_active_picture で時間方向の合意と併用する
#   ]
# }
def detect_active_picture(
    luminance: np.ndarray,
    dark_threshold: float = 0.06,
    dark_ratio: float = 0.98,
    max_bar_ratio: float = 0.45,
) -> ActivePictureRect:
    arr = _require_luma_2d(luminance)
    threshold = _require_unit_fraction(dark_threshold, "dark_threshold")
    ratio = _require_unit_fraction(dark_ratio, "dark_ratio")
    max_ratio = _require_unit_fraction(max_bar_ratio, "max_bar_ratio")
    height, width = arr.shape

    # 暗い画素の判定。行・列ごとの暗い画素の比率から黒帯の候補を作る
    dark = arr <= threshold
    row_dark = dark.mean(axis=1) >= ratio
    col_dark = dark.mean(axis=0) >= ratio
    if row_dark.all() or col_dark.all():
        return ActivePictureRect.full_frame(width, height, "all_dark")

    # 端から連続する黒帯を数える。上限を超える黒帯は切り抜かない
    max_rows = int(height * max_ratio)
    max_cols = int(width * max_ratio)
    top = _leading_run(row_dark, max_rows)
    bottom = _leading_run(row_dark[::-1], max_rows)
    left = _leading_run(col_dark, max_cols)
    right = _leading_run(col_dark[::-1], max_cols)
    if top == 0 and bottom == 0 and left == 0 and right == 0:
        return ActivePictureRect.full_frame(width, height, "no_bars")

    # 残りの領域も暗い場合は、黒帯ではなく暗い映像の内容として扱い、切り抜かない
    inner_dark = dark[top : height - bottom, left : width - right]
    if inner_dark.mean() >= ratio:
        return ActivePictureRect.full_frame(width, height, "inner_dark")

    return ActivePictureRect(
        top=top,
        bottom=height - bottom,
        left=left,
        right=width - right,
        frame_width=width,
        frame_height=height,
        source="detected",
        reason="bars_found",
    )


# {
#   責務: [
#     stabilize_active_picture: 複数フレームの検出結果から、時間方向に合意した実画面の矩形を求める
#   ]
#   処理: [
#     1: 各候補の上下左右の座標を配列にまとめ、各辺の中央値を求める
#     2: 中央値から tolerance_px 以内の候補を合意票とみなす
#     3: 合意票が min_votes 未満、または全候補の過半数に届かない場合は合意なしとする
#     4: 合意票の各辺の中央値を整数に丸めて矩形にする
#   ]
#   引数: [
#     candidates: 同じフレーム寸法を持つ時間窓内の ActivePictureRect の列
#     min_votes: 合意に必要な最少票数（既定 3）
#     tolerance_px: 中央値からの許容ずれ（画素、既定 4）
#   ]
#   戻り値: [合意した矩形（source は temporal）。合意できなければ None]
#   エラー: [ValueError: 候補のフレーム寸法が揃っていない、または引数が不正な場合]
#   補足: [
#     合意に至らない場合は None を返し、呼び出し元は全体を実画面として扱う（暗い場面を誤って切り抜かないため）
#   ]
# }
def stabilize_active_picture(
    candidates: Sequence[ActivePictureRect],
    min_votes: int = 3,
    tolerance_px: int = 4,
) -> ActivePictureRect | None:
    if not candidates:
        return None
    if isinstance(min_votes, bool) or not isinstance(min_votes, int) or min_votes < 1:
        raise ValueError("min_votes は1以上の整数で指定してください")
    if isinstance(tolerance_px, bool) or not isinstance(tolerance_px, int) or tolerance_px < 0:
        raise ValueError("tolerance_px は0以上の整数で指定してください")
    frame_size = {(c.frame_width, c.frame_height) for c in candidates}
    if len(frame_size) != 1:
        raise ValueError("候補のフレーム寸法が揃っていません")
    frame_width, frame_height = frame_size.pop()

    # 各辺の中央値を基準に、許容ずれ内の候補だけを合意票として数える
    edges = np.array(
        [[c.top, c.bottom, c.left, c.right] for c in candidates],
        dtype=float,
    )
    median = np.median(edges, axis=0)
    agree = np.all(np.abs(edges - median) <= tolerance_px, axis=1)
    votes = int(agree.sum())
    if votes < min_votes or votes * 2 <= len(candidates):
        return None

    # 合意票の中央値を矩形にする。単独フレームの結果は合意に含まれて初めて使われる
    top, bottom, left, right = (int(round(v)) for v in np.median(edges[agree], axis=0))
    if not (0 <= top < bottom <= frame_height and 0 <= left < right <= frame_width):
        return None
    return ActivePictureRect(
        top=top,
        bottom=bottom,
        left=left,
        right=right,
        frame_width=frame_width,
        frame_height=frame_height,
        source="temporal",
        reason=f"votes={votes}",
    )


# {
#   責務: [
#     choose_active_picture: ユーザー指定・時間方向の合意・全体の順で、採用する実画面の矩形を決める
#   ]
#   処理: [
#     1: ユーザー指定があれば、フレーム寸法を確認してそれを採用する
#     2: 時間方向の合意があり、フレーム寸法が一致すればそれを採用する
#     3: どちらも無ければフレーム全体を実画面とする
#   ]
#   引数: [
#     user_override: ユーザーが指定した実画面の矩形。指定が無ければ None
#     consensus: stabilize_active_picture の結果。合意が無ければ None
#     full_frame: フレーム全体を表す既定の矩形
#   ]
#   戻り値: [採用する ActivePictureRect]
#   エラー: [ValueError: ユーザー指定または合意の寸法が full_frame と一致しない場合]
#   補足: [
#     単一フレームの検出結果は引数に含めない。強制決定を避けるため、必ず合意またはユーザー指定を経由させる
#   ]
# }
def choose_active_picture(
    *,
    user_override: ActivePictureRect | None,
    consensus: ActivePictureRect | None,
    full_frame: ActivePictureRect,
) -> ActivePictureRect:
    size = (full_frame.frame_width, full_frame.frame_height)
    if user_override is not None:
        if (user_override.frame_width, user_override.frame_height) != size:
            raise ValueError("ユーザー指定の矩形がフレーム寸法と一致しません")
        return replace(user_override, source="user_override")
    if consensus is not None:
        if (consensus.frame_width, consensus.frame_height) != size:
            raise ValueError("合意の矩形がフレーム寸法と一致しません")
        return consensus
    return full_frame


# {
#   責務: [
#     resolve_pts_seconds: PTS と time_base から実際の時刻（秒）を正確な有理数で求める
#   ]
#   処理: [
#     1: PTS または time_base が無ければ解決不能として None を返す
#     2: time_base の分子と分母が正の整数であることを確認する
#     3: PTS × 分子 ÷ 分母 を Fraction で求める
#   ]
#   引数: [
#     pts: 生の PTS 値（整数。無ければ None）
#     time_base: (分子, 分母) の組（無ければ None）
#   ]
#   戻り値: [秒を表す Fraction。解決できなければ None]
#   エラー: [ValueError: time_base の分子または分母が正の整数でない場合]
# }
def resolve_pts_seconds(pts: int | None, time_base: tuple[int, int] | None) -> Fraction | None:
    if pts is None or time_base is None:
        return None
    if isinstance(pts, bool) or not isinstance(pts, int):
        raise ValueError("pts は整数で指定してください")
    num, den = time_base
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (num, den)):
        raise ValueError("time_base は整数の組で指定してください")
    if num <= 0 or den <= 0:
        raise ValueError("time_base の分子と分母は正の整数である必要があります")
    return Fraction(pts * num, den)


# {
#   責務: [
#     find_nearest_frame: 要求時刻に最も近い、時刻が解決できたフレームを PTS の並びから探す
#   ]
#   処理: [
#     1: 時刻が解決できた（None でない）フレームだけを候補にする
#     2: 要求時刻との差の絶対値が最小のフレームを選ぶ
#     3: 差が同じ場合は番号の小さい方を選ぶ
#   ]
#   引数: [
#     timestamps: フレームごとの実際の時刻（秒）の列。解決できないフレームは None
#     requested_seconds: 要求した時刻（秒）
#   ]
#   戻り値: [最も近いフレームの FrameMatch。候補が無ければ None]
# }
def find_nearest_frame(
    timestamps: Sequence[Fraction | None],
    requested_seconds: Fraction,
) -> FrameMatch | None:
    best: FrameMatch | None = None
    for index, actual in enumerate(timestamps):
        if actual is None:
            continue
        deviation = actual - requested_seconds
        # 厳密な比較で、差が同じなら先に出てきた（番号の小さい）フレームを残す
        if best is None or abs(deviation) < abs(best.deviation_seconds):
            best = FrameMatch(index=index, actual_seconds=actual, deviation_seconds=deviation)
    return best


# {
#   責務: [
#     is_pts_monotonic: 解決できた時刻が、フレーム順に減少していないかを判定する
#   ]
#   処理: [
#     1: None を除いた時刻の列を順に見る
#     2: 直前の時刻より小さい値があれば単調でないと判定する
#   ]
#   引数: [
#     timestamps: フレームごとの実際の時刻（秒）の列。解決できないフレームは None
#   ]
#   戻り値: [減少が無ければ True、減少があれば False]
# }
def is_pts_monotonic(timestamps: Sequence[Fraction | None]) -> bool:
    previous: Fraction | None = None
    for actual in timestamps:
        if actual is None:
            continue
        if previous is not None and actual < previous:
            return False
        previous = actual
    return True


# {
#   責務: [
#     normalize_luma_plane: 量子化された輝度プレーンを色範囲とビット深度に従って 0〜1 の輝度へ正規化する
#   ]
#   処理: [
#     1: 伝達関数が SDR であること、ビット深度と色範囲が対応していることを確認する
#     2: full range は最大符号値で割る
#     3: limited range は黒レベル16と白レベル235（ビット深度に合わせて拡大）の間を 0〜1 に写す
#     4: 0〜1 の外へはみ出した値を切り詰め、float32 の配列にする
#   ]
#   引数: [
#     plane: 量子化された輝度の2次元配列（整数）
#     bit_depth: 画素のビット深度（8, 10, 12 のいずれか）
#     color_range: 色範囲（limited または full）
#     transfer: 伝達関数（第1段階は sdr のみ）
#   ]
#   戻り値: [正規化された float32 の2次元配列（0〜1）]
#   エラー: [UnsupportedFrameFormatError: HDR伝達関数・未対応の色範囲・ビット深度の場合]
#   エラー: [ValueError: 配列の型や次元が不正な場合]
#   補足: [
#     limited range の Y は非線形のまま正規化する。HDR の tone mapping は第2段階で扱う
#   ]
# }
def normalize_luma_plane(
    plane: np.ndarray,
    bit_depth: int,
    color_range: str,
    transfer: str = "sdr",
) -> np.ndarray:
    arr = _require_luma_2d(plane)
    if transfer not in _SUPPORTED_TRANSFERS:
        raise UnsupportedFrameFormatError(f"未対応の伝達関数です: {transfer}")
    if bit_depth not in _SUPPORTED_BIT_DEPTHS:
        raise UnsupportedFrameFormatError(f"未対応のビット深度です: {bit_depth}")
    if color_range not in _SUPPORTED_RANGES:
        raise UnsupportedFrameFormatError(f"未対応の色範囲です: {color_range}")

    values = arr.astype(np.float64)
    max_code = float(2**bit_depth - 1)
    if color_range == "full":
        normalized = values / max_code
    else:
        # limited range の黒（16）と白（235）を、ビット深度に合わせて拡大した値で0と1へ写す
        scale = 2 ** (bit_depth - 8)
        black = 16.0 * scale
        white = 235.0 * scale
        normalized = (values - black) / (white - black)
    return np.clip(normalized, 0.0, 1.0).astype(np.float32)


# {
#   責務: [
#     rgb_to_luma: 0〜1 の RGB 画素から、指定した色行列の係数で輝度を求める
#   ]
#   処理: [
#     1: 色行列の名前が対応表にあることを確認する
#     2: 形状が高さ×幅×3 であることを確認する
#     3: R・G・B に係数を掛けて合計し、0〜1 に切り詰める
#   ]
#   引数: [
#     rgb: 0〜1 の RGB 画素（高さ×幅×3 の配列）
#     matrix: 色行列の名前（bt601 / bt709 / bt2020）
#   ]
#   戻り値: [float32 の2次元輝度配列（0〜1）]
#   エラー: [UnsupportedFrameFormatError: 未対応の色行列の場合]
#   エラー: [ValueError: 配列の形状が不正な場合]
# }
def rgb_to_luma(rgb: np.ndarray, matrix: str) -> np.ndarray:
    if matrix not in _LUMA_COEFFICIENTS:
        raise UnsupportedFrameFormatError(f"未対応の色行列です: {matrix}")
    if not isinstance(rgb, np.ndarray) or rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.size == 0:
        raise ValueError("RGB は高さ×幅×3 の空でない配列で渡してください")
    kr, kg, kb = _LUMA_COEFFICIENTS[matrix]
    luma = rgb[..., 0] * kr + rgb[..., 1] * kg + rgb[..., 2] * kb
    return np.clip(luma, 0.0, 1.0).astype(np.float32)


# {
#   責務: [
#     build_frame_analysis_input: decode結果と正規化輝度から FrameAnalysisInput を組み立てる
#   ]
#   処理: [
#     1: decode_status と引数の型・寸法を確認する
#     2: PTS と time_base から実際の時刻を求める
#     3: decode_status が ok の時だけ、時刻の解決と輝度の形状・値域を確認する
#     4: 確認に失敗したら timestamp_unresolved または invalid_frame に状態を置き換える
#     5: ok 以外では輝度を保持せず、解析対象外にする
#   ]
#   引数: [
#     decode_status: decode結果の状態値（DECODE_STATUSES のいずれか）
#     width: 元フレームの幅
#     height: 元フレームの高さ
#     pixel_format: 元の画素形式の名前
#     luminance: normalize_luma_plane 等で得た正規化輝度（ok の時のみ必要）
#     pts: 生の PTS 値（無ければ None）
#     time_base: (分子, 分母) の time_base（無ければ None）
#     requested_timestamp_s: 要求した時刻（秒の Fraction）。無ければ None
#     source_metadata: backend由来のストリーム情報（無ければ None）
#   ]
#   戻り値: [正規化済みの FrameAnalysisInput]
#   エラー: [ValueError: decode_status・寸法・画素形式・time_base が不正な場合]
#   補足: [
#     PTS が解決できないフレームは、輝度があっても解析対象外にする（時間方向の追跡ができないため）
#   ]
# }
def build_frame_analysis_input(
    *,
    decode_status: str,
    width: int,
    height: int,
    pixel_format: str,
    luminance: np.ndarray | None = None,
    pts: int | None = None,
    time_base: tuple[int, int] | None = None,
    requested_timestamp_s: Fraction | None = None,
    source_metadata: Mapping[str, Any] | None = None,
) -> FrameAnalysisInput:
    if decode_status not in DECODE_STATUSES:
        raise ValueError(f"未知の decode_status です: {decode_status}")
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} は正の整数で指定してください")
    if not isinstance(pixel_format, str) or not pixel_format:
        raise ValueError("pixel_format は空でない文字列で指定してください")
    if requested_timestamp_s is not None and not isinstance(requested_timestamp_s, Fraction):
        raise ValueError("requested_timestamp_s は Fraction で指定してください")

    actual = resolve_pts_seconds(pts, time_base)
    status = decode_status
    stored: np.ndarray | None = None

    # decode が成功した時だけ、時刻の解決と輝度の検証を行う。失敗した状態は上書きしない
    if status == DECODE_STATUS_OK:
        if actual is None:
            # PTS が無いフレームは時間方向に追跡できないため、解析対象外にする
            status = DECODE_STATUS_TIMESTAMP_UNRESOLVED
        elif luminance is None or not isinstance(luminance, np.ndarray):
            status = DECODE_STATUS_INVALID_FRAME
        elif luminance.shape != (height, width):
            status = DECODE_STATUS_INVALID_FRAME
        else:
            candidate = np.asarray(luminance, dtype=np.float32)
            # 有限値かつ 0〜1 の範囲に入っていることを確認する
            if not np.all(np.isfinite(candidate)) or candidate.min() < 0.0 or candidate.max() > 1.0:
                status = DECODE_STATUS_INVALID_FRAME
            else:
                stored = candidate

    return FrameAnalysisInput(
        width=width,
        height=height,
        pixel_format=pixel_format,
        analysis_colorspace=ANALYSIS_COLORSPACE,
        luminance=stored,
        active_picture=None,
        requested_timestamp_s=requested_timestamp_s,
        actual_timestamp_s=actual,
        pts=pts,
        time_base=time_base,
        decode_status=status,
        source_metadata=dict(source_metadata or {}),
    )


# {
#   責務: [
#     is_analyzable: フレームが黒や低情報などの内容判定に使えるかを判定する
#   ]
#   処理: [
#     1: decode_status が ok であることを確認する
#     2: 正規化輝度が存在することを確認する
#   ]
#   引数: [
#     frame: 判定対象の FrameAnalysisInput
#   ]
#   戻り値: [解析対象なら True。decode失敗などは False（低情報とは分類しない）]
# }
def is_analyzable(frame: FrameAnalysisInput) -> bool:
    return frame.decode_status == DECODE_STATUS_OK and frame.luminance is not None
