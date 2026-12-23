"""Training Doctor の trainer 非依存な契約（immutable dataclass と検証）。"""

import math
from dataclasses import dataclass

# 停止理由の許容値（説明文は TrainingDoctorReport.stop_detail に入れる）
STOP_REASON_COMPLETED = "completed"
STOP_REASON_EARLY_STOP_NO_IMPROVEMENT = "early_stop_no_improvement"
STOP_REASON_EARLY_STOP_OVERFIT = "early_stop_overfit"
STOP_REASONS = (
    STOP_REASON_COMPLETED,
    STOP_REASON_EARLY_STOP_NO_IMPROVEMENT,
    STOP_REASON_EARLY_STOP_OVERFIT,
)

# 過学習判定に使う signal 名（順序は判定結果の表示順に使う）
OVERFIT_SIGNAL_NAMES = (
    "composite_drop",
    "controllability_drop",
    "base_preservation_drop",
    "diversity_drop",
    "leakage_rise",
    "memorization_rise",
)


# {
#   責務: [_require_unit_score: 0以上1以下の有限な数値であることを検証する]
#   処理: [1: bool以外の数値か確認する, 2: 有限かつ0〜1の範囲か確認する, 3: 失敗時にValueErrorを送出する]
#   引数: [name: エラーメッセージに使う項目名, value: 検証する値]
#   戻り値: []
#   エラー: [ValueError: 数値でない、有限でない、または0〜1の範囲外の場合]
# }
def _require_unit_score(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name}は0以上1以下の有限な値で指定してください")


# {
#   責務: [_require_finite: 有限な数値であることを検証する]
#   処理: [1: bool以外の数値か確認する, 2: 有限か確認する, 3: 失敗時にValueErrorを送出する]
#   引数: [name: エラーメッセージに使う項目名, value: 検証する値]
#   戻り値: []
#   エラー: [ValueError: 数値でない、または有限でない場合]
# }
def _require_finite(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name}は有限な値で指定してください")


# {
#   責務: [_require_non_negative: 有限かつ0以上の数値であることを検証する]
#   処理: [1: 有限な数値か確認する, 2: 0以上か確認する, 3: 失敗時にValueErrorを送出する]
#   引数: [name: エラーメッセージに使う項目名, value: 検証する値]
#   戻り値: []
#   エラー: [ValueError: 数値でない、有限でない、または負の場合]
# }
def _require_non_negative(name: str, value: object) -> None:
    _require_finite(name, value)
    if value < 0:
        raise ValueError(f"{name}は0以上で指定してください")


# {
#   責務: [CheckpointMetrics: 1つのcheckpointの固定validation matrixから得た評価値を保持する]
#   フィールド: [checkpoint_id: checkpointの識別子, step: 学習step（0以上）, fidelity: 概念・identity・styleの保持, controllability: promptによる属性変更の成功, quality: 画質, diversity: seed間の多様性, base_preservation: triggerなしpromptでのbase model能力の保持, leakage: triggerなしでのconceptの漏れ（高いほど悪い）, memorization: train画像への近さ（高いほど悪い）]
# }
@dataclass(frozen=True)
class CheckpointMetrics:
    checkpoint_id: str
    step: int
    fidelity: float
    controllability: float
    quality: float
    diversity: float
    base_preservation: float
    leakage: float
    memorization: float

    # {
    #   責務: [__post_init__: checkpoint識別子・step・各評価値を検証する]
    #   処理: [1: checkpoint_idが空でないか確認する, 2: stepが0以上の整数か確認する, 3: 各評価値を0〜1の範囲で確認する]
    #   引数: [self: checkpoint評価値]
    #   戻り値: []
    #   エラー: [ValueError: 入力が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.checkpoint_id, str) or not self.checkpoint_id.strip():
            raise ValueError("checkpoint_idを指定してください")
        if isinstance(self.step, bool) or not isinstance(self.step, int) or self.step < 0:
            raise ValueError("stepは0以上の整数で指定してください")
        for name in (
            "fidelity",
            "controllability",
            "quality",
            "diversity",
            "base_preservation",
            "leakage",
            "memorization",
        ):
            _require_unit_score(name, getattr(self, name))


