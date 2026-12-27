from __future__ import annotations

import math
from dataclasses import dataclass

# LoRA適用強度として受け付ける最小値
MIN_INPUT_WEIGHT = 0.0
# LoRA適用強度として受け付ける最大値（これを超える指定は拒否する）
MAX_INPUT_WEIGHT = 2.0
# 画質指標として受け付ける最小値
MIN_QUALITY_SCORE = 0.0
# 画質指標として受け付ける最大値
MAX_QUALITY_SCORE = 1.0
# 画質指標がこの値以上なら、適用強度の上限を通常時の標準値に保つ
QUALITY_THRESHOLD = 0.7
# 画質が十分な時の適用強度の上限
SAFE_WEIGHT_CAP = 1.0
# 画質が低い時でも適用強度の上限をこの値より下げない
MIN_WEIGHT_CAP = 0.2
# 上限値の小数桁数（浮動小数点の表現誤差を除き、結果を決定的にするための丸め桁）
_CAP_DECIMALS = 2


# {
# 責務: [ _check_real: 値がbooleanでないint・floatかを検証する ]
# 処理: [ 1: boolを拒否する, 2: int・float以外を拒否する ]
# 引数: [ value: 検証する値, name: エラーメッセージに出す引数名 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正な場合 ]
# }
def _check_real(value: object, name: str) -> None:
    # bool は int の派生型なので、先に除外する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")


# {
# 責務: [ validate_weight: LoRA適用強度が許容範囲の有限な数値かを検証する ]
# 処理: [ 1: 数値型かを確認する, 2: NaN・無限大を拒否する, 3: MIN_INPUT_WEIGHTからMAX_INPUT_WEIGHTの範囲かを確認する ]
# 引数: [ weight: 検証するLoRA適用強度 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def validate_weight(weight: float) -> None:
    _check_real(weight, "weight")
    if not math.isfinite(weight):
        raise ValueError("weightは有限な数値で指定してください")
    if not MIN_INPUT_WEIGHT <= weight <= MAX_INPUT_WEIGHT:
        raise ValueError(
            f"weightは{MIN_INPUT_WEIGHT}〜{MAX_INPUT_WEIGHT}の範囲で指定してください: {weight}"
        )


# {
# 責務: [ validate_quality_score: 外部から与えられた画質指標が許容範囲の有限な数値かを検証する ]
# 処理: [ 1: 数値型かを確認する, 2: NaN・無限大を拒否する, 3: MIN_QUALITY_SCOREからMAX_QUALITY_SCOREの範囲かを確認する ]
# 引数: [ quality_score: 検証する画質指標（0.0が最低、1.0が最高） ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# 補足: [ 画質指標の算出方法はこのモジュールの対象外で、呼び出し元が数値として与える ]
# }
def validate_quality_score(quality_score: float) -> None:
    _check_real(quality_score, "quality_score")
    if not math.isfinite(quality_score):
        raise ValueError("quality_scoreは有限な数値で指定してください")
    if not MIN_QUALITY_SCORE <= quality_score <= MAX_QUALITY_SCORE:
        raise ValueError(
            f"quality_scoreは{MIN_QUALITY_SCORE}〜{MAX_QUALITY_SCORE}の範囲で指定してください: {quality_score}"
        )


# {
# 責務: [ compute_weight_cap: 画質指標からLoRA適用強度の上限を決定的に求める ]
# 処理: [ 1: 画質指標を検証する, 2: 画質指標がQUALITY_THRESHOLD以上なら上限をSAFE_WEIGHT_CAPにする, 3: それ未満なら画質に比例して下げ、MIN_WEIGHT_CAPを下限にする, 4: 上限を小数桁_CAP_DECIMALSで丸める ]
# 引数: [ quality_score: 外部から与える画質指標（0.0〜1.0） ]
# 戻り値: [ float: LoRA適用強度の上限（MIN_WEIGHT_CAP以上SAFE_WEIGHT_CAP以下） ]
# エラー: [ ValueError: 画質指標が型または範囲として不正な場合 ]
# 補足: [ 同じ画質指標には常に同じ上限を返す ]
# }
def compute_weight_cap(quality_score: float) -> float:
    validate_quality_score(quality_score)
    if quality_score >= QUALITY_THRESHOLD:
        return SAFE_WEIGHT_CAP
    # 画質がしきい値未満の時は、しきい値に対する比率で上限を下げる
    scaled = SAFE_WEIGHT_CAP * quality_score / QUALITY_THRESHOLD
    return round(max(MIN_WEIGHT_CAP, scaled), _CAP_DECIMALS)


# {
# 責務: [ QualityGuardSuggestion: LoRA適用強度の抑制提案を保持する不変の結果 ]
# フィールド: [ original_weight: 入力の適用強度, quality_score: 入力の画質指標, cap: 算出した適用強度の上限, suggested_weight: 上限で抑えた提案強度, reduced: 提案強度を入力より下げたかどうか ]
# 処理: [ 1: 生成時に各値を保持する ]
# 補足: [ 生成後は変更できない（frozen）。提案の計算はsuggest_lora_weightが行う ]
# }
@dataclass(frozen=True)
class QualityGuardSuggestion:
    original_weight: float
    quality_score: float
    cap: float
    suggested_weight: float
    reduced: bool


# {
# 責務: [ suggest_lora_weight: LoRA適用強度を画質指標に応じた上限で抑える提案を作る ]
# 処理: [ 1: 適用強度を検証する, 2: 画質指標から上限を求める, 3: 適用強度と上限の小さい方を提案強度にする, 4: 提案強度が入力より下がったかを記録して結果を返す ]
# 引数: [ weight: LoRA適用強度（0.0〜2.0）, quality_score: 外部から与える画質指標（0.0〜1.0） ]
# 戻り値: [ QualityGuardSuggestion: 入力・上限・提案強度・減少の有無を含む不変の結果 ]
# エラー: [ ValueError: 適用強度または画質指標が型・範囲として不正な場合 ]
# 副作用: [ なし ]
# 補足: [ 推論・GUI・I/Oを行わない純粋関数。同じ入力には常に同じ結果を返す ]
# }
def suggest_lora_weight(weight: float, quality_score: float) -> QualityGuardSuggestion:
    validate_weight(weight)
    cap = compute_weight_cap(quality_score)
    suggested = min(float(weight), cap)
    return QualityGuardSuggestion(
        original_weight=float(weight),
        quality_score=float(quality_score),
        cap=cap,
        suggested_weight=suggested,
        reduced=suggested < float(weight),
    )
