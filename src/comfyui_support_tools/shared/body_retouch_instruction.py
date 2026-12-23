from __future__ import annotations

from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    DEFAULT_PRESERVE_TARGETS,
    BodyRetouchIntent,
    BodyRetouchOperation,
    BodyRetouchStrength,
    BodyRetouchTarget,
)

# 部位を画像編集モデルへ渡す英語の名称。
_TARGET_LABEL_EN: dict[BodyRetouchTarget, str] = {
    BodyRetouchTarget.HEIGHT: "height",
    BodyRetouchTarget.SHOULDER_WIDTH: "shoulder width",
    BodyRetouchTarget.BODY_FRAME: "body frame width",
    BodyRetouchTarget.CHEST_VOLUME: "chest volume",
    BodyRetouchTarget.WAIST_WIDTH: "waist width",
    BodyRetouchTarget.LEG_LENGTH: "leg length",
    BodyRetouchTarget.LEG_WIDTH: "leg width",
    BodyRetouchTarget.ARM_LENGTH: "arm length",
    BodyRetouchTarget.ARM_WIDTH: "arm width",
    BodyRetouchTarget.HAND: "hand",
}

# 部位の日本語の名称。利用者への確認表示に使う。
_TARGET_LABEL_JA: dict[BodyRetouchTarget, str] = {
    BodyRetouchTarget.HEIGHT: "身長",
    BodyRetouchTarget.SHOULDER_WIDTH: "肩幅",
    BodyRetouchTarget.BODY_FRAME: "体格（フレームの幅や厚み）",
    BodyRetouchTarget.CHEST_VOLUME: "胸",
    BodyRetouchTarget.WAIST_WIDTH: "ウエスト",
    BodyRetouchTarget.LEG_LENGTH: "脚の長さ",
    BodyRetouchTarget.LEG_WIDTH: "脚の太さ",
    BodyRetouchTarget.ARM_LENGTH: "腕の長さ",
    BodyRetouchTarget.ARM_WIDTH: "腕の太さ",
    BodyRetouchTarget.HAND: "手",
}

# 操作を英語の動詞として表す。修復は別に文を組み立てる。
_OPERATION_VERB_EN: dict[BodyRetouchOperation, str] = {
    BodyRetouchOperation.INCREASE: "Increase",
    BodyRetouchOperation.DECREASE: "Decrease",
    BodyRetouchOperation.LENGTHEN: "Lengthen",
    BodyRetouchOperation.SHORTEN: "Shorten",
}

# 操作の日本語表現。利用者への確認表示に使う。
_OPERATION_JA: dict[BodyRetouchOperation, str] = {
    BodyRetouchOperation.INCREASE: "大きく",
    BodyRetouchOperation.DECREASE: "小さく",
    BodyRetouchOperation.LENGTHEN: "長く",
    BodyRetouchOperation.SHORTEN: "短く",
}

# 強さを英語の副詞として表す。
_STRENGTH_EN: dict[BodyRetouchStrength, str] = {
    BodyRetouchStrength.SUBTLE: "slightly",
    BodyRetouchStrength.MODERATE: "moderately",
    BodyRetouchStrength.STRONG: "noticeably",
}

# 強さの日本語表現。利用者への確認表示に使う。
_STRENGTH_JA: dict[BodyRetouchStrength, str] = {
    BodyRetouchStrength.SUBTLE: "控えめ",
    BodyRetouchStrength.MODERATE: "中程度",
    BodyRetouchStrength.STRONG: "強め",
}

# 保持する非対象領域の英語の名称。ここに無い名称は指定できない。
_PRESERVE_LABEL_EN: dict[str, str] = {
    "identity": "identity",
    "face": "face",
    "hair": "hair",
    "outfit": "outfit",
    "pose": "pose",
    "background": "background",
}


