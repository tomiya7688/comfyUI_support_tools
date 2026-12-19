"""Model family detector contract, detector registry, and evidence resolution."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


UNKNOWN_FAMILY = "unknown"


# {
#   責務: [
#     EvidenceStrength: 家族判定の証拠がどの程度強いかを示す区分
#   ]
#   フィールド: [
#     value: 区分の文字列値（weak / medium / strong）
#   ]
#   補足: [
#     WEAK: ファイル名・パス等の表記由来
#     MEDIUM: safetensors metadata由来
#     STRONG: tensor名・shape由来
#   ]
# }
class EvidenceStrength(str, Enum):
    """証拠の強さを表す区分。"""

    WEAK = "weak"
    MEDIUM = "medium"
    STRONG = "strong"


# {
#   責務: [
#     ModelEvidenceInput: detectorへ渡すモデル証拠の入力データ
#   ]
#   フィールド: [
#     model_path: モデルのパス文字列
#     metadata: safetensors metadata（無い場合はNone）
#     tensor_shapes: tensor名からshapeへの対応（無い場合はNone）
#     kind: 判定済みのモデル種別の値（例: lora、unknown）
#   ]
# }
@dataclass(frozen=True)
class ModelEvidenceInput:
    """家族判定の入力となる証拠をまとめる不変データ。"""

    model_path: str
    metadata: Mapping[str, str] | None
    tensor_shapes: Mapping[str, Sequence[int]] | None
    kind: str


# {
#   責務: [
#     FamilyEvidence: 家族の候補と由来（provenance）を保持する
#   ]
#   フィールド: [
#     family: 家族の値（例: sdxl、unknown）
#     strength: 証拠の強さ
#     detector_id: 証拠を出したdetectorの識別子
#     source: 人が読める由来の説明
#   ]
# }
@dataclass(frozen=True)
class FamilyEvidence:
    """1つのdetectorが出した家族の証拠と、その由来を表す不変データ。"""

    family: str
    strength: EvidenceStrength
    detector_id: str
    source: str


# {
#   責務: [
#     ModelFamilyDetector: 証拠から家族の候補を出す交換可能なdetector契約
#   ]
#   フィールド: [
#     detector_id: detectorの一意な識別子
#     applicable_kinds: 適用するモデル種別の集合（Noneなら全種別に適用）
#   ]
#   処理: [
#     1: 種別の適用可否はregistryが判定する
#     2: 適用されたdetectorがdetectで証拠を返す
#   ]
# }
class ModelFamilyDetector(Protocol):
    """家族判定detectorが満たす契約（外部・plugin detectorも同じ形で登録する）。"""

    detector_id: str
    applicable_kinds: frozenset[str] | None

    # {
    #   責務: [
    #     detect: 入力証拠から家族の候補一覧を作る
    #   ]
    #   処理: [
    #     1: 入力証拠を読む
    #     2: 根拠のある家族候補だけをFamilyEvidenceとして返す
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠
    #   ]
    #   戻り値: [
    #     signals: 家族候補と由来の一覧（候補が無ければ空）
    #   ]
    # }
    def detect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """証拠から家族の候補を返す。"""
        ...


# {
#   責務: [
#     ModelFamilyDetectorRegistry: detectorの登録と証拠収集を管理する
#   ]
#   フィールド: [
#     _detectors: 登録順に保持するdetectorの一覧
#   ]
#   処理: [
#     1: 登録時にdetector_idの空・重複を拒否する
#     2: 種別が適用対象のdetectorだけを登録順に実行する
#     3: 得られた証拠を連結して返す
#   ]
# }
class ModelFamilyDetectorRegistry:
    """detectorを登録順に保持し、種別に応じて証拠を集めるregistry。"""

    # {
    #   責務: [
    #     __init__: 初期detectorを登録したregistryを作る
    #   ]
    #   処理: [
    #     1: 空のdetector一覧を作る
    #     2: 引数の各detectorをregisterで登録する
    #   ]
    #   引数: [
    #     detectors: 初期登録するdetectorの列
    #   ]
    #   戻り値: [
    #     None
    #   ]
    #   エラー: [
    #     ValueError: detector_idが空または重複している場合
    #   ]
    # }
    def __init__(self, detectors: Sequence[ModelFamilyDetector] = ()) -> None:
        """初期detectorを登録順に登録する。"""
        self._detectors: list[ModelFamilyDetector] = []
        for detector in detectors:
            self.register(detector)

    # {
    #   責務: [
    #     detector_ids: 登録済みdetectorの識別子一覧を返す
    #   ]
    #   処理: [
    #     1: 登録順にdetector_idを集める
    #   ]
    #   引数: []
    #   戻り値: [
    #     ids: detector_idのタプル
    #   ]
    # }
    @property
    def detector_ids(self) -> tuple[str, ...]:
        """登録済みdetectorの識別子を登録順に返す。"""
        return tuple(detector.detector_id for detector in self._detectors)

    # {
    #   責務: [
    #     register: detectorを検証して末尾に登録する
    #   ]
    #   処理: [
    #     1: detector_idが空でないことを確認する
    #     2: 既存のdetector_idと重複しないことを確認する
    #     3: detectorを末尾へ追加する
    #   ]
    #   引数: [
    #     detector: 登録するdetector
    #   ]
    #   戻り値: [
    #     None
    #   ]
    #   エラー: [
    #     ValueError: detector_idが空または既存と重複している場合
    #   ]
    # }
    def register(self, detector: ModelFamilyDetector) -> None:
        """detectorを末尾に登録する。"""
        if not detector.detector_id:
            raise ValueError("detector_id must not be empty.")
        if detector.detector_id in self.detector_ids:
            raise ValueError(f"detector_id {detector.detector_id!r} is already registered.")
        self._detectors.append(detector)

    # {
    #   責務: [
    #     detectors_for: 指定種別に適用されるdetectorを絞り込む
    #   ]
    #   処理: [
    #     1: applicable_kindsがNoneのdetectorを含める
    #     2: applicable_kindsに種別が含まれるdetectorを含める
    #   ]
    #   引数: [
    #     kind: モデル種別の値
    #   ]
    #   戻り値: [
    #     detectors: 適用対象のdetector一覧（登録順）
    #   ]
    # }
    def detectors_for(self, kind: str) -> list[ModelFamilyDetector]:
        """指定したモデル種別に適用されるdetectorを登録順に返す。"""
        return [
            detector
            for detector in self._detectors
            if detector.applicable_kinds is None or kind in detector.applicable_kinds
        ]

    # {
    #   責務: [
    #     collect: 適用detectorを実行して証拠を集める
    #   ]
    #   処理: [
    #     1: 入力の種別に適用されるdetectorを選ぶ
    #     2: 各detectorのdetectを登録順に実行する
    #     3: 返された証拠を連結する
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠
    #   ]
    #   戻り値: [
    #     signals: 全detectorの家族候補と由来の一覧
    #   ]
    # }
    def collect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """適用されるdetectorの証拠を登録順に連結する。"""
        signals: list[FamilyEvidence] = []
        for detector in self.detectors_for(evidence.kind):
            signals.extend(detector.detect(evidence))
        return signals


# {
#   責務: [
#     resolve_family_evidence: 複数の家族証拠を1つの判定結果へ解決する
#   ]
#   処理: [
#     1: 家族候補が2種類以上ならunknownにして競合内容を説明する
#     2: 証拠が無ければunknownにする
#     3: 全てunknownの証拠ならその説明を返す
#     4: 単一の家族候補なら由来を並べて家族を返す
#   ]
#   引数: [
#     signals: detectorが集めた家族証拠の列
#   ]
#   戻り値: [
#     family: 解決後の家族値（不明ならunknown）
#     reason: 判定理由の説明文
#   ]
# }
def resolve_family_evidence(signals: Sequence[FamilyEvidence]) -> tuple[str, str]:
    """家族の証拠を競合解決し、家族値と説明文を返す。"""
    families = {signal.family for signal in signals}
    if len(families) > 1:
        details = ", ".join(f"{signal.family} from {signal.source}" for signal in signals)
        return UNKNOWN_FAMILY, f"Conflicting family signals: {details}."
    if not signals:
        return (
            UNKNOWN_FAMILY,
            "No recognized family marker in the model path, metadata, or tensor layout.",
        )
    if families == {UNKNOWN_FAMILY}:
        return UNKNOWN_FAMILY, " ".join(signal.source for signal in signals)
    family = signals[0].family
    sources = ", ".join(dict.fromkeys(signal.source.rstrip(".") for signal in signals))
    return family, f"Inferred {family} from {sources}."
