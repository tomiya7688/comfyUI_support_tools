"""Application-neutral artifact state and conflict-policy contracts."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


# {
# 責務: [ ArtifactState: 成果物1件の書き出し状態を表す ]
# 処理: [ 値の列挙のみを提供する ]
# フィールド: [ PLANNED/WRITING/COMPLETE/FAILED/QUARANTINED/SUPERSEDED: 状態名 ]
# 補足: [ #435 Run Manifestへ記録する状態名と一致させる ]
# }
class ArtifactState(Enum):
    PLANNED = "planned"
    WRITING = "writing"
    COMPLETE = "complete"
    FAILED = "failed"
    QUARANTINED = "quarantined"
    SUPERSEDED = "superseded"


# {
# 責務: [ ConflictPolicy: 出力先に既存ファイルがある時の扱いを表す ]
# 処理: [ 値の列挙のみを提供する ]
# フィールド: [ FAIL/SKIP/OVERWRITE/RENAME/VERSION: 衝突時の方針名 ]
# 補足: [ AskUser（GUI専用）は含めない。batch/CLIが依存しない既定の選択肢だけを置く ]
# }
class ConflictPolicy(Enum):
    FAIL = "fail"
    SKIP = "skip"
    OVERWRITE = "overwrite"
    RENAME = "rename"
    VERSION = "version"


# {
# 責務: [ ArtifactRef: 成果物1件の参照と状態を保持する ]
# 処理: [ 値を保持するのみで、ファイル操作は行わない ]
# フィールド: [ path: 最終的な出力先, state: 現在の状態, group_id: 同じ出力単位へまとめる識別子（省略可） ]
# 副作用: [ なし ]
# }
@dataclass(frozen=True)
class ArtifactRef:
    path: Path
    state: ArtifactState
    group_id: str = ""
