"""Expression Retouch の表情プリセット・表情パラメータ・表情強度（純粋ロジック）。

画像生成や顔検出を呼ばず、表情の目標値を決定的に計算する純粋ロジック。
表情は中立（neutral）からの補間として表し、強度 0 で中立、強度 1 でプリセットそのものになる。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

# 表情プリセット名。Issue #353 の最低限の一覧に対応する。
PRESET_NEUTRAL = "neutral"
PRESET_SLIGHT_SMILE = "slight_smile"
PRESET_SMILE = "smile"
PRESET_LAUGH = "laugh"
PRESET_ANGRY = "angry"
PRESET_SAD = "sad"
PRESET_CRYING = "crying"
PRESET_SURPRISED = "surprised"
PRESET_EMBARRASSED = "embarrassed"
PRESET_WORRIED = "worried"
PRESET_SLEEPY = "sleepy"
PRESET_WINK_LEFT = "wink_left"
PRESET_WINK_RIGHT = "wink_right"
PRESET_SMIRK = "smirk"
PRESET_SHOUT = "shout"
PRESET_NAMES = (
    PRESET_NEUTRAL,
    PRESET_SLIGHT_SMILE,
    PRESET_SMILE,
    PRESET_LAUGH,
    PRESET_ANGRY,
    PRESET_SAD,
    PRESET_CRYING,
    PRESET_SURPRISED,
    PRESET_EMBARRASSED,
    PRESET_WORRIED,
    PRESET_SLEEPY,
    PRESET_WINK_LEFT,
    PRESET_WINK_RIGHT,
    PRESET_SMIRK,
    PRESET_SHOUT,
)

# 自然文の強度修飾語。slight は強度を半分にし、それ以外は既定の 1.0 のままにする。
SLIGHT_INTENSITY = 0.5
DEFAULT_INTENSITY = 1.0
MAX_PROMPT_LENGTH = 200

# パラメータの許容範囲（最小・最大）と中立値。表情パラメータの正本はここにある。
PARAMETER_SPECS: dict[str, tuple[float, float, float]] = {
    "smile_strength": (-1.0, 1.0, 0.0),
    "mouth_open": (0.0, 1.0, 0.0),
    "mouth_asymmetry": (-1.0, 1.0, 0.0),
    "eye_openness_left": (0.0, 1.0, 1.0),
    "eye_openness_right": (0.0, 1.0, 1.0),
    "eyebrow_raise_left": (-1.0, 1.0, 0.0),
    "eyebrow_raise_right": (-1.0, 1.0, 0.0),
    "eyebrow_inward": (0.0, 1.0, 0.0),
    "blush_strength": (0.0, 1.0, 0.0),
    "tear_strength": (0.0, 1.0, 0.0),
    "gaze_x": (-1.0, 1.0, 0.0),
    "gaze_y": (-1.0, 1.0, 0.0),
}


# {
#   責務: [validate_number: 数値入力の型・有限性・範囲を検証する]
#   処理: [
#     1: bool と非数を拒否する
#     2: 非有限値を拒否する
#     3: 範囲外を拒否する
#   ]
#   引数: [name: 検証対象の名前, value: 検証する値, low: 下限, high: 上限]
#   戻り値: []
#   エラー: [ValueError: 型・有限性・範囲のいずれかが不正な場合]
# }
def validate_number(name: str, value: object, low: float, high: float) -> None:
    # bool は int の下位型なので、数値として扱わず先に除外する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    if not low <= value <= high:
        raise ValueError(f"{name} は {low} 以上 {high} 以下で指定してください")


# {
#   責務: [ExpressionParameters: 表情の目標値（口・目・眉・頬・涙・視線）を保持し、範囲を検証する]
#   フィールド: [
#     smile_strength: 口角の上下（正は笑顔、負は口角を下げる表情）
#     mouth_open: 口の開き具合（0は閉じ、1は大きく開く）
#     mouth_asymmetry: 口の左右差（正は画像上で右側、負は左側へ寄せる）
#     eye_openness_left: 画像上で左側の目の開き（0は閉じ、1は開き切り）
#     eye_openness_right: 画像上で右側の目の開き（0は閉じ、1は開き切り）
#     eyebrow_raise_left: 左眉の上下（正は上げ、負は下げる）
#     eyebrow_raise_right: 右眉の上下（正は上げ、負は下げる）
#     eyebrow_inward: 眉の内寄せ（0は無し、1は強く寄せる）
#     blush_strength: 頬の赤み（0は無し、1は強い）
#     tear_strength: 涙の量（0は無し、1は多い）
#     gaze_x: 視線の左右オフセット（負は画像上で左、正は右）
#     gaze_y: 視線の上下オフセット（負は下、正は上）
#   ]
#   処理: [
#     1: 各フィールドを PARAMETER_SPECS の範囲で検証する
#   ]
#   エラー: [ValueError: 型が不正、非有限、または範囲外の値がある場合]
# }
@dataclass(frozen=True)
class ExpressionParameters:
    smile_strength: float = 0.0
    mouth_open: float = 0.0
    mouth_asymmetry: float = 0.0
    eye_openness_left: float = 1.0
    eye_openness_right: float = 1.0
    eyebrow_raise_left: float = 0.0
    eyebrow_raise_right: float = 0.0
    eyebrow_inward: float = 0.0
    blush_strength: float = 0.0
    tear_strength: float = 0.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0

    # {
    #   責務: [__post_init__: 生成直後に全パラメータの型と範囲を検証する]
    #   処理: [
    #     1: PARAMETER_SPECS の各名前について、フィールド値を取り出す
    #     2: 型・有限性・範囲を validate_number で検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかのパラメータが不正な場合]
    # }
    def __post_init__(self) -> None:
        for name, (low, high, _neutral) in PARAMETER_SPECS.items():
            validate_number(name, getattr(self, name), low, high)


# {
#   責務: [_PRESET_TABLE: 各表情プリセットの目標パラメータを定義する]
#   処理: [
#     1: 中立からの差分だけを指定し、未指定の項目は中立値とする
#   ]
#   戻り値: [プリセット名から ExpressionParameters への対応表]
# }
_PRESET_TABLE: dict[str, ExpressionParameters] = {
    PRESET_NEUTRAL: ExpressionParameters(),
    PRESET_SLIGHT_SMILE: ExpressionParameters(smile_strength=0.3, mouth_open=0.05),
    PRESET_SMILE: ExpressionParameters(
        smile_strength=0.7, mouth_open=0.15, eye_openness_left=0.8, eye_openness_right=0.8
    ),
    PRESET_LAUGH: ExpressionParameters(
        smile_strength=1.0,
        mouth_open=0.8,
        eye_openness_left=0.4,
        eye_openness_right=0.4,
        eyebrow_raise_left=0.2,
        eyebrow_raise_right=0.2,
    ),
    PRESET_ANGRY: ExpressionParameters(
        smile_strength=0.0,
        mouth_open=0.1,
        eye_openness_left=0.8,
        eye_openness_right=0.8,
        eyebrow_raise_left=-0.7,
        eyebrow_raise_right=-0.7,
        eyebrow_inward=0.8,
    ),
    PRESET_SAD: ExpressionParameters(
        smile_strength=-0.5,
        eye_openness_left=0.7,
        eye_openness_right=0.7,
        eyebrow_raise_left=0.4,
        eyebrow_raise_right=0.4,
        eyebrow_inward=0.3,
        tear_strength=0.3,
    ),
    PRESET_CRYING: ExpressionParameters(
        smile_strength=-0.7,
        mouth_open=0.4,
        eye_openness_left=0.3,
        eye_openness_right=0.3,
        eyebrow_raise_left=0.5,
        eyebrow_raise_right=0.5,
        eyebrow_inward=0.3,
        blush_strength=0.2,
        tear_strength=1.0,
    ),
    PRESET_SURPRISED: ExpressionParameters(
        mouth_open=0.6,
        eye_openness_left=1.0,
        eye_openness_right=1.0,
        eyebrow_raise_left=0.9,
        eyebrow_raise_right=0.9,
    ),
    PRESET_EMBARRASSED: ExpressionParameters(
        smile_strength=0.2,
        eye_openness_left=0.6,
        eye_openness_right=0.6,
        eyebrow_raise_left=0.2,
        eyebrow_raise_right=0.2,
        blush_strength=0.9,
        gaze_x=-0.4,
    ),
    PRESET_WORRIED: ExpressionParameters(
        smile_strength=-0.3,
        mouth_open=0.1,
        eyebrow_raise_left=0.6,
        eyebrow_raise_right=0.6,
        eyebrow_inward=0.5,
        eye_openness_left=0.9,
        eye_openness_right=0.9,
    ),
    PRESET_SLEEPY: ExpressionParameters(
        smile_strength=0.1,
        mouth_open=0.1,
        eye_openness_left=0.2,
        eye_openness_right=0.2,
        eyebrow_raise_left=-0.1,
        eyebrow_raise_right=-0.1,
    ),
    PRESET_WINK_LEFT: ExpressionParameters(
        smile_strength=0.5,
        eye_openness_left=0.0,
        eye_openness_right=1.0,
    ),
    PRESET_WINK_RIGHT: ExpressionParameters(
        smile_strength=0.5,
        eye_openness_left=1.0,
        eye_openness_right=0.0,
    ),
    PRESET_SMIRK: ExpressionParameters(
        smile_strength=0.4,
        mouth_asymmetry=0.6,
        eyebrow_raise_left=0.3,
    ),
    PRESET_SHOUT: ExpressionParameters(
        smile_strength=-0.2,
        mouth_open=1.0,
        eye_openness_left=0.5,
        eye_openness_right=0.5,
        eyebrow_raise_left=0.5,
        eyebrow_raise_right=0.5,
        eyebrow_inward=0.4,
    ),
}


# {
#   責務: [get_preset: プリセット名から表情の目標パラメータを取得する]
#   処理: [
#     1: 名前が既知のプリセットか確認する
#     2: 対応する ExpressionParameters を返す
#   ]
#   引数: [name: プリセット名（PRESET_NAMES のいずれか）]
#   戻り値: [プリセットの目標パラメータ]
#   エラー: [ValueError: 未知のプリセット名の場合]
# }
def get_preset(name: str) -> ExpressionParameters:
    if name not in _PRESET_TABLE:
        raise ValueError(f"未知の表情プリセットです: {name!r}")
    return _PRESET_TABLE[name]


# {
#   責務: [interpolate_from_neutral: 中立から目標値への線形補間で表情強度を適用する]
#   処理: [
#     1: 強度が 0 以上 1 以下か検証する
#     2: 各項目を中立値と目標値の間で補間する
#   ]
#   引数: [params: 目標の表情パラメータ, intensity: 表情強度]
#   戻り値: [強度適用後の ExpressionParameters]
#   エラー: [ValueError: 強度が範囲外または非数の場合]
# }
def interpolate_from_neutral(
    params: ExpressionParameters, intensity: float
) -> ExpressionParameters:
    validate_number("intensity", intensity, 0.0, 1.0)
    values: dict[str, float] = {}
    for name, (_low, _high, neutral) in PARAMETER_SPECS.items():
        target_value = getattr(params, name)
        # 中立値を起点に、強度に比例して目標値へ近づける
        values[name] = neutral + (target_value - neutral) * intensity
    return ExpressionParameters(**values)


# {
#   責務: [changed_parameters: 中立値と異なる項目名を定義順で返す]
#   処理: [
#     1: 各項目の値を中立値と比べる
#   ]
#   引数: [params: 判定対象の表情パラメータ]
#   戻り値: [変化している項目名のタプル]
# }
def changed_parameters(params: ExpressionParameters) -> tuple[str, ...]:
    changed: list[str] = []
    for name, (_low, _high, neutral) in PARAMETER_SPECS.items():
        if getattr(params, name) != neutral:
            changed.append(name)
    return tuple(changed)


# {
#   責務: [ExpressionTarget: 表情プリセット・表情強度・元の自然文を保持する]
#   フィールド: [
#     preset: 表情プリセット名（PRESET_NAMES のいずれか）
#     intensity: 表情強度（0 以上 1 以下）
#     raw_text: 自然文から変換した場合の元の文（プリセット指定では空文字）
#   ]
#   処理: [
#     1: プリセット名・強度・元の文の長さを検証する
#     2: parameters() で強度を適用した目標パラメータを返す
#   ]
#   エラー: [ValueError: プリセット名、強度、または文字数が不正な場合]
# }
@dataclass(frozen=True)
class ExpressionTarget:
    preset: str
    intensity: float = DEFAULT_INTENSITY
    raw_text: str = ""

    # {
    #   責務: [__post_init__: 生成直後にプリセット名・強度・元の文を検証する]
    #   処理: [
    #     1: preset が既知のプリセット名か検証する
    #     2: intensity が 0 以上 1 以下の数値か検証する
    #     3: raw_text が上限文字数以内か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.preset not in PRESET_NAMES:
            raise ValueError(f"未知の表情プリセットです: {self.preset!r}")
        validate_number("intensity", self.intensity, 0.0, 1.0)
        if not isinstance(self.raw_text, str) or len(self.raw_text) > MAX_PROMPT_LENGTH:
            raise ValueError(f"raw_text は {MAX_PROMPT_LENGTH} 文字以内の文字列で指定してください")

    # {
    #   責務: [parameters: プリセットに表情強度を適用した目標パラメータを返す]
    #   処理: [
    #     1: preset に対応するプリセットを取得する
    #     2: intensity で中立からの補間を行う
    #   ]
    #   引数: []
    #   戻り値: [強度適用後の ExpressionParameters]
    # }
    def parameters(self) -> ExpressionParameters:
        return interpolate_from_neutral(get_preset(self.preset), self.intensity)


# 自然文の表情キーワードと、対応するプリセットの対応表。
# 長い句を優先するため、判定時は開始位置が早い順、同じ位置なら長い句を選ぶ。
_PROMPT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("neutral", PRESET_NEUTRAL),
    ("slight smile", PRESET_SLIGHT_SMILE),
    ("smiling", PRESET_SMILE),
    ("smile", PRESET_SMILE),
    ("happy", PRESET_SMILE),
    ("laugh", PRESET_LAUGH),
    ("laughing", PRESET_LAUGH),
    ("grin", PRESET_LAUGH),
    ("angry", PRESET_ANGRY),
    ("anger", PRESET_ANGRY),
    ("mad", PRESET_ANGRY),
    ("furious", PRESET_ANGRY),
    ("sad", PRESET_SAD),
    ("unhappy", PRESET_SAD),
    ("crying", PRESET_CRYING),
    ("cry", PRESET_CRYING),
    ("weeping", PRESET_CRYING),
    ("surprised", PRESET_SURPRISED),
    ("surprise", PRESET_SURPRISED),
    ("shocked", PRESET_SURPRISED),
    ("embarrassed", PRESET_EMBARRASSED),
    ("blushing", PRESET_EMBARRASSED),
    ("worried", PRESET_WORRIED),
    ("worry", PRESET_WORRIED),
    ("anxious", PRESET_WORRIED),
    ("sleepy", PRESET_SLEEPY),
    ("drowsy", PRESET_SLEEPY),
    ("wink left", PRESET_WINK_LEFT),
    ("left wink", PRESET_WINK_LEFT),
    ("wink right", PRESET_WINK_RIGHT),
    ("right wink", PRESET_WINK_RIGHT),
    # 側が無い wink は、画像上で右側の目を閉じるプリセットとして扱う（既定値）
    ("wink", PRESET_WINK_RIGHT),
    ("smirk", PRESET_SMIRK),
    ("smug", PRESET_SMIRK),
    ("shout", PRESET_SHOUT),
    ("shouting", PRESET_SHOUT),
    ("yell", PRESET_SHOUT),
    ("yelling", PRESET_SHOUT),
)

# 自然文で強度を弱める修飾語。
_SLIGHT_PATTERN = re.compile(r"(?<![a-z])slight(?![a-z])")


# {
#   責務: [_phrase_pattern: 空白とハイフンの揺れを許す句の正規表現を作る]
#   処理: [
#     1: 単語ごとにエスケープして連結し、区切りを空白またはハイフンにする
#     2: 前後が英字でない位置に限定する
#   ]
#   引数: [phrase: 英語のキーワード句（小文字）]
#   戻り値: [句に一致する正規表現パターン]
# }
def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    # 空白の部分を「空白またはハイフン」の揺れに置き換えて、wink-left なども一致させる
    # 単語ごとにエスケープしてから連結し、区切りは空白またはハイフンに一致させる
    body = r"[\s\-]+".join(re.escape(word) for word in phrase.split(" "))
    return re.compile(rf"(?<![a-z]){body}(?![a-z])")


# {
#   責務: [parse_expression_prompt: 英語の自然文を ExpressionTarget へ変換する]
#   処理: [
#     1: 文字列であり空でなく、上限文字数以内か検証する
#     2: 小文字化し、表情キーワードの一致位置を集める
#     3: 最も早く現れる句（同位置なら長い句）をプリセットとして選ぶ
#     4: slight があれば強度を SLIGHT_INTENSITY にする
#   ]
#   引数: [text: 自然文の表情指示（例: "sad expression with teary eyes"）]
#   戻り値: [変換された ExpressionTarget（raw_text に元の文を保持する）]
#   エラー: [ValueError: 文字列でない、空、長すぎる、または表情を判定できない場合]
# }
def parse_expression_prompt(text: str) -> ExpressionTarget:
    if not isinstance(text, str):
        raise ValueError("自然文は文字列で指定してください")
    stripped = text.strip()
    if not stripped:
        raise ValueError("自然文が空です")
    if len(stripped) > MAX_PROMPT_LENGTH:
        raise ValueError(f"自然文は {MAX_PROMPT_LENGTH} 文字以内で指定してください")

    lowered = stripped.lower()
    # (開始位置, -句の長さ, プリセット名) の候補を集める
    candidates: list[tuple[int, int, str]] = []
    for phrase, preset in _PROMPT_KEYWORDS:
        for match in _phrase_pattern(phrase).finditer(lowered):
            candidates.append((match.start(), -len(phrase), preset))
    if not candidates:
        raise ValueError("自然文から表情を判定できません")

    # 早い位置、同位置なら長い句を優先する
    _start, _neg_length, preset = min(candidates)
    intensity = SLIGHT_INTENSITY if _SLIGHT_PATTERN.search(lowered) else DEFAULT_INTENSITY
    if preset == PRESET_SLIGHT_SMILE:
        # slight smile 自体が弱い表情なので、強度は既定値のままにする
        intensity = DEFAULT_INTENSITY
    return ExpressionTarget(preset=preset, intensity=intensity, raw_text=stripped)
