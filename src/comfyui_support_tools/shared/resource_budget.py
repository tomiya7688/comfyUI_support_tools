"""資源（gpu / cpu / vram_mb など）の同時使用量を上限内に制限する共有ユーティリティ。"""

import threading


# {
# 責務: [ _validate_capacities: 資源上限の辞書が正の整数だけで構成されているか検証する ]
# 処理: [ 1: 辞書の各値が int かつ 0 より大きいか確かめる, 2: 不正な値があれば ValueError にする ]
# 引数: [ max_concurrent: 資源名をキーにした上限値の辞書 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 上限が正の整数でない ]
# 副作用: [ なし ]
# }
def _validate_capacities(max_concurrent: dict[str, int]) -> None:
    # 資源ごとに上限値を確認する
    for name, capacity in max_concurrent.items():
        # bool は int の派生型なので除外する
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
            raise ValueError(f"資源 {name} の上限は正の整数である必要があります: {capacity!r}")


# {
# 責務: [ ResourceBudget: 資源ごとの使用量を上限内に保ち、超過する取得を待たずに拒否する ]
# 処理: [ 1: 資源ごとの上限を検証して保持する, 2: 取得要求が上限を超えない時だけ使用量を増やす, 3: 解放で使用量を減らし負になることを防ぐ ]
# フィールド: [ _capacity: 資源名から上限値へのマップ, _in_use: 資源名から現在の使用量へのマップ, _lock: 使用量更新を直列化する排他ロック ]
# 補足: [ 取得はブロックせず即座に True/False を返す。複数スレッドから安全に呼べる ]
# }
class ResourceBudget:
    # {
    # 責務: [ __init__: 資源上限を検証して使用量0で初期化する ]
    # 処理: [ 1: 上限の辞書を検証する, 2: 上限と使用量の辞書を作る, 3: 排他ロックを作る ]
    # 引数: [ max_concurrent: 資源名をキーにした正の整数の上限値の辞書 ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 上限が正の整数でない ]
    # 副作用: [ 引数の辞書はコピーして保持するため、呼び出し元の変更は反映されない ]
    # }
    def __init__(self, max_concurrent: dict[str, int]) -> None:
        # 上限値が不正なら早めに失敗させる
        _validate_capacities(max_concurrent)
        # 呼び出し元の辞書と切り離すためコピーする
        self._capacity: dict[str, int] = dict(max_concurrent)
        # 全資源の使用量を0で始める
        self._in_use: dict[str, int] = {name: 0 for name in self._capacity}
        # 使用量の読み書きを直列化する
        self._lock = threading.Lock()

    # {
    # 責務: [ try_acquire: 資源を指定量だけ確保できるか判定し、可能なら確保する ]
    # 処理: [ 1: 資源が存在するか確認する, 2: 確保後の使用量が上限以下か判定する, 3: 以下なら使用量を増やして True を返す, 4: 超えるなら使用量を変えず False を返す ]
    # 引数: [ resource: 資源名, amount: 確保する量（既定値 1） ]
    # 戻り値: [ bool: 確保できた時 True、上限超過で確保しなかった時 False ]
    # エラー: [ KeyError: 未知の資源名, ValueError: amount が正の整数でない ]
    # 副作用: [ 確保できた時だけ資源の使用量が増える ]
    # }
    def try_acquire(self, resource: str, amount: int = 1) -> bool:
        # 量が正の整数か確かめる
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError(f"確保量は正の整数である必要があります: {amount!r}")
        with self._lock:
            # 未知の資源なら KeyError にする
            capacity = self._capacity[resource]
            # 確保後の使用量を求める
            next_in_use = self._in_use[resource] + amount
            # 上限を超える時は状態を変えずに拒否する
            if next_in_use > capacity:
                return False
            # 上限内なら使用量を増やす
            self._in_use[resource] = next_in_use
            return True

    # {
    # 責務: [ release: 確保した資源を指定量だけ返却する ]
    # 処理: [ 1: 資源が存在するか確認する, 2: 返却後の使用量が0未満にならないか判定する, 3: 問題なければ使用量を減らす ]
    # 引数: [ resource: 資源名, amount: 返却する量（既定値 1） ]
    # 戻り値: [ なし ]
    # エラー: [ KeyError: 未知の資源名, ValueError: amount が正の整数でない、または使用量より多く返却しようとした ]
    # 副作用: [ 資源の使用量が減る。エラー時は変更しない ]
    # }
    def release(self, resource: str, amount: int = 1) -> None:
        # 量が正の整数か確かめる
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError(f"返却量は正の整数である必要があります: {amount!r}")
        with self._lock:
            # 未知の資源なら KeyError にする
            current = self._in_use[resource]
            # 使用量を下回る返却は不正として拒否する
            if current - amount < 0:
                raise ValueError(
                    f"資源 {resource} の使用量を負にする返却です: 使用量 {current}, 返却 {amount}"
                )
            self._in_use[resource] = current - amount

    # {
    # 責務: [ available: 資源の現在の空き量を返す ]
    # 処理: [ 1: 資源が存在するか確認する, 2: 上限から使用量を引いた空き量を求める ]
    # 引数: [ resource: 資源名 ]
    # 戻り値: [ int: 空き量（0 以上） ]
    # エラー: [ KeyError: 未知の資源名 ]
    # 副作用: [ なし ]
    # }
    def available(self, resource: str) -> int:
        with self._lock:
            # 未知の資源なら KeyError にする
            return self._capacity[resource] - self._in_use[resource]
