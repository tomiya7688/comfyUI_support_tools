from __future__ import annotations

from dataclasses import dataclass, field

from .pmx_diagnostics import (
    Category,
    DiagnosisOptions,
    DiagnosisReport,
    Finding,
    Severity,
    _finding,
    diagnose_pmx_model,
)
from .pmx_model import PmxBone, PmxModel, PmxRigidBody

# 既定の捻りボーン名（腕の捩り。モデルによっては存在しないため警告のみとする）
DEFAULT_TWIST_BONE_NAMES: tuple[str, ...] = ("左腕捩", "右腕捩")
# 剛体の非衝突グループmaskで、全グループ（0〜15）との非衝突を表す値
_ALL_GROUPS_MASK = 0xFFFF


# {
# 責務: [ RuleOptions: 追加ルールの設定（捻りボーン名）を保持する ]
# フィールド: [ twist_bone_names: 存在を期待する捻りボーン名 ]
# 処理: []
# 補足: [ 捻りボーンは任意のため、既定は警告止まりにする。モデルの命名に合わせて差し替える ]
# }
@dataclass(frozen=True)
class RuleOptions:
    twist_bone_names: tuple[str, ...] = DEFAULT_TWIST_BONE_NAMES


# {
# 責務: [ SeveritySummary: 診断結果を対象領域と重大度ごとに集計した件数を保持する ]
# フィールド: [ total: 問題の総件数, counts: (対象領域, 重大度) ごとの件数 ]
# 処理: [ 1: 件数を問い合わせに答える ]
# }
@dataclass(frozen=True)
class SeveritySummary:
    total: int = 0
    counts: dict[tuple[Category, Severity], int] = field(default_factory=dict)

    # {
    # 責務: [ count: 対象領域と重大度で絞り込んだ件数を返す ]
    # 処理: [ 1: 指定がない条件は全件として合計する, 2: 条件に合う件数を足し合わせる ]
    # 引数: [ category: 対象領域（Noneなら全領域）, severity: 重大度（Noneなら全重大度） ]
    # 戻り値: [ count: 件数 ]
    # }
    def count(self, category: Category | None = None, severity: Severity | None = None) -> int:
        return sum(
            n
            for (cat, sev), n in self.counts.items()
            if (category is None or cat is category) and (severity is None or sev is severity)
        )


# {
# 責務: [ _diagnose_twist_bones: 期待される捻りボーンが無い場合に警告を出す ]
# 処理: [ 1: ボーン名の集合を作る, 2: 期待する捻りボーン名ごとに存在を確認する, 3: 欠落を警告として記録する ]
# 引数: [ bones: ボーン列, names: 存在を期待する捻りボーン名 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_twist_bones(bones: tuple[PmxBone, ...], names: tuple[str, ...]) -> list[Finding]:
    bone_names = {bone.name for bone in bones}
    findings: list[Finding] = []
    for name in names:
        if name not in bone_names:
            findings.append(
                _finding(
                    Category.RIG,
                    Severity.WARNING,
                    "RIG_TWIST_BONE_MISSING",
                    f"捻りボーンがありません: {name}",
                )
            )
    return findings


# {
# 責務: [ _diagnose_no_collision_bodies: 全グループと非衝突の剛体（何とも衝突しない）に警告を出す ]
# 処理: [ 1: 整数のmaskだけを対象にする, 2: 全ビットが立っているかを確認する, 3: 該当する剛体を警告として記録する ]
# 引数: [ bodies: 剛体列 ]
# 戻り値: [ findings: 検出した問題の列 ]
# }
def _diagnose_no_collision_bodies(bodies: tuple[PmxRigidBody, ...]) -> list[Finding]:
    findings: list[Finding] = []
    for index, body in enumerate(bodies):
        mask = body.non_collision_mask
        if isinstance(mask, bool) or not isinstance(mask, int):
            continue
        if mask & _ALL_GROUPS_MASK == _ALL_GROUPS_MASK:
            findings.append(
                _finding(
                    Category.PHYSICS,
                    Severity.WARNING,
                    "PHYSICS_RIGID_NO_COLLISION",
                    f"剛体がどの衝突グループとも衝突しません: {body.name}",
                    "rigid_body",
                    index,
                )
            )
    return findings


# {
# 責務: [ diagnose_pmx_model_with_rules: 標準診断に追加ルール（捻り・非衝突剛体）を加えた報告を返す ]
# 処理: [ 1: 標準診断を実行する, 2: 追加ルールを実行する, 3: 両方の問題を1つの報告にまとめる ]
# 引数: [ model: 診断対象のPMX内部データ（変更しない）, options: 標準診断の閾値、Noneなら既定値, rule_options: 追加ルールの設定、Noneなら既定値 ]
# 戻り値: [ report: 診断結果 ]
# 補足: [ 純粋関数であり、入力モデルを変更せず、ファイルの読み書きも行わない ]
# }
def diagnose_pmx_model_with_rules(
    model: PmxModel,
    options: DiagnosisOptions | None = None,
    rule_options: RuleOptions | None = None,
) -> DiagnosisReport:
    base = diagnose_pmx_model(model, options)
    active = rule_options if rule_options is not None else RuleOptions()
    extra = (
        *_diagnose_twist_bones(model.bones, active.twist_bone_names),
        *_diagnose_no_collision_bodies(model.rigid_bodies),
    )
    return DiagnosisReport(findings=(*base.findings, *extra))


# {
# 責務: [ summarize_report: 診断結果を対象領域と重大度ごとに集計する ]
# 処理: [ 1: 各問題の（対象領域, 重大度）を数える, 2: 件数の表と総数を組み立てる ]
# 引数: [ report: 診断結果 ]
# 戻り値: [ summary: 集計結果 ]
# }
def summarize_report(report: DiagnosisReport) -> SeveritySummary:
    counts: dict[tuple[Category, Severity], int] = {}
    for finding in report.findings:
        key = (finding.category, finding.severity)
        counts[key] = counts.get(key, 0) + 1
    return SeveritySummary(total=len(report.findings), counts=counts)
