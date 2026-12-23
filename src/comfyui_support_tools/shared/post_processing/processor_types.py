"""生成後処理パイプラインの共通データ型（処理器の定義・検出領域・処理結果）。

画像処理や外部モデルを呼ばず、値の型・範囲・組み合わせだけを検証する純粋ロジック。
処理段階の順序は STAGE_ORDER で固定し、処理器を追加するときは定義を1つ足すだけにする。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

# 処理段階（この順で実行する）。破綻検査 → 領域検出 → 加工 → 形式変換・保存。
STAGE_INSPECTION = "inspection"
STAGE_DETECTION = "detection"
STAGE_TRANSFORM = "transform"
STAGE_OUTPUT = "output"
STAGE_ORDER: tuple[str, ...] = (STAGE_INSPECTION, STAGE_DETECTION, STAGE_TRANSFORM, STAGE_OUTPUT)

# 処理結果の状態。applied=適用、skipped=対象外、rejected=破綻などで隔離、failed=処理失敗。
STATUS_APPLIED = "applied"
STATUS_SKIPPED = "skipped"
STATUS_REJECTED = "rejected"
STATUS_FAILED = "failed"
RESULT_STATUSES = frozenset({STATUS_APPLIED, STATUS_SKIPPED, STATUS_REJECTED, STATUS_FAILED})
# 失敗理由の記録が必須の状態
STATUSES_REQUIRING_REASON = frozenset({STATUS_REJECTED, STATUS_FAILED})

# 処理器名は小文字英字で始まる識別子に限る（ログ・metadataのキーとして使うため）
PROCESSOR_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
LABEL_MAX_LENGTH = 64


# {
#   責務: [_is_int: 真偽値を除いた整数か判定する]
#   処理: [1: boolではないintかを確認する]
#   引数: [value: 検査する値]
#   戻り値: [result: 整数ならtrue]
# }
def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# {
#   責務: [_is_real_number: 真偽値を除く有限の実数か判定する]
#   処理: [1: boolを除外する, 2: int/floatかつ有限かを確認する]
#   引数: [value: 検査する値]
#   戻り値: [result: 有限の実数ならtrue]
# }
def _is_real_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
#   責務: [_is_valid_name: 処理器名が識別子の形式か判定する]
#   処理: [1: strかを確認する, 2: 識別子パターンに全体一致するか確認する]
#   引数: [value: 検査する値]
#   戻り値: [result: 有効な処理器名ならtrue]
# }
def _is_valid_name(value: Any) -> bool:
    return isinstance(value, str) and PROCESSOR_NAME_PATTERN.fullmatch(value) is not None


# {
#   責務: [ProcessorSpec: 生成後処理の1処理器の定義（名前・段階・ON/OFF・依存先）を表す]
#   フィールド: [
#     name: 処理器名（小文字英字で始まる識別子。ログとmetadataのキーになる）
#     stage: 所属する処理段階（STAGE_ORDER の値）
#     enabled: ON/OFF。OFFの処理器は実行計画に含めない
#     requires: 先に実行されている必要がある処理器名の列
#   ]
#   処理: [
#     1: 処理器名を識別子の形式で検証する
#     2: 処理段階が既知の値か検証する
#     3: enabledがboolか検証する
#     4: requiresを列に正規化し、名前・重複・自己参照を検証する
#   ]
#   エラー: [ValueError: 名前・段階・依存先のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class ProcessorSpec:
    name: str
    stage: str
    enabled: bool = True
    requires: tuple[str, ...] = field(default_factory=tuple)

    # {
    #   責務: [__post_init__: 生成直後に処理器定義の値を検証し、依存先をtupleに正規化する]
    #   処理: [
    #     1: nameが識別子の形式か検証する
    #     2: stageが既知の処理段階か検証する
    #     3: enabledがboolか検証する
    #     4: requiresを列に正規化し、名前・重複・自己参照を検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not _is_valid_name(self.name):
            raise ValueError("処理器名は小文字英字で始まる英数字とアンダースコアで指定してください")
        if self.stage not in STAGE_ORDER:
            raise ValueError(f"未知の処理段階です: {self.stage!r}")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled は bool で指定してください")
        if not isinstance(self.requires, (list, tuple)):
            raise ValueError("requires は処理器名の列で指定してください")
        requires = tuple(self.requires)
        for required_name in requires:
            if not _is_valid_name(required_name):
                raise ValueError(f"依存先の処理器名が不正です: {required_name!r}")
            if required_name == self.name:
                raise ValueError("処理器は自分自身を依存先にできません")
        if len(set(requires)) != len(requires):
            raise ValueError("requires に同じ処理器名が重複しています")
        # 不変オブジェクトとして扱えるよう、依存先はlistからtupleへ正規化する
        object.__setattr__(self, "requires", requires)


# {
#   責務: [DetectedRegion: 検出された矩形領域（座標・ラベル・信頼度）を表す]
#   フィールド: [
#     x: 左上のx座標（0以上の整数）
#     y: 左上のy座標（0以上の整数）
#     width: 幅（1以上の整数）
#     height: 高さ（1以上の整数）
#     label: 領域の種類を表す任意のラベル（64文字以内）
#     score: 検出の信頼度（0以上1以下）。不明ならNone
#   ]
#   処理: [
#     1: 座標と寸法の型と範囲を検証する
#     2: ラベルの型と長さを検証する
#     3: 信頼度が指定されていれば範囲を検証する
#   ]
#   エラー: [ValueError: 座標・寸法・ラベル・信頼度のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class DetectedRegion:
    x: int
    y: int
    width: int
    height: int
    label: str = ""
    score: float | None = None

    # {
    #   責務: [__post_init__: 生成直後に領域の座標・寸法・ラベル・信頼度を検証する]
    #   処理: [
    #     1: x・yが0以上の整数か検証する
    #     2: width・heightが1以上の整数か検証する
    #     3: labelが文字列で上限内か検証する
    #     4: scoreがNoneまたは0〜1の有限の数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not _is_int(self.x) or self.x < 0:
            raise ValueError("x は 0 以上の整数で指定してください")
        if not _is_int(self.y) or self.y < 0:
            raise ValueError("y は 0 以上の整数で指定してください")
        if not _is_int(self.width) or self.width < 1:
            raise ValueError("width は 1 以上の整数で指定してください")
        if not _is_int(self.height) or self.height < 1:
            raise ValueError("height は 1 以上の整数で指定してください")
        if not isinstance(self.label, str) or len(self.label) > LABEL_MAX_LENGTH:
            raise ValueError(f"label は {LABEL_MAX_LENGTH} 文字以内の文字列で指定してください")
        if self.score is not None:
            if not _is_real_number(self.score) or not 0 <= self.score <= 1:
                raise ValueError("score は 0 以上 1 以下の数で指定してください")

    # {
    #   責務: [to_metadata: 領域をログ・metadata用の辞書へ変換する]
    #   処理: [1: 座標・寸法・ラベル・信頼度を辞書に詰める]
    #   引数: []
    #   戻り値: [metadata: JSONへ直列化できる辞書]
    # }
    def to_metadata(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "label": self.label,
            "score": None if self.score is None else float(self.score),
        }


# {
#   責務: [ProcessorResult: 1処理器の実行結果（状態・理由・検出領域）を表す]
#   フィールド: [
#     processor_name: 結果を出した処理器名
#     status: 処理結果の状態（RESULT_STATUSES の値）
#     reason: rejected/failed の失敗理由。その他は空文字でもよい
#     regions: 検出された領域の列（DetectedRegion）
#   ]
#   処理: [
#     1: 処理器名と状態が既知の値か検証する
#     2: rejected/failedに理由があるか検証する
#     3: skippedに領域が無いか検証する
#     4: regionsを列に正規化し、各要素の型を検証する
#   ]
#   エラー: [ValueError: 名前・状態・理由・領域のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class ProcessorResult:
    processor_name: str
    status: str
    reason: str = ""
    regions: tuple[DetectedRegion, ...] = field(default_factory=tuple)

    # {
    #   責務: [__post_init__: 生成直後に処理結果の整合性（状態・理由・領域）を検証する]
    #   処理: [
    #     1: processor_nameが識別子の形式か検証する
    #     2: statusが既知の状態か検証する
    #     3: reasonが文字列で、rejected/failedでは空でないことを確認する
    #     4: regionsを列に正規化し、skippedで領域を持たないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正、または整合しない場合]
    # }
    def __post_init__(self) -> None:
        if not _is_valid_name(self.processor_name):
            raise ValueError("processor_name は処理器名の形式で指定してください")
        if self.status not in RESULT_STATUSES:
            raise ValueError(f"未知の処理結果の状態です: {self.status!r}")
        if not isinstance(self.reason, str):
            raise ValueError("reason は文字列で指定してください")
        if self.status in STATUSES_REQUIRING_REASON and not self.reason.strip():
            raise ValueError(f"{self.status} の結果には理由が必要です")
        if not isinstance(self.regions, (list, tuple)):
            raise ValueError("regions は DetectedRegion の列で指定してください")
        regions = tuple(self.regions)
        for region in regions:
            if not isinstance(region, DetectedRegion):
                raise ValueError("regions の要素は DetectedRegion で指定してください")
        if self.status == STATUS_SKIPPED and regions:
            raise ValueError("skipped の結果は領域を持てません")
        # 不変オブジェクトとして扱えるよう、領域はlistからtupleへ正規化する
        object.__setattr__(self, "regions", regions)

    # {
    #   責務: [to_metadata: 処理結果をログ・metadata用の辞書へ変換する]
    #   処理: [1: 処理器名・状態・理由を詰める, 2: 領域をそれぞれ辞書へ変換する]
    #   引数: []
    #   戻り値: [metadata: JSONへ直列化できる辞書]
    # }
    def to_metadata(self) -> dict[str, Any]:
        return {
            "processor": self.processor_name,
            "status": self.status,
            "reason": self.reason,
            "regions": [region.to_metadata() for region in self.regions],
        }
