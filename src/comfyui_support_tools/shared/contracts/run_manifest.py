"""Application-neutral Run Manifest contracts for reproducible execution records."""

from dataclasses import dataclass, field
from enum import Enum


# {
# 責務: [ Reproducibility: 実行結果の再現性の区分を表す ]
# 処理: [ 値の列挙のみを提供する ]
# フィールド: [ DETERMINISTIC/BEST_EFFORT/NON_DETERMINISTIC: 再現性の区分名 ]
# 補足: [ GPU・backend・modelによってbit-exactでない場合にBEST_EFFORTを使い、完全再現と誤表示しない ]
# }
class Reproducibility(Enum):
    DETERMINISTIC = "deterministic"
    BEST_EFFORT = "best_effort"
    NON_DETERMINISTIC = "non_deterministic"


# {
# 責務: [ PrivacyLevel: 記録項目を保存する粒度を表す ]
# 処理: [ 値の列挙のみを提供する ]
# フィールド: [ FULL/HASH/SUMMARY/NONE: 保存方針の名前 ]
# 補足: [ prompt・個人情報・巨大workflowを無条件に保存しないための区分 ]
# }
class PrivacyLevel(Enum):
    FULL = "full"
    HASH = "hash"
    SUMMARY = "summary"
    NONE = "none"


# {
# 責務: [ InputRef: 実行の入力1件への参照を保持する ]
# 処理: [ 値を保持するのみで、ファイル操作は行わない ]
# フィールド: [ ref_id: パスまたはID, size_bytes: サイズ（省略時は-1）, digest: ハッシュ値（省略可） ]
# 副作用: [ なし ]
# }
@dataclass(frozen=True)
class InputRef:
    ref_id: str
    size_bytes: int = -1
    digest: str = ""


# {
# 責務: [ OutputRef: 実行が出力した成果物1件の参照と状態を保持する ]
# 処理: [ 値を保持するのみで、ファイル操作は行わない ]
# フィールド: [ path: 出力先の文字列, state: 成果物の状態名, group_id: 同じ出力単位の識別子（省略可） ]
# 副作用: [ なし ]
# 補足: [ 状態名はArtifactStateの値（planned/writing/complete/failed/quarantined/superseded）と一致させる ]
# }
@dataclass(frozen=True)
class OutputRef:
    path: str
    state: str
    group_id: str = ""


# {
# 責務: [ RunManifest: 1回の実行の入力・設定・乱数・バージョン・成果物・失敗履歴を記録する ]
# 処理: [ 値を保持するのみで、保存や検証は行わない ]
# フィールド: [ run_id: 実行ID, application_id: Application名, application_version: そのバージョン, schema_version: 記録形式の版, started_at/finished_at: ISO 8601の時刻文字列, status: 実行結果の状態名, reproducibility: 再現性の区分, seeds: 使った乱数seedの列, inputs: 入力参照の列, settings: 解決済みの設定, backend_versions: backend・modelなどの版, environment: 環境の要約, outputs: 出力参照の列, warnings/errors/decisions: 警告・失敗・判断の記録, selected_refs/rejected_refs: 採用・不採用の候補参照, parent_run_id/child_run_ids: 再試行や派生の系譜, overrides: ユーザーによる上書き ]
# 副作用: [ なし ]
# 補足: [ 辞書型フィールドは呼び出し側が作った後は変更しない約束とする ]
# }
@dataclass(frozen=True)
class RunManifest:
    run_id: str
    application_id: str
    application_version: str
    schema_version: str
    started_at: str
    finished_at: str
    status: str
    reproducibility: Reproducibility
    seeds: tuple[int, ...] = ()
    inputs: tuple[InputRef, ...] = ()
    settings: dict = field(default_factory=dict)
    backend_versions: dict = field(default_factory=dict)
    environment: dict = field(default_factory=dict)
    outputs: tuple[OutputRef, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    decisions: tuple[str, ...] = ()
    selected_refs: tuple[str, ...] = ()
    rejected_refs: tuple[str, ...] = ()
    parent_run_id: str = ""
    child_run_ids: tuple[str, ...] = ()
    overrides: dict = field(default_factory=dict)
