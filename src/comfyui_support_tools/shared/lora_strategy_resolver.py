from __future__ import annotations

from dataclasses import dataclass

# 戦略ID: 枚数が少ない（10枚以下）
STRATEGY_TINY = "tiny"
# 戦略ID: 少数（11〜30枚）
STRATEGY_SMALL = "small"
# 戦略ID: 標準（31〜200枚）
STRATEGY_STANDARD = "standard"
# 戦略ID: 大量（201枚以上）
STRATEGY_LARGE = "large"

# 枚数の上限（この値以下なら該当戦略）。大きい順に判定せず、昇順で最初に一致した戦略を採用する
_COUNT_BANDS: tuple[tuple[int, str], ...] = (
    (10, STRATEGY_TINY),
    (30, STRATEGY_SMALL),
    (200, STRATEGY_STANDARD),
)
# 枚数が上の帯のいずれにも入らない場合の戦略
_COUNT_FALLBACK = STRATEGY_LARGE
# 重複除去を推奨する重複率の下限（この値以上で推奨）
DUPLICATE_RATIO_THRESHOLD = 0.3
# 多様性不足とみなす多様性指標の上限（この値未満で警告）
LOW_DIVERSITY_THRESHOLD = 0.4


# {
# 責務: [ DatasetProfile: 学習データセットの集計値（枚数・重複率・多様性）を保持する不変の入力型 ]
# フィールド: [ image_count: 画像枚数（1以上の整数）, duplicate_ratio: 重複率（0.0〜1.0）, diversity: 多様性指標（0.0〜1.0、大きいほど多様） ]
# 処理: [ 1: 枚数が1以上の整数かを検証する, 2: 重複率と多様性が0.0〜1.0の数値かを検証する ]
# 補足: [ 集計そのものは行わず、呼び出し側が算出済みの値を渡す ]
# }
@dataclass(frozen=True)
class DatasetProfile:
    image_count: int
    duplicate_ratio: float
    diversity: float

    # {
    # 責務: [ __post_init__: 生成直後の入力値が許容範囲かを検証する ]
    # 処理: [ 1: image_countがboolでない1以上の整数かを確認する, 2: duplicate_ratioが0.0〜1.0の数値かを確認する, 3: diversityが0.0〜1.0の数値かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 型が不正、または範囲外の場合 ]
    # }
    def __post_init__(self) -> None:
        if isinstance(self.image_count, bool) or not isinstance(self.image_count, int):
            raise ValueError("image_countは整数で指定してください")
        if self.image_count < 1:
            raise ValueError(f"image_countは1以上で指定してください: {self.image_count}")
        _check_ratio("duplicate_ratio", self.duplicate_ratio)
        _check_ratio("diversity", self.diversity)


# {
# 責務: [ LoraStrategy: 判定された学習戦略と、その理由の記録を保持する不変の結果型 ]
# フィールド: [ strategy: 戦略ID（tiny/small/standard/large のいずれか）, needs_dedup: 重複除去を推奨するか, low_diversity: 多様性不足の警告を出すか, reasons: 判定理由の日本語文の列（判定順） ]
# 補足: [ 同じ DatasetProfile からは常に同じ LoraStrategy が得られる（決定的） ]
# }
@dataclass(frozen=True)
class LoraStrategy:
    strategy: str
    needs_dedup: bool
    low_diversity: bool
    reasons: tuple[str, ...]


# {
# 責務: [ _check_ratio: 0.0〜1.0の数値（boolでない）であることを検証する ]
# 処理: [ 1: boolまたは数値以外を除外する, 2: 0.0〜1.0の範囲かを確認する ]
# 引数: [ name: エラー表示に使う項目名, value: 検証する値 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def _check_ratio(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name}は0.0〜1.0の範囲で指定してください: {value}")


# {
# 責務: [ _strategy_for_count: 枚数に対応する戦略IDを枚数の帯から決める ]
# 処理: [ 1: 帯を昇順に見て、枚数が上限以下の最初の戦略を返す, 2: どの帯にも入らなければ大量戦略を返す ]
# 引数: [ image_count: 画像枚数 ]
# 戻り値: [ str: 戦略ID ]
# }
def _strategy_for_count(image_count: int) -> str:
    for upper_bound, strategy in _COUNT_BANDS:
        if image_count <= upper_bound:
            return strategy
    return _COUNT_FALLBACK


# {
# 責務: [ resolve_lora_strategy: データセットの集計値から LoRA 学習戦略を決定的に選び、理由を記録する ]
# 処理: [ 1: 枚数の帯から戦略IDを決める, 2: 重複率が閾値以上なら重複除去を推奨して理由を記録する, 3: 多様性が閾値未満なら警告して理由を記録する, 4: 判定結果を返す ]
# 引数: [ profile: 検証済みのデータセット集計値 ]
# 戻り値: [ LoraStrategy: 戦略IDと推奨・警告フラグ、判定理由 ]
# エラー: [ ValueError: profileが DatasetProfile でない場合 ]
# 補足: [ 学習の実行・ファイル入出力・GUI表示は行わない純粋関数 ]
# }
def resolve_lora_strategy(profile: DatasetProfile) -> LoraStrategy:
    if not isinstance(profile, DatasetProfile):
        raise ValueError("profileはDatasetProfileで指定してください")

    strategy = _strategy_for_count(profile.image_count)
    reasons: list[str] = [f"画像枚数{profile.image_count}枚のため、戦略は{strategy}です"]

    needs_dedup = profile.duplicate_ratio >= DUPLICATE_RATIO_THRESHOLD
    if needs_dedup:
        reasons.append(
            f"重複率{profile.duplicate_ratio:.2f}が閾値{DUPLICATE_RATIO_THRESHOLD}以上のため、重複除去を推奨します"
        )

    low_diversity = profile.diversity < LOW_DIVERSITY_THRESHOLD
    if low_diversity:
        reasons.append(
            f"多様性{profile.diversity:.2f}が閾値{LOW_DIVERSITY_THRESHOLD}未満のため、偏りを警告します"
        )

    return LoraStrategy(
        strategy=strategy,
        needs_dedup=needs_dedup,
        low_diversity=low_diversity,
        reasons=tuple(reasons),
    )