# {
#   責務: [TrainingDoctorPolicy: 複合スコアの重みと過学習・early stopの閾値を保持する]
#   フィールド: [weight_*: 各評価軸の重み（0以上）, patience: 連続して改善しない/過学習のcheckpoint数の上限（1以上）, min_improvement: 改善とみなす最小差（0以上）, signal_drop_threshold: 低下signalの閾値（0超1以下）, leakage_rise_threshold: leakage・memorizationの上昇signalの閾値（0超1以下）, min_overfit_signals: 過学習と判定する同時signal数（1〜6）]
# }
@dataclass(frozen=True)
class TrainingDoctorPolicy:
    weight_fidelity: float = 1.0
    weight_controllability: float = 1.0
    weight_quality: float = 1.0
    weight_diversity: float = 1.0
    weight_base_preservation: float = 1.0
    weight_leakage: float = 1.0
    weight_memorization: float = 1.0
    patience: int = 3
    min_improvement: float = 0.0
    signal_drop_threshold: float = 0.05
    leakage_rise_threshold: float = 0.1
    min_overfit_signals: int = 2

    # {
    #   責務: [__post_init__: 重み・閾値・patienceの範囲を検証する]
    #   処理: [1: 重みと最小改善量が0以上か確認する, 2: 閾値が0超1以下か確認する, 3: patienceと同時signal数が許容範囲か確認する]
    #   引数: [self: 判定ポリシー]
    #   戻り値: []
    #   エラー: [ValueError: 値が契約の範囲外の場合]
    # }
    def __post_init__(self) -> None:
        for name in (
            "weight_fidelity",
            "weight_controllability",
            "weight_quality",
            "weight_diversity",
            "weight_base_preservation",
            "weight_leakage",
            "weight_memorization",
            "min_improvement",
        ):
            _require_non_negative(name, getattr(self, name))
        for name in ("signal_drop_threshold", "leakage_rise_threshold"):
            value = getattr(self, name)
            _require_finite(name, value)
            if not 0.0 < value <= 1.0:
                raise ValueError(f"{name}は0超1以下で指定してください")
        if (
            isinstance(self.patience, bool)
            or not isinstance(self.patience, int)
            or self.patience < 1
        ):
            raise ValueError("patienceは1以上の整数で指定してください")
        if (
            isinstance(self.min_overfit_signals, bool)
            or not isinstance(self.min_overfit_signals, int)
            or not 1 <= self.min_overfit_signals <= len(OVERFIT_SIGNAL_NAMES)
        ):
            raise ValueError(
                "min_overfit_signalsは1以上かつsignal種類数以下の整数で指定してください"
            )


# {
#   責務: [ScoreTerm: 複合スコアの1項目（評価軸・重み・符号付き寄与）を保持する]
#   フィールド: [name: 評価軸名, value: 評価値, contribution: 重みと符号を掛けた寄与]
# }
@dataclass(frozen=True)
class ScoreTerm:
    name: str
    value: float
    contribution: float

    # {
    #   責務: [__post_init__: 項目名と数値を検証する]
    #   処理: [1: 項目名が空でないか確認する, 2: 評価値と寄与が有限か確認する]
    #   引数: [self: スコア項目]
    #   戻り値: []
    #   エラー: [ValueError: 入力が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("ScoreTerm.nameを指定してください")
        _require_finite("ScoreTerm.value", self.value)
        _require_finite("ScoreTerm.contribution", self.contribution)


# {
#   責務: [CheckpointScore: 1つのcheckpointの複合スコアと検出された過学習signalを保持する]
#   フィールド: [checkpoint_id: checkpointの識別子, step: 学習step, composite: 複合スコア, terms: 評価軸ごとの内訳, overfit_signals: 検出された過学習signal名]
# }
@dataclass(frozen=True)
class CheckpointScore:
    checkpoint_id: str
    step: int
    composite: float
    terms: tuple[ScoreTerm, ...]
    overfit_signals: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 複合スコア・内訳・signal名を検証する]
    #   処理: [1: 識別子と複合スコアを確認する, 2: 内訳がScoreTermのtupleか確認する, 3: signal名が既知か確認する]
    #   引数: [self: checkpoint別スコア]
    #   戻り値: []
    #   エラー: [ValueError: 入力が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.checkpoint_id, str) or not self.checkpoint_id.strip():
            raise ValueError("checkpoint_idを指定してください")
        if isinstance(self.step, bool) or not isinstance(self.step, int) or self.step < 0:
            raise ValueError("stepは0以上の整数で指定してください")
        _require_finite("composite", self.composite)
        if not isinstance(self.terms, tuple) or any(
            not isinstance(term, ScoreTerm) for term in self.terms
        ):
            raise ValueError("termsはScoreTermのtupleで指定してください")
        if any(signal not in OVERFIT_SIGNAL_NAMES for signal in self.overfit_signals):
            raise ValueError("overfit_signalsは既知のsignal名で指定してください")


