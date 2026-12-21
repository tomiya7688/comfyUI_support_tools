"""実写の失敗1件を表す記録スキーマ（純粋ロジック）。

画像バイトは保持せず、入力ハッシュ・メタデータ・候補スコア・ローカル相対参照だけを検証して持つ。
絶対パスは受け付けず、外部へ送る前提のない記録にする。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from comfyui_support_tools.shared.hard_case._validation import (
    require_finite_number,
    require_non_negative,
    require_text,
    require_unit_interval,
)
from comfyui_support_tools.shared.hard_case.hardness import HardnessSignals

# 失敗要因のタグ。1件に複数付けてよく、1ラベルへ潰さない。
FAILURE_TAGS = frozenset(
    {
        "material",
        "compression",
        "noise",
        "lighting",
        "wrinkle",
        "reflection",
        "motion",
        "camera_processing",
        "unusual_texture",
    }
)
MEDIA_KINDS = frozenset({"image", "video"})
# 正解の出所。none は GT が無い記録を表す。
GT_SOURCES = frozenset({"none", "synthetic", "real_validation", "user_feedback"})
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


# {
#   責務: [FailureRecord: 実写の失敗1件のメタデータと候補結果を保持し、スキーマを検証する]
#   フィールド: [
#     record_id: 記録の一意なID
#     input_hash: 入力画像のSHA-256（64桁の小文字16進数）
#     dataset_id: 取得元データセットのID
#     media_kind: image または video
#     material: 推定した素材
#     selected_generators: 候補を生成したgenerator名
#     candidate_scores: 候補ID から自動評価スコアへの辞書
#     selected_candidate: ユーザーが選んだ候補ID
#     rejected_candidates: ユーザーが却下した候補ID
#     confidence: 選択結果に対するモデルのconfidence（0から1）
#     failure_tags: 失敗要因タグ（重複を除き並べ替える）
#     runtime_seconds: 実行時間（秒）
#     vram_mb: 最大VRAM使用量（MB）
#     model_version: モデルのバージョン
#     config_id: 実行設定のID
#     local_ref: ローカルの相対参照（絶対パス不可）
#     signals: 難しさ信号
#     gt_source: 正解の出所（none / synthetic / real_validation / user_feedback）
#   ]
# }
@dataclass(frozen=True)
class FailureRecord:
    record_id: str
    input_hash: str
    dataset_id: str
    media_kind: str
    material: str
    selected_generators: tuple[str, ...]
    candidate_scores: Mapping[str, float]
    selected_candidate: str
    rejected_candidates: tuple[str, ...]
    confidence: float
    failure_tags: tuple[str, ...]
    runtime_seconds: float
    vram_mb: float
    model_version: str
    config_id: str
    local_ref: str
    signals: HardnessSignals = field(default_factory=HardnessSignals)
    gt_source: str = "none"

    # {
    #   責務: [__post_init__: 記録の各項目を検証し、並びを正規化する]
    #   処理: [
    #     1: 文字列項目が空でないか確認し、入力ハッシュの形式を確認する
    #     2: 種別・タグ・正解の出所が既知の値か確認する
    #     3: 候補の整合（選択候補が却下候補に含まれない、スコアが有限）を確認する
    #     4: 数値項目の範囲を確認する
    #     5: ローカル参照が相対パスで、親ディレクトリ参照を含まないか確認する
    #     6: タグと候補列を重複除去・並べ替えして固定する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの項目がスキーマに反する場合]
    # }
    def __post_init__(self) -> None:
        for name in (
            "record_id",
            "dataset_id",
            "material",
            "selected_candidate",
            "model_version",
            "config_id",
            "local_ref",
        ):
            require_text(name, getattr(self, name))
        if not isinstance(self.input_hash, str) or not _SHA256_PATTERN.match(self.input_hash):
            raise ValueError("input_hash は SHA-256 の64桁小文字16進数で指定してください")
        if self.media_kind not in MEDIA_KINDS:
            raise ValueError(f"未知の media_kind です: {self.media_kind!r}")
        if self.gt_source not in GT_SOURCES:
            raise ValueError(f"未知の gt_source です: {self.gt_source!r}")
        if not self.selected_generators:
            raise ValueError("selected_generators は1件以上必要です")
        for generator in self.selected_generators:
            require_text("selected_generators の要素", generator)
        object.__setattr__(self, "selected_generators", tuple(self.selected_generators))

        rejected = tuple(self.rejected_candidates)
        for candidate in rejected:
            require_text("rejected_candidates の要素", candidate)
        if self.selected_candidate in rejected:
            raise ValueError("選択候補を却下候補に含めることはできません")
        object.__setattr__(self, "rejected_candidates", rejected)

        scores = {}
        for candidate_id, score in dict(self.candidate_scores).items():
            require_text("candidate_scores のキー", candidate_id)
            scores[candidate_id] = require_finite_number(f"candidate_scores[{candidate_id}]", score)
        object.__setattr__(self, "candidate_scores", scores)

        tags = tuple(sorted(set(self.failure_tags)))
        unknown_tags = [tag for tag in tags if tag not in FAILURE_TAGS]
        if unknown_tags:
            raise ValueError(f"未知の failure_tags です: {unknown_tags}")
        object.__setattr__(self, "failure_tags", tags)

        require_unit_interval("confidence", self.confidence)
        require_non_negative("runtime_seconds", self.runtime_seconds)
        require_non_negative("vram_mb", self.vram_mb)
        if not isinstance(self.signals, HardnessSignals):
            raise ValueError("signals は HardnessSignals で指定してください")

        ref = self.local_ref
        if ref.startswith(("/", "\\")) or _DRIVE_PATTERN.match(ref):
            raise ValueError("local_ref は絶対パスを使えません（ローカル相対参照で指定）")
        if ".." in re.split(r"[\\/]", ref):
            raise ValueError("local_ref に親ディレクトリ参照（..）は使えません")

    # {
    #   責務: [to_dict: 記録をJSONへ書ける辞書へ変換する]
    #   処理: [
    #     1: 各項目を基本型（文字列・数値・リスト・辞書）へ変換する
    #     2: 難しさ信号を辞書へ変換する
    #   ]
    #   引数: []
    #   戻り値: [data: JSON互換の辞書]
    # }
    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "input_hash": self.input_hash,
            "dataset_id": self.dataset_id,
            "media_kind": self.media_kind,
            "material": self.material,
            "selected_generators": list(self.selected_generators),
            "candidate_scores": dict(self.candidate_scores),
            "selected_candidate": self.selected_candidate,
            "rejected_candidates": list(self.rejected_candidates),
            "confidence": self.confidence,
            "failure_tags": list(self.failure_tags),
            "runtime_seconds": self.runtime_seconds,
            "vram_mb": self.vram_mb,
            "model_version": self.model_version,
            "config_id": self.config_id,
            "local_ref": self.local_ref,
            "signals": self.signals.to_dict(),
            "gt_source": self.gt_source,
        }

    # {
    #   責務: [from_dict: 辞書から失敗記録を復元し、スキーマを検証する]
    #   処理: [
    #     1: 各項目を辞書から取り出す
    #     2: 難しさ信号を復元する
    #     3: 検証付きコンストラクタで生成する
    #   ]
    #   引数: [data: to_dict で作られた辞書]
    #   戻り値: [record: 復元した失敗記録]
    #   エラー: [ValueError: スキーマに反する場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FailureRecord:
        return cls(
            record_id=data["record_id"],
            input_hash=data["input_hash"],
            dataset_id=data["dataset_id"],
            media_kind=data["media_kind"],
            material=data["material"],
            selected_generators=tuple(data["selected_generators"]),
            candidate_scores=dict(data["candidate_scores"]),
            selected_candidate=data["selected_candidate"],
            rejected_candidates=tuple(data["rejected_candidates"]),
            confidence=data["confidence"],
            failure_tags=tuple(data["failure_tags"]),
            runtime_seconds=data["runtime_seconds"],
            vram_mb=data["vram_mb"],
            model_version=data["model_version"],
            config_id=data["config_id"],
            local_ref=data["local_ref"],
            signals=HardnessSignals.from_dict(data.get("signals", {})),
            gt_source=data.get("gt_source", "none"),
        )
