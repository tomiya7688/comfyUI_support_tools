"""LoRA 学習設定の既定値を提案し、validate_inputs が見ない組み合わせの矛盾を確かめる。

純粋関数だけを持つ。学習・GPU・ファイル入出力・GUI は使わない。
単独の値の範囲・欠落の検査は scripts/backend/model_training_plan.py の validate_inputs が行う。
ここではその結果（エラー一覧）を受け取り、組み合わせの問題を足して返す。
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.backend.model_training_memory import required_training_bytes
from scripts.backend.model_training_plan import TrainingInputs

# 学習率がこの値以上で、かつステップ数が LOW_STEPS_THRESHOLD 未満なら矛盾として知らせる（LoRA の経験的な目安）
HIGH_LEARNING_RATE_LORA = 1e-3
# この値より少ないステップ数は、高い学習率と組むと学習が不安定になりやすいとみなす
LOW_STEPS_THRESHOLD = 500
# エポック数・画像数・batch_size から見込むステップ数と、指定のステップ数のずれの許容割合
EPOCH_STEP_TOLERANCE_RATIO = 0.1


# {
#   責務: [propose_training_settings: 学習設定の欠けた項目に既定値を入れた提案を、元の辞書を変えずに返す]
#   処理: [1: 元の辞書をコピーする, 2: TrainingInputs の既定値がある項目で欠けている（None を含む）ものに既定値を入れる, 3: 既定値の無い項目（保存先など）はそのまま残す]
#   引数: [settings: 画面などから集めた学習設定（キーは TrainingInputs の項目名）]
#   戻り値: [dict[str, Any]: 既定値を補った新しい辞書]
# }
def propose_training_settings(settings: Mapping[str, Any]) -> dict[str, Any]:
    proposal: dict[str, Any] = dict(settings)
    for field in dataclasses.fields(TrainingInputs):
        if field.default is dataclasses.MISSING:
            continue
        if proposal.get(field.name) is None:
            proposal[field.name] = field.default
    return proposal


# {
#   責務: [check_cross_settings: validate_inputs の結果に、項目の組み合わせによる矛盾の指摘を足して返す]
#   処理: [1: validate_inputs の結果を先頭に置く, 2: 学習率とステップ数の矛盾を確かめる, 3: エポック・画像数・batch_size とステップ数の不整合を確かめる, 4: batch_size と解像度による見込みメモリが指定を超えるかを確かめる]
#   引数: [settings: 学習設定（提案後の辞書。エポック数・画像数・メモリ見積もりの材料は任意キーで渡す）, validation_errors: validate_inputs が返したエラー一覧]
#   戻り値: [list[str]: validate_inputs の結果に組み合わせの指摘を足した一覧。問題が無ければ validate_inputs の結果のまま]
#   補足: [数値が正の有限値でない項目は、その項目に関する組み合わせ検査を飛ばす（範囲の不備は validation_errors 側で報告済み）。任意キー: epochs・image_count（画像数）・total_fp32_bytes・trainable_fp32_bytes（元モデルと学習部分のバイト数）・memory_budget_bytes（指定メモリ）]
# }
def check_cross_settings(
    settings: Mapping[str, Any], validation_errors: Sequence[str]
) -> list[str]:
    issues = list(validation_errors)
    issues.extend(_check_rate_and_steps(settings))
    issues.extend(_check_epochs_and_steps(settings))
    issues.extend(_check_memory(settings))
    return issues


# {
#   責務: [_positive_number: 値が正の有限の数ならその値を float で返し、そうでなければ None を返す]
#   処理: [1: bool と数値以外を除く, 2: 有限かつ0より大きいかを確かめる, 3: float に直して返す]
#   引数: [value: 確かめる値]
#   戻り値: [float | None: 正の有限の数、または None]
# }
def _positive_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        return None
    return number


# {
#   責務: [_check_rate_and_steps: LoRA で学習率が大きいのにステップ数が少ない矛盾を指摘する]
#   処理: [1: 方式が lora のときだけ見る, 2: 学習率とステップ数が正の有限値か確かめる, 3: 学習率が HIGH_LEARNING_RATE_LORA 以上かつステップ数が LOW_STEPS_THRESHOLD 未満なら指摘を作る]
#   引数: [settings: 学習設定]
#   戻り値: [list[str]: 指摘の一覧（矛盾が無ければ空）]
# }
def _check_rate_and_steps(settings: Mapping[str, Any]) -> list[str]:
    if settings.get("method", "lora") != "lora":
        return []
    rate = _positive_number(settings.get("learning_rate"))
    steps = _positive_number(settings.get("steps"))
    if rate is None or steps is None:
        return []
    if rate >= HIGH_LEARNING_RATE_LORA and steps < LOW_STEPS_THRESHOLD:
        return [
            f"学習率 {rate:g} は大きいのに、ステップ数 {steps:.0f} が少なすぎます。"
            f"ステップ数を {LOW_STEPS_THRESHOLD} 以上にするか、学習率を下げてください"
        ]
    return []


# {
#   責務: [_check_epochs_and_steps: エポック数・画像数・batch_size から見込むステップ数と指定のステップ数が合うかを確かめる]
#   処理: [1: エポック数・画像数・steps・batch_size が正の有限値か確かめる, 2: 見込みステップ数（画像数 × エポック数 ÷ batch_size）を求める, 3: 指定のステップ数との差が許容割合を超えたら指摘を作る]
#   引数: [settings: 学習設定（epochs と image_count が無ければ検査しない）]
#   戻り値: [list[str]: 指摘の一覧（整合していれば空）]
# }
def _check_epochs_and_steps(settings: Mapping[str, Any]) -> list[str]:
    epochs = _positive_number(settings.get("epochs"))
    image_count = _positive_number(settings.get("image_count"))
    steps = _positive_number(settings.get("steps"))
    batch = _positive_number(settings.get("batch_size", 1))
    if epochs is None or image_count is None or steps is None or batch is None:
        return []
    expected = image_count * epochs / batch
    if abs(steps - expected) / expected > EPOCH_STEP_TOLERANCE_RATIO:
        return [
            f"エポック数 {epochs:.0f}・画像数 {image_count:.0f}・batch_size {batch:.0f} から見込むステップ数は約 {expected:.0f} ですが、"
            f"ステップ数は {steps:.0f} です。どちらかを合わせてください"
        ]
    return []


# {
#   責務: [_check_memory: batch_size と解像度から見込むメモリが指定のメモリを超えないかを確かめる]
#   処理: [1: 元モデルと学習部分のバイト数、指定メモリ、解像度、batch_size が揃っているか確かめる, 2: required_training_bytes で見込みを求める, 3: 見込みが指定を超えたら指摘を作る]
#   引数: [settings: 学習設定（total_fp32_bytes・trainable_fp32_bytes・memory_budget_bytes が無ければ検査しない）]
#   戻り値: [list[str]: 指摘の一覧（超えなければ空）]
# }
def _check_memory(settings: Mapping[str, Any]) -> list[str]:
    total = _positive_number(settings.get("total_fp32_bytes"))
    trainable = _positive_number(settings.get("trainable_fp32_bytes"))
    budget = _positive_number(settings.get("memory_budget_bytes"))
    resolution = _positive_number(settings.get("resolution"))
    batch = _positive_number(settings.get("batch_size", 1))
    if total is None or trainable is None or budget is None or resolution is None or batch is None:
        return []
    required = required_training_bytes(
        int(total),
        int(trainable),
        int(resolution),
        int(batch),
        bool(settings.get("use_8bit_optimizer", True)),
    )
    if required > budget:
        return [
            f"batch_size {batch:.0f}・解像度 {resolution:.0f} では約 {required / 1024**3:.1f}GB のメモリが要る見込みで、"
            f"指定の {budget / 1024**3:.1f}GB を超えます。batch_size か解像度を下げてください"
        ]
    return []
