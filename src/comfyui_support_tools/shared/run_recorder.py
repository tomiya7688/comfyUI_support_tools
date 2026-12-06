"""Shared Run Recorder: collects one execution's facts and freezes them into a RunManifest.

Application固有の項目を知らず、開始・成果物・警告・失敗・終了の順に事実を積むだけを行う。
"""

import copy
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from comfyui_support_tools.shared.contracts.run_manifest import (
    InputRef,
    OutputRef,
    Reproducibility,
    RunManifest,
)

RUN_SCHEMA_VERSION = "1"


# {
# 責務: [ utc_now_iso: 現在のUTC時刻をISO 8601の文字列で返す ]
# 処理: [ 1: UTCの現在時刻を取る, 2: タイムゾーン付きのISO 8601文字列にする ]
# 引数: []
# 戻り値: [ text: ISO 8601の時刻文字列 ]
# 副作用: [ なし ]
# }
def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# {
# 責務: [ new_run_id: 実行を一意に示すIDを作る ]
# 処理: [ 1: UUID4を作る, 2: 16進文字列にする ]
# 引数: []
# 戻り値: [ run_id: 新しい実行ID ]
# 副作用: [ なし ]
# }
def new_run_id() -> str:
    return uuid.uuid4().hex


# {
# 責務: [ RunRecorder: 1回の実行の事実を積み、終了時に不変のRunManifestを作る ]
# 処理: [ 1: 開始時に識別子と時刻を決める, 2: 成果物・警告・失敗・判断を追記する, 3: finishで不変の記録を作る ]
# フィールド: [ _application_id/_application_version: Application名と版, _reproducibility: 再現性区分, _clock: 時刻を返す関数, _started_at: 開始時刻, _run_id: 実行ID, _seeds/_inputs/_outputs/_warnings/_errors/_decisions: 追記された事実, _settings/_backend_versions/_environment/_overrides: 辞書, _parent_run_id: 親の実行ID, _finished: 終了済みかどうか ]
# 副作用: [ なし（時刻とIDは引数で差し替えられる） ]
# エラー: [ RuntimeError: 終了後に追記しようとした時 ]
# 補足: [ 辞書は入れ子も含めて深くコピーし、呼び出し側の後からの変更が記録へ混ざらないようにする ]
# }
class RunRecorder:
    # {
    # 責務: [ __init__: 実行の開始情報を受け取り、記録の土台を作る ]
    # 処理: [ 1: 引数を保持する, 2: 実行IDと開始時刻を決める, 3: 追記用の空の入れ物を作る ]
    # 引数: [ application_id: Application名, application_version: その版, reproducibility: 再現性区分, settings: 解決済みの設定, backend_versions: backend・modelなどの版, environment: 環境の要約, parent_run_id: 親の実行ID, run_id: 実行ID（省略時は新規）, clock: 時刻を返す関数（省略時は現在時刻）, seeds: 使った乱数seed の列 ]
    # 戻り値: []
    # 副作用: [ なし ]
    # }
    def __init__(
        self,
        application_id: str,
        application_version: str,
        reproducibility: Reproducibility = Reproducibility.BEST_EFFORT,
        settings: dict | None = None,
        backend_versions: dict | None = None,
        environment: dict | None = None,
        parent_run_id: str = "",
        run_id: str | None = None,
        clock: Callable[[], str] = utc_now_iso,
        seeds: tuple[int, ...] = (),
    ) -> None:
        self._application_id = application_id
        self._application_version = application_version
        self._reproducibility = reproducibility
        self._clock = clock
        self._run_id = run_id or new_run_id()
        self._started_at = clock()
        self._settings = copy.deepcopy(dict(settings or {}))
        self._backend_versions = copy.deepcopy(dict(backend_versions or {}))
        self._environment = copy.deepcopy(dict(environment or {}))
        self._parent_run_id = parent_run_id
        self._seeds = list(seeds)
        self._inputs: list[InputRef] = []
        self._outputs: list[OutputRef] = []
        self._warnings: list[str] = []
        self._errors: list[str] = []
        self._decisions: list[str] = []
        self._overrides: dict = {}
        self._finished = False

    # {
    # 責務: [ run_id: この実行のIDを返す ]
    # 処理: [ 保持している実行IDを返す ]
    # 引数: []
    # 戻り値: [ run_id: 実行ID ]
    # 副作用: [ なし ]
    # }
    @property
    def run_id(self) -> str:
        return self._run_id

    # {
    # 責務: [ _ensure_open: 終了していないことを確かめる ]
    # 処理: [ 終了済みなら例外を投げる ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ なし ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def _ensure_open(self) -> None:
        if self._finished:
            raise RuntimeError("終了済みの実行記録には追記できません")

    # {
    # 責務: [ add_input: 入力1件を記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 入力参照を追加する ]
    # 引数: [ ref_id: パスまたはID, size_bytes: サイズ, digest: ハッシュ値（省略可） ]
    # 戻り値: []
    # 副作用: [ 入力の記録に追加する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def add_input(self, ref_id: str, size_bytes: int = -1, digest: str = "") -> None:
        self._ensure_open()
        self._inputs.append(InputRef(ref_id=ref_id, size_bytes=size_bytes, digest=digest))

    # {
    # 責務: [ add_output: 出力1件を記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 出力参照を追加する ]
    # 引数: [ path: 出力先, state: 成果物の状態名, group_id: 出力単位の識別子（省略可）]
    # 戻り値: []
    # 副作用: [ 出力の記録に追加する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def add_output(self, path: str, state: str, group_id: str = "") -> None:
        self._ensure_open()
        self._outputs.append(OutputRef(path=path, state=state, group_id=group_id))

    # {
    # 責務: [ add_warning: 警告を記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 警告文を追加する ]
    # 引数: [ message: 警告文 ]
    # 戻り値: []
    # 副作用: [ 警告の記録に追加する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def add_warning(self, message: str) -> None:
        self._ensure_open()
        self._warnings.append(message)

    # {
    # 責務: [ add_error: 失敗を記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 失敗の文を追加する ]
    # 引数: [ message: 失敗の内容 ]
    # 戻り値: []
    # 副作用: [ 失敗の記録に追加する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def add_error(self, message: str) -> None:
        self._ensure_open()
        self._errors.append(message)

    # {
    # 責務: [ add_decision: 途中の判断を記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 判断の文を追加する ]
    # 引数: [ message: 判断の内容 ]
    # 戻り値: []
    # 副作用: [ 判断の記録に追加する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def add_decision(self, message: str) -> None:
        self._ensure_open()
        self._decisions.append(message)

    # {
    # 責務: [ record_override: ユーザーによる上書きを1件記録する ]
    # 処理: [ 1: 終了前か確かめる, 2: 項目と値を上書きの記録に入れる ]
    # 引数: [ key: 上書きした項目名, value: 上書き後の値 ]
    # 戻り値: []
    # 副作用: [ 上書きの記録を更新する ]
    # エラー: [ RuntimeError: 終了済みの時 ]
    # }
    def record_override(self, key: str, value: object) -> None:
        self._ensure_open()
        self._overrides[key] = copy.deepcopy(value)

    # {
    # 責務: [ finish: 実行を終え、不変のRunManifestを返す ]
    # 処理: [ 1: 終了済みにする, 2: 終了時刻を決める, 3: 追記された事実を凍結して記録を作る ]
    # 引数: [ status: 実行結果の状態名 ]
    # 戻り値: [ manifest: 不変の実行記録 ]
    # 副作用: [ 以後の追記を受け付けなくする ]
    # エラー: [ RuntimeError: 既に終了している時 ]
    # }
    def finish(self, status: str) -> RunManifest:
        self._ensure_open()
        self._finished = True
        finished_at = self._clock()
        return RunManifest(
            run_id=self._run_id,
            application_id=self._application_id,
            application_version=self._application_version,
            schema_version=RUN_SCHEMA_VERSION,
            started_at=self._started_at,
            finished_at=finished_at,
            status=status,
            reproducibility=self._reproducibility,
            seeds=tuple(self._seeds),
            inputs=tuple(self._inputs),
            settings=copy.deepcopy(self._settings),
            backend_versions=copy.deepcopy(self._backend_versions),
            environment=copy.deepcopy(self._environment),
            outputs=tuple(self._outputs),
            warnings=tuple(self._warnings),
            errors=tuple(self._errors),
            decisions=tuple(self._decisions),
            parent_run_id=self._parent_run_id,
            overrides=copy.deepcopy(self._overrides),
        )
