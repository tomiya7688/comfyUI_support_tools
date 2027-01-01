"""Long Job Control: 長時間ジョブの協調キャンセルと、完了済みステップからの再開を提供する。

ジョブの実行内容を知らず、キャンセル要求の伝達と完了結果のチェックポイント保存だけを行う。
"""

import threading
from collections.abc import Callable, Iterable


# {
# 責務: [ JobCancelled: キャンセル要求を受けてジョブを中断したことを示す例外 ]
# フィールド: []
# 処理: [ 1: Exceptionを継承する, 2: 呼び出し元がキャンセルとして識別できるようにする ]
# 引数: []
# 戻り値: []
# エラー: [ JobCancelled: キャンセルトークンが要求済みの時に送出される ]
# 補足: [ Exceptionのサブクラスなので、汎用の例外処理で捕捉されうる点に注意する ]
# }
class JobCancelled(Exception):
    pass


# {
# 責務: [ CancelToken: ジョブ間で共有するキャンセル要求の状態を管理する ]
# 処理: [ 1: threading.Eventで未キャンセル状態を保持する, 2: cancel()で要求を立てる, 3: 要求済みならraise_if_cancelled()で中断する ]
# フィールド: [ _event: キャンセル要求の有無を保持するthreading.Event ]
# 補足: [ 一度キャンセルされたトークンは元に戻さない ]
# }
class CancelToken:
    # {
    # 責務: [ __init__: 未キャンセル状態のトークンを作る ]
    # 処理: [ 1: キャンセル要求を保持する内部イベントを作る ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 新しいthreading.Eventを生成する ]
    # }
    def __init__(self) -> None:
        # キャンセル要求を保持するイベント
        self._event = threading.Event()

    # {
    # 責務: [ cancel: キャンセル要求を立てる ]
    # 処理: [ 1: 内部イベントをセットする ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ このトークンを共有する全てのジョブがキャンセル要求を観測する ]
    # }
    def cancel(self) -> None:
        self._event.set()

    # {
    # 責務: [ is_cancelled: キャンセル要求が立っているかを返す ]
    # 処理: [ 1: 内部イベントの状態を読む ]
    # 引数: []
    # 戻り値: [ bool: キャンセル要求済みならTrue ]
    # }
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    # {
    # 責務: [ raise_if_cancelled: キャンセル要求済みなら例外で中断する ]
    # 処理: [ 1: キャンセル要求の有無を確認する, 2: 要求済みならJobCancelledを送出する ]
    # 引数: []
    # 戻り値: []
    # エラー: [ JobCancelled: キャンセル要求が立っている ]
    # }
    def raise_if_cancelled(self) -> None:
        if self.is_cancelled():
            raise JobCancelled("ジョブはキャンセルされました")


# {
# 責務: [ run_with_checkpoints: 長時間ジョブのステップを順に実行し、完了した結果をチェックポイントへ保存する ]
# 処理: [ 1: 各ステップの前にキャンセル要求を確認する, 2: 保存済みの完了結果があるステップは実行せず結果を再利用する, 3: 未完了のステップを実行し結果をチェックポイントへ追加する, 4: 全ステップの結果を順に返す ]
# 引数: [ steps: 順に実行する引数なしの呼び出し可能オブジェクトの列, checkpoint_store: ジョブID別の完了結果リストを保持する辞書, job_id: チェックポイントを識別するジョブID, token: キャンセル要求を保持するCancelToken ]
# 戻り値: [ list[object]: 全ステップの結果を実行順に並べたリスト ]
# 副作用: [ checkpoint_store[job_id] に完了済みステップの結果を順に追加する ]
# エラー: [ JobCancelled: 実行前または実行中にキャンセル要求を検出した。完了済みの結果はcheckpoint_storeに残る ]
# 補足: [ 再開は完了済みの先頭からの連続した結果を前提とするため、ステップ列は同じ順序で渡す必要がある ]
# }
def run_with_checkpoints(
    steps: Iterable[Callable[[], object]],
    checkpoint_store: dict,
    job_id: str,
    token: CancelToken,
) -> list[object]:
    # 当該ジョブの完了済み結果リストを取得する（無ければ作る）
    completed = checkpoint_store.setdefault(job_id, [])
    # 呼び出し元へ返す全ステップの結果
    results: list[object] = []
    for index, step in enumerate(steps):
        # 各ステップの前にキャンセル要求を確認する
        token.raise_if_cancelled()
        # 再開時は完了済みの結果を再利用して実行を省く
        if index < len(completed):
            results.append(completed[index])
            continue
        # 未完了のステップを実行し、結果を保存する
        result = step()
        completed.append(result)
        results.append(result)
    # 最後のステップ実行中のキャンセルは次の反復で検出されないため、返す直前にも確認する（完了済みの結果はcheckpoint_storeに残す）
    token.raise_if_cancelled()
    return results