# {
#   責務: [build_structured_instruction: 構造化された編集意図を、画像編集モデルへ渡す英語の指示文へ決定的に組み立てる]
#   処理: [1: 部位と操作の英語名を選ぶ, 2: 修復は強さを含めない文にする, 3: それ以外は操作・部位・強さの文にする, 4: 保持する非対象領域の文を付ける, 5: 指示文と保持文を改行で連結する]
#   引数: [intent: 構造化された編集意図]
#   戻り値: [str: 指示文。同じ意図からは常に同じ文字列を返す]
#   エラー: [ValueError: 保持領域に未対応の名称がある場合]
#   補足: [英語の指示文を使う。日本語の表示には describe_intent_ja を使う]
# }
def build_structured_instruction(intent: BodyRetouchIntent) -> str:
    label = _TARGET_LABEL_EN[intent.target]
    # 修復は書き直しの指示として、強さを含めない
    if intent.operation == BodyRetouchOperation.REPAIR:
        sentence = f"Naturally repair and redraw the character's {label}."
    else:
        verb = _OPERATION_VERB_EN[intent.operation]
        strength = _STRENGTH_EN[intent.strength]
        sentence = f"{verb} the character's {label} {strength}."
    return _join_with_keep_line(sentence, intent.preserve)


# {
#   責務: [build_free_instruction: 範囲付きの自由文の指示を、保持する非対象領域の文と連結して組み立てる]
#   処理: [1: 空白を整えて空でないか確認する, 2: 自由文をそのまま使う, 3: 保持する非対象領域の文を付ける]
#   引数: [text: 利用者が入力した自由文の指示, preserve: 保持する非対象領域の名称（既定は顔・同一性・服装・ポーズ・背景など）]
#   戻り値: [str: 指示文。同じ入力からは常に同じ文字列を返す]
#   エラー: [TypeError: 文字列でない場合, ValueError: 空の指示、または保持領域に未対応の名称がある場合]
#   補足: [自由文は解釈せず、具体的な変形は画像編集モデルに任せる]
# }
def build_free_instruction(text: str, preserve: tuple[str, ...] = DEFAULT_PRESERVE_TARGETS) -> str:
    if not isinstance(text, str):
        raise TypeError("自由文の指示は文字列で指定してください")
    # 空白を1つにまとめ、空の指示を拒否する
    normalized = " ".join(text.split())
    if not normalized:
        raise ValueError("自由文の指示が空です")
    return _join_with_keep_line(normalized, preserve)


# {
#   責務: [describe_intent_ja: 構造化された編集意図を、利用者が確認するための日本語の説明へ変換する]
#   処理: [1: 部位の日本語名を選ぶ, 2: 修復は操作の説明だけにする, 3: それ以外は操作と強さを付ける, 4: 説明文を返す]
#   引数: [intent: 構造化された編集意図]
#   戻り値: [str: 日本語の説明文]
# }
def describe_intent_ja(intent: BodyRetouchIntent) -> str:
    label = _TARGET_LABEL_JA[intent.target]
    if intent.operation == BodyRetouchOperation.REPAIR:
        return f"{label}を自然に修復（書き直し）"
    operation = _OPERATION_JA[intent.operation]
    strength = _STRENGTH_JA[intent.strength]
    return f"{label}を{operation}（強さ: {strength}）"


# {
#   責務: [_join_with_keep_line: 指示文の本体と、保持する非対象領域の文を改行で連結する]
#   処理: [1: 保持領域を検査して重複を除く, 2: 保持領域が無ければ本体だけを返す, 3: 保持領域の文を作る, 4: 本体と改行で連結する]
#   引数: [body: 指示文の本体, preserve: 保持する非対象領域の名称]
#   戻り値: [str: 本体と保持文を連結した指示文]
#   エラー: [ValueError: 保持領域に未対応の名称がある場合]
# }
def _join_with_keep_line(body: str, preserve: tuple[str, ...]) -> str:
    names = _normalize_preserve(preserve)
    if not names:
        return body
    labels = ", ".join(_PRESERVE_LABEL_EN[name] for name in names)
    return f"{body}\nKeep unchanged: {labels}."


# {
#   責務: [_normalize_preserve: 保持領域の名称を検査し、入力の順序を保ったまま重複を除く]
#   処理: [1: 名称が既知か確認する, 2: 初出の順で重複を除く, 3: 結果を返す]
#   引数: [preserve: 保持する非対象領域の名称]
#   戻り値: [tuple[str, ...]: 検査済みで重複の無い名称]
#   エラー: [ValueError: 未対応の名称がある場合]
# }
def _normalize_preserve(preserve: tuple[str, ...]) -> tuple[str, ...]:
    names: list[str] = []
    for name in preserve:
        if name not in _PRESERVE_LABEL_EN:
            raise ValueError(f"未対応の保持領域です: {name}")
        if name not in names:
            names.append(name)
    return tuple(names)