# {
#   責務: [StrengthSample: LoRA強度の1試行（推論時strengthと評価スコア）を保持する]
#   フィールド: [strength: 推論時のLoRA強度（0超2以下）, score: その強度での評価スコア]
# }
@dataclass(frozen=True)
class StrengthSample:
    strength: float
    score: float

    # {
    #   責務: [__post_init__: 強度の範囲とスコアの有限性を検証する]
    #   処理: [1: 強度が0超2以下か確認する, 2: スコアが有限か確認する]
    #   引数: [self: 強度試行]
    #   戻り値: []
    #   エラー: [ValueError: 入力が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        _require_finite("strength", self.strength)
        if not 0.0 < self.strength <= 2.0:
            raise ValueError("strengthは0超2以下で指定してください")
        _require_finite("score", self.score)


# {
#   責務: [TriggerSample: prompt trigger方式の1試行（方式名と評価スコア）を保持する]
#   フィールド: [variant: trigger方式の名前（例: trigger only, trigger + recommended tags）, score: その方式での評価スコア]
# }
@dataclass(frozen=True)
class TriggerSample:
    variant: str
    score: float

    # {
    #   責務: [__post_init__: 方式名とスコアを検証する]
    #   処理: [1: 方式名が空でないか確認する, 2: スコアが有限か確認する]
    #   引数: [self: trigger試行]
    #   戻り値: []
    #   エラー: [ValueError: 入力が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.variant, str) or not self.variant.strip():
            raise ValueError("variantを指定してください")
        _require_finite("score", self.score)


# {
#   責務: [TrainingDoctorReport: 学習全体の判定結果（best/final checkpoint・推奨強度・停止理由）を保持する]
#   フィールド: [best_checkpoint_id: 採用するcheckpoint, final_checkpoint_id: 評価した最後のcheckpoint, best_score: best の複合スコア, overfit_onset_step: 過学習が最初に検出されたstep（なしはNone）, leakage_score: bestのleakage, base_preservation: bestのbase preservation, recommended_strength: 推奨LoRA強度（未算出はNone）, recommended_trigger: 推奨trigger方式（未算出はNone）, scores: 評価したcheckpointごとのスコア, stop_reason: 停止理由の許容値, stop_detail: 停止理由の説明文]
# }
@dataclass(frozen=True)
class TrainingDoctorReport:
    best_checkpoint_id: str
    final_checkpoint_id: str
    best_score: float
    overfit_onset_step: int | None
    leakage_score: float
    base_preservation: float
    recommended_strength: float | None
    recommended_trigger: str | None
    scores: tuple[CheckpointScore, ...]
    stop_reason: str
    stop_detail: str

    # {
    #   責務: [__post_init__: 報告の整合性（参照先・停止理由・推奨値）を検証する]
    #   処理: [1: scoresが空でなく識別子が一意か確認する, 2: best/finalがscoresに存在するか確認する, 3: 停止理由と推奨値の範囲を確認する]
    #   引数: [self: 判定結果]
    #   戻り値: []
    #   エラー: [ValueError: 報告が整合しない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.scores, tuple) or not self.scores:
            raise ValueError("scoresは1件以上のCheckpointScoreのtupleで指定してください")
        if any(not isinstance(score, CheckpointScore) for score in self.scores):
            raise ValueError("scoresはCheckpointScoreのtupleで指定してください")
        ids = tuple(score.checkpoint_id for score in self.scores)
        if len(ids) != len(set(ids)):
            raise ValueError("checkpoint_idは重複できません")
        if self.best_checkpoint_id not in ids or self.final_checkpoint_id not in ids:
            raise ValueError("best/final checkpointはscoresに存在する必要があります")
        if self.stop_reason not in STOP_REASONS:
            raise ValueError("stop_reasonは許容値で指定してください")
        _require_finite("best_score", self.best_score)
        _require_unit_score("leakage_score", self.leakage_score)
        _require_unit_score("base_preservation", self.base_preservation)
        if self.recommended_strength is not None and not 0.0 < self.recommended_strength <= 2.0:
            raise ValueError("recommended_strengthは0超2以下で指定してください")
