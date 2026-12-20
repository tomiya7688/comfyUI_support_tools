from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# {
#   責務: [BodyRetouchTarget: 体型・手の局所編集で対象にする部位を列挙する]
#   フィールド: [HEIGHT: 身長, SHOULDER_WIDTH: 肩幅, BODY_FRAME: 体格・フレームの幅や厚み, CHEST_VOLUME: 胸の量感, WAIST_WIDTH: ウエストの幅, LEG_LENGTH: 脚の長さ, LEG_WIDTH: 脚の太さ, ARM_LENGTH: 腕の長さ, ARM_WIDTH: 腕の太さ, HAND: 手の修復]
# }
class BodyRetouchTarget(str, Enum):
    HEIGHT = "height"
    SHOULDER_WIDTH = "shoulder_width"
    BODY_FRAME = "body_frame"
    CHEST_VOLUME = "chest_volume"
    WAIST_WIDTH = "waist_width"
    LEG_LENGTH = "leg_length"
    LEG_WIDTH = "leg_width"
    ARM_LENGTH = "arm_length"
    ARM_WIDTH = "arm_width"
    HAND = "hand"


# {
#   責務: [BodyRetouchOperation: 部位に対して行う操作の方向を列挙する]
#   フィールド: [INCREASE: 大きく・広く・太く, DECREASE: 小さく・狭く・細く, LENGTHEN: 長く, SHORTEN: 短く, REPAIR: 書き直し・自然な修復]
# }
class BodyRetouchOperation(str, Enum):
    INCREASE = "increase"
    DECREASE = "decrease"
    LENGTHEN = "lengthen"
    SHORTEN = "shorten"
    REPAIR = "repair"


# {
#   責務: [BodyRetouchStrength: 変形の強さを段階で表す]
#   フィールド: [SUBTLE: 控えめ（既定）, MODERATE: 中程度, STRONG: 強め]
# }
class BodyRetouchStrength(str, Enum):
    SUBTLE = "subtle"
    MODERATE = "moderate"
    STRONG = "strong"


# 既定で保持する非対象領域。顔・同一性・服装・ポーズ・背景を変更しない前提を表す。
DEFAULT_PRESERVE_TARGETS: tuple[str, ...] = (
    "identity",
    "face",
    "hair",
    "outfit",
    "pose",
    "background",
)


# {
#   責務: [BodyRetouchIntent: 1つの編集意図をbackendに依存しない構造化要求として表す]
#   フィールド: [target: 対象部位, operation: 操作, strength: 強さ（既定subtle）, source_clause: 元になった指示の節, preserve: 保持する非対象領域]
# }
@dataclass(frozen=True)
class BodyRetouchIntent:
    target: BodyRetouchTarget
    operation: BodyRetouchOperation
    strength: BodyRetouchStrength = BodyRetouchStrength.SUBTLE
    source_clause: str = ""
    preserve: tuple[str, ...] = DEFAULT_PRESERVE_TARGETS


# {
#   責務: [BodyRetouchParseResult: 指示文の解析結果と、確認が必要かどうかを表す]
#   フィールド: [intents: 解釈できた編集意図, warnings: 利用者へ示す注意文, unresolved_clauses: 解釈できなかった節, needs_confirmation: 適用前に利用者の確認・修正が必要か]
# }
@dataclass(frozen=True)
class BodyRetouchParseResult:
    intents: tuple[BodyRetouchIntent, ...] = ()
    warnings: tuple[str, ...] = ()
    unresolved_clauses: tuple[str, ...] = ()
    needs_confirmation: bool = False
