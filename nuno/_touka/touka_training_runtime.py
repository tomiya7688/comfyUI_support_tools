"""Touka学習のデバイス・混合精度・DataLoader設定を決める純粋ロジック（torch非依存でテスト可能）。"""

from __future__ import annotations

import os
from dataclasses import dataclass

# DataLoaderの自動worker数の上限（PCのRAMを他作業と共有するため控えめにする）
MAX_AUTO_WORKERS = 2


# {
#   "責務": {"RuntimeConfig": "学習実行時のデバイス・AMP・DataLoader設定を1つにまとめる不変値"},
#   "フィールド": {
#     "device_type": "cudaまたはcpu",
#     "use_amp": "fp16混合精度（autocast+GradScaler）を使うか",
#     "pin_memory": "DataLoaderでピン留めメモリを使うか",
#     "num_workers": "DataLoaderのworker数",
#     "non_blocking": "ホストからGPUへの転送を非同期にするか"
#   }
# }
@dataclass(frozen=True)
class RuntimeConfig:
    device_type: str
    use_amp: bool
    pin_memory: bool
    num_workers: int
    non_blocking: bool


# {
#   "責務": {"resolve_runtime": "GPU有無と引数からRuntimeConfigを決める。GPUがあれば最大限使い、無ければCPUで動かす"},
#   "処理": ["CUDA有無でデバイスを決める", "amp指定(auto/on/off)をCUDAかつoff以外のときだけ有効にする", "worker数の自動決定とpin_memory/non_blockingを設定する"],
#   "引数": {"cuda_available": "CUDAが使えるか", "amp": "auto/on/off", "num_workers": "-1なら自動、0以上なら指定値", "cpu_count": "論理CPU数(Noneなら取得)"},
#   "戻り値": {"config": "RuntimeConfig"},
#   "エラー": {"ValueError": "ampが不正、またはnum_workersが-1未満"},
#   "補足": ["fp16のみ対応(GTX1080はbf16不可)", "CPUではampを常に無効にする"]
# }
def resolve_runtime(
    cuda_available: bool, amp: str = "auto", num_workers: int = -1, cpu_count: int | None = None
) -> RuntimeConfig:
    if amp not in ("auto", "on", "off"):
        raise ValueError("ampはauto/on/offのいずれかで指定してください")
    if num_workers < -1:
        raise ValueError("num-workersは-1(自動)以上で指定してください")
    device_type = "cuda" if cuda_available else "cpu"
    # ampはCUDAのときだけ有効（offで明示無効）
    use_amp = cuda_available and amp != "off"
    if num_workers == -1:
        cpus = cpu_count if cpu_count is not None else (os.cpu_count() or 1)
        num_workers = min(MAX_AUTO_WORKERS, max(0, cpus // 2)) if cuda_available else 0
    return RuntimeConfig(device_type, use_amp, cuda_available, num_workers, cuda_available)


# {
#   "責務": {"loader_kwargs": "RuntimeConfigからDataLoaderの追加引数を作る"},
#   "処理": ["pin_memoryとnum_workersを入れる", "workerが1以上のときだけprefetch_factorを入れる"],
#   "引数": {"config": "RuntimeConfig"},
#   "戻り値": {"kwargs": "DataLoaderへ渡す辞書"},
#   "補足": ["persistent_workersは使わない(エポックごとのdataset.seed更新をworkerへ反映するため)"]
# }
def loader_kwargs(config: RuntimeConfig) -> dict:
    kwargs: dict = {"num_workers": config.num_workers, "pin_memory": config.pin_memory}
    if config.num_workers > 0:
        kwargs["prefetch_factor"] = 2
    return kwargs


# {
#   "責務": {"should_step": "勾配累積で、このバッチの後にoptimizer.stepするかを判定する"},
#   "処理": ["累積回数に達したか、最終バッチかを判定する"],
#   "引数": {"batch_index": "0始まりのバッチ番号", "batch_count": "総バッチ数", "accum_steps": "累積回数(1以上)"},
#   "戻り値": {"should_step": "stepするか"}
# }
def should_step(batch_index: int, batch_count: int, accum_steps: int) -> bool:
    return (batch_index + 1) % accum_steps == 0 or batch_index + 1 == batch_count


# {
#   "責務": {"group_size": "勾配累積で、このバッチが属するグループの実バッチ数を返す(端数グループの勾配スケール補正用)"},
#   "処理": ["グループ開始位置を求める", "総バッチ数を超えない長さを返す"],
#   "引数": {"batch_index": "0始まりのバッチ番号", "batch_count": "総バッチ数", "accum_steps": "累積回数(1以上)"},
#   "戻り値": {"size": "このグループの実バッチ数"}
# }
def group_size(batch_index: int, batch_count: int, accum_steps: int) -> int:
    start = (batch_index // accum_steps) * accum_steps
    return min(accum_steps, batch_count - start)
