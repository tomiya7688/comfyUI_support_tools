"""Conservative model-family and model-kind inference."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .model_family_registry import (
    EvidenceStrength,
    FamilyEvidence,
    ModelEvidenceInput,
    ModelFamilyDetectorRegistry,
    resolve_family_evidence,
)
from .tensor_model_signals import tensor_family_signals


# {
# 責務: [ ModelFamily: 判定できるモデル家族の列挙 ]
# フィールド: [ SD_1_5: sd1.5, SDXL: sdxl, FLUX: flux, ANIMA: anima, UNKNOWN: 判定できない ]
# }
class ModelFamily(str, Enum):
    SD_1_5 = "sd1.5"
    SDXL = "sdxl"
    FLUX = "flux"
    ANIMA = "anima"
    UNKNOWN = "unknown"


# {
# 責務: [ ModelKind: モデル種別の列挙 ]
# フィールド: [ CHECKPOINT: checkpoint, UNET: unet, LORA: lora, VAE: vae, UNKNOWN: 判定できない ]
# }
class ModelKind(str, Enum):
    CHECKPOINT = "checkpoint"
    UNET = "unet"
    LORA = "lora"
    VAE = "vae"
    UNKNOWN = "unknown"


# {
#   責務: [
#     ModelClassification: 判定した家族・種別と、その理由・証拠の由来を保持する
#   ]
#   フィールド: [
#     family: 判定した家族（不明ならUNKNOWN）
#     kind: 判定したモデル種別
#     family_reason: 家族判定の説明文
#     kind_reason: 種別判定の説明文
#     family_evidence: 家族判定に使われた各detectorの証拠（由来の一覧）
#   ]
# }
@dataclass(frozen=True)
class ModelClassification:
    family: ModelFamily
    kind: ModelKind
    family_reason: str
    kind_reason: str
    family_evidence: tuple[FamilyEvidence, ...] = ()


_FAMILY_PATTERNS = {
    ModelFamily.SD_1_5: re.compile(
        r"(?<![a-z0-9])(?:sd[\s_.-]*v?1[\s_.-]*5|stable[\s_.-]*diffusion[\s_.-]*v?1[\s_.-]*5)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    ModelFamily.SDXL: re.compile(
        r"(?<![a-z0-9])(?:sd[\s_.-]*xl|stable[\s_.-]*diffusion[\s_.-]*xl)(?![a-z0-9])"
        r"|(?<![a-z0-9])(?:animagine|illustrious|juggernaut|noobai|pony|realvis)[\s_.-]*xl(?![a-z0-9])",
        re.IGNORECASE,
    ),
    ModelFamily.FLUX: re.compile(r"(?<![a-z0-9])flux(?:[\s_.-]*1)?(?![a-z0-9])", re.IGNORECASE),
    ModelFamily.ANIMA: re.compile(r"(?<![a-z0-9])anima(?![a-z0-9])", re.IGNORECASE),
}

_FAMILY_METADATA_KEYS = {
    "modelspec.architecture", "modelspec.title", "ss_base_model_version",
    "ss_sd_model_name", "ss_model_name", "base_model", "model_type", "architecture",
}
_KIND_DIRECTORY_NAMES = {
    "checkpoint": ModelKind.CHECKPOINT, "checkpoints": ModelKind.CHECKPOINT,
    "unet": ModelKind.UNET, "unets": ModelKind.UNET, "diffusion_models": ModelKind.UNET,
    "lora": ModelKind.LORA, "loras": ModelKind.LORA,
    "vae": ModelKind.VAE, "vaes": ModelKind.VAE,
}


# {
# 責務: [ _path_parts: モデルパスを小文字の要素列に分解する ]
# 処理: [ 1: 区切りを/に統一する, 2: 空の要素を除き小文字にする ]
# 引数: [ model_path: モデルのパス ]
# 戻り値: [ parts: 要素のtuple ]
# }
def _path_parts(model_path: str | Path) -> tuple[str, ...]:
    return tuple(part.casefold() for part in str(model_path).replace("\\", "/").split("/") if part)


# {
# 責務: [ _family_candidates: 値に一致する家族候補を集める ]
# 処理: [ 1: 家族ごとのパターンで検索する, 2: 一致した家族を集合にする ]
# 引数: [ value: 検索する文字列 ]
# 戻り値: [ families: ModelFamilyの集合 ]
# }
def _family_candidates(value: str) -> set[ModelFamily]:
    return {family for family, pattern in _FAMILY_PATTERNS.items() if pattern.search(value)}


# {
#   責務: [
#     _MetadataFamilyDetector: safetensors metadataの家族表記から証拠を作る
#   ]
#   フィールド: [
#     detector_id: 固定値 metadata
#     applicable_kinds: None（全種別に適用）
#   ]
#   処理: [
#     1: 家族判定に使うmetadata keyだけを見る
#     2: 値に含まれる家族表記を証拠にする
#   ]
# }
class _MetadataFamilyDetector:
    """metadataの家族表記を読むdetector。"""

    detector_id = "metadata"
    applicable_kinds = None

    # {
    #   責務: [
    #     detect: metadataの家族表記を証拠一覧へ変換する
    #   ]
    #   処理: [
    #     1: metadataが無ければ空を返す
    #     2: 対象keyの文字列値から家族候補を抽出する
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠（metadataを使う）
    #   ]
    #   戻り値: [
    #     signals: metadata由来の家族証拠（STRONGではなくMEDIUM）
    #   ]
    # }
    def detect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """metadataの家族表記から証拠を作る。"""
        metadata = evidence.metadata
        if not metadata:
            return []
        signals = []
        for key, value in metadata.items():
            is_family_key = isinstance(key, str) and isinstance(value, str)
            if is_family_key and key.casefold() in _FAMILY_METADATA_KEYS:
                source = f"metadata {key}={value!r}"
                signals.extend(
                    FamilyEvidence(family.value, EvidenceStrength.MEDIUM, self.detector_id, source)
                    for family in _family_candidates(value)
                )
        return signals


# {
#   責務: [
#     _PathFamilyDetector: モデルパスの各要素から家族の証拠を作る
#   ]
#   フィールド: [
#     detector_id: 固定値 path
#     applicable_kinds: None（全種別に適用）
#   ]
#   処理: [
#     1: パスを区切った各要素を取り出す
#     2: 家族表記を含む要素を証拠にする
#   ]
# }
class _PathFamilyDetector:
    """モデルパスの家族表記を読むdetector。"""

    detector_id = "path"
    applicable_kinds = None

    # {
    #   責務: [
    #     detect: パス要素の家族表記を証拠一覧へ変換する
    #   ]
    #   処理: [
    #     1: パスを要素ごとに分ける
    #     2: 各要素から家族候補を抽出する
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠（model_pathを使う）
    #   ]
    #   戻り値: [
    #     signals: パス由来の家族証拠（WEAK）
    #   ]
    # }
    def detect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """パス要素の家族表記から証拠を作る。"""
        return [
            FamilyEvidence(
                family.value, EvidenceStrength.WEAK, self.detector_id, f"path component {part!r}"
            )
            for part in _path_parts(evidence.model_path)
            for family in _family_candidates(part)
        ]


# {
#   責務: [
#     _TensorFamilyDetector: tensor名とshapeから家族の証拠を作る
#   ]
#   フィールド: [
#     detector_id: 固定値 tensor
#     applicable_kinds: None（全種別に適用）
#   ]
#   処理: [
#     1: tensor_model_signalsで家族候補を求める
#     2: 候補をSTRONGの証拠へ変換する
#   ]
# }
class _TensorFamilyDetector:
    """tensor layoutを読むdetector。"""

    detector_id = "tensor"
    applicable_kinds = None

    # {
    #   責務: [
    #     detect: tensor layoutの家族候補を証拠一覧へ変換する
    #   ]
    #   処理: [
    #     1: tensor_family_signalsで家族候補と理由を得る
    #     2: 各候補をSTRONGの証拠にする
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠（tensor_shapesを使う）
    #   ]
    #   戻り値: [
    #     signals: tensor由来の家族証拠
    #   ]
    # }
    def detect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """tensor layoutから証拠を作る。"""
        return [
            FamilyEvidence(family, EvidenceStrength.STRONG, self.detector_id, reason)
            for family, reason in tensor_family_signals(evidence.tensor_shapes)
        ]


# {
#   責務: [
#     build_default_family_detector_registry: 標準の3detectorを登録したregistryを新規に作る
#   ]
#   処理: [
#     1: metadata、path、tensorの順にdetectorを登録する
#   ]
#   引数: []
#   戻り値: [
#     registry: 標準detectorを持つ新しいregistry
#   ]
# }
def build_default_family_detector_registry() -> ModelFamilyDetectorRegistry:
    """標準detectorを登録済みの新しいregistryを返す。"""
    return ModelFamilyDetectorRegistry(
        (_MetadataFamilyDetector(), _PathFamilyDetector(), _TensorFamilyDetector())
    )


# {
#   責務: [
#     _family_from_signals: detector証拠を家族判定へ変換し、未対応の家族をunknownへ落とす
#   ]
#   処理: [
#     1: 証拠を競合解決する
#     2: 解決結果がModelFamilyに無い値ならunknownにし、理由を補う
#   ]
#   引数: [
#     signals: 家族証拠の列
#   ]
#   戻り値: [
#     family: 判定された家族
#     reason: 判定理由
#   ]
# }
def _family_from_signals(signals: Sequence[FamilyEvidence]) -> tuple[ModelFamily, str]:
    """家族証拠からModelFamilyと説明文を得る。"""
    family_value, reason = resolve_family_evidence(signals)
    supported = {family.value for family in ModelFamily}
    if family_value in supported:
        return ModelFamily(family_value), reason
    return ModelFamily.UNKNOWN, (
        f"Detected family {family_value!r} is not a supported ModelFamily; "
        f"treated as unknown. {reason}"
    )


# {
# 責務: [ _infer_kind: 宣言された種別またはディレクトリ名からモデル種別を決める ]
# 処理: [ 1: 宣言種別が有効ならそれを採用する, 2: 親ディレクトリ名から種別候補を集める, 3: 候補が1つなら採用し、複数なら競合としてUNKNOWNにする, 4: 候補がなければUNKNOWNにする ]
# 引数: [ model_path: モデルのパス, declared_kind: 宣言された種別（None可） ]
# 戻り値: [ result: (ModelKind, 理由文) ]
# }
def _infer_kind(model_path: str | Path, declared_kind: ModelKind | str | None) -> tuple[ModelKind, str]:
    if declared_kind is not None:
        try:
            kind = declared_kind if isinstance(declared_kind, ModelKind) else ModelKind(declared_kind.casefold())
        except (AttributeError, ValueError):
            kind = ModelKind.UNKNOWN
        if kind is not ModelKind.UNKNOWN:
            return kind, f"Using declared model kind {kind.value}."

    matches = {
        _KIND_DIRECTORY_NAMES[part]
        for part in _path_parts(model_path)[:-1]
        if part in _KIND_DIRECTORY_NAMES
    }
    if len(matches) == 1:
        kind = next(iter(matches))
        return kind, f"Inferred {kind.value} from a model directory name."
    if len(matches) > 1:
        names = ", ".join(sorted(kind.value for kind in matches))
        return ModelKind.UNKNOWN, f"Conflicting model directory kinds: {names}."
    return ModelKind.UNKNOWN, "No declared kind or recognized model directory name."


# {
#   責務: [
#     classify_model: モデルの家族と種別を、証拠と理由つきで判定する
#   ]
#   処理: [
#     1: 宣言値・ディレクトリ名からモデル種別を決める
#     2: 種別に適用されるdetectorで家族の証拠を集める
#     3: 証拠を競合解決して家族を決める
#     4: 家族・種別・理由・証拠の由来をまとめて返す
#   ]
#   引数: [
#     model_path: モデルのパス
#     metadata: safetensors metadata（任意）
#     tensor_shapes: tensor名とshapeの対応（任意）
#     declared_kind: 宣言されたモデル種別（任意）
#     detector_registry: 使用するdetector registry（Noneなら標準detector）
#   ]
#   戻り値: [
#     classification: 家族・種別・理由・証拠の由来
#   ]
# }
def classify_model(
    model_path: str | Path,
    *,
    metadata: Mapping[str, str] | None = None,
    tensor_shapes: Mapping[str, Sequence[int]] | None = None,
    declared_kind: ModelKind | str | None = None,
    detector_registry: ModelFamilyDetectorRegistry | None = None,
) -> ModelClassification:
    """Infer a model family and kind, preserving uncertainty in the result."""
    kind, kind_reason = _infer_kind(model_path, declared_kind)
    if detector_registry is None:
        detector_registry = build_default_family_detector_registry()
    evidence = ModelEvidenceInput(str(model_path), metadata, tensor_shapes, kind.value)
    signals = detector_registry.collect(evidence)
    family, family_reason = _family_from_signals(signals)
    return ModelClassification(family, kind, family_reason, kind_reason, tuple(signals))
