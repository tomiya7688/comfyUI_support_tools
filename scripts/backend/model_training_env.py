"""モデル学習の専用環境を、利用者の手作業なしで用意する。

user_data/training_env に専用の venv を作り、固定版の学習ライブラリを入れる。
NVIDIA GPU があれば CUDA 版の torch を、無ければ CPU 版を入れる。
導入済みかどうかは環境内の印（ready.json）で判定し、同じ条件なら何もしない。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ENV_RELATIVE_DIR = Path("user_data") / "training_env"
MARKER_NAME = "ready.json"
TORCH_INDEX_CUDA = "https://download.pytorch.org/whl/cu121"
TORCH_INDEX_CPU = "https://download.pytorch.org/whl/cpu"
# 学習の再現性のため版を固定する。上げる時はこの表と試験を一緒に更新する。
PINNED_PACKAGES = (
    "torch==2.5.1",
    "torchvision==0.20.1",
    "diffusers==0.31.0",
    "transformers==4.46.3",
    "accelerate==1.1.1",
    "peft==0.13.2",
    "safetensors==0.4.5",
    "pillow",
    "numpy",
)


# {
#   責務: [environment_dir: 学習専用環境のフォルダを返す]
#   処理: [1: プロジェクトの根からの相対位置を合わせる]
#   引数: [root: プロジェクトの根]
#   戻り値: [Path: 学習専用環境のフォルダ]
# }
def environment_dir(root: Path) -> Path:
    return Path(root) / ENV_RELATIVE_DIR


# {
#   責務: [venv_python: 専用環境の中の Python 実行ファイルのパスを返す]
#   処理: [1: Windows か他OSかで場所を選ぶ, 2: 環境フォルダ内のパスを返す]
#   引数: [env_dir: 学習専用環境のフォルダ]
#   戻り値: [Path: 専用環境の Python]
# }
def venv_python(env_dir: Path) -> Path:
    if os.name == "nt":
        return env_dir / "venv" / "Scripts" / "python.exe"
    return env_dir / "venv" / "bin" / "python"


# {
#   責務: [has_nvidia_gpu: NVIDIA の GPU が使える環境かを調べる]
#   処理: [1: nvidia-smi の場所を探す, 2: 見つかれば実行して成功したかを返す]
#   引数: []
#   戻り値: [bool: GPU を使える見込みがあれば True]
# }
def has_nvidia_gpu() -> bool:
    smi = shutil.which("nvidia-smi")
    if smi is None:
        return False
    try:
        result = subprocess.run(
            [smi, "-L"], capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


# {
#   責務: [choose_torch_index: GPU の有無に合わせて torch の配布元を選ぶ]
#   処理: [1: GPU があれば CUDA 版の配布元、無ければ CPU 版の配布元を返す]
#   引数: [gpu: NVIDIA GPU の有無]
#   戻り値: [str: torch の配布元のURL]
# }
def choose_torch_index(gpu: bool) -> str:
    return TORCH_INDEX_CUDA if gpu else TORCH_INDEX_CPU


# {
#   責務: [requirements_fingerprint: 導入する版の組み合わせから指紋を作り、版が変わったかを判定できるようにする]
#   処理: [1: 版の一覧と配布元を連結する, 2: SHA-256 の先頭を返す]
#   引数: [torch_index: torch の配布元のURL]
#   戻り値: [str: 指紋の文字列]
# }
def requirements_fingerprint(torch_index: str) -> str:
    text = "\n".join(PINNED_PACKAGES) + "\n" + torch_index
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# {
#   責務: [needs_setup: 専用環境の用意が必要かを、印と指紋で判定する]
#   処理: [1: Python が無ければ必要, 2: 印が無い・壊れていれば必要, 3: 指紋が違えば必要, 4: どれでもなければ不要]
#   引数: [env_dir: 学習専用環境のフォルダ, torch_index: torch の配布元のURL]
#   戻り値: [bool: 用意が必要ならTrue]
# }
def needs_setup(env_dir: Path, torch_index: str) -> bool:
    if not venv_python(env_dir).is_file():
        return True
    marker = env_dir / MARKER_NAME
    if not marker.is_file():
        return True
    try:
        recorded = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True
    return recorded.get("fingerprint") != requirements_fingerprint(torch_index)


# {
#   責務: [build_setup_commands: 専用環境の作成と導入に使うコマンドの一覧を作る]
#   処理: [1: venv の作成を並べる, 2: torch を配布元付きで入れる, 3: 残りの固定版を入れる]
#   引数: [base_python: 作成に使う Python, env_dir: 学習専用環境のフォルダ, torch_index: torch の配布元のURL, force_torch: 既存の torch を入れ直すか]
#   戻り値: [list[list[str]]: 実行するコマンドの一覧]
# }
def build_setup_commands(
    base_python: str, env_dir: Path, torch_index: str, force_torch: bool = False
) -> list[list[str]]:
    python = str(venv_python(env_dir))
    venv_dir = str(env_dir / "venv")
    torch_packages = [
        pkg for pkg in PINNED_PACKAGES if pkg.startswith(("torch==", "torchvision=="))
    ]
    other_packages = [pkg for pkg in PINNED_PACKAGES if pkg not in torch_packages]
    return [
        [base_python, "-m", "venv", venv_dir],
        [python, "-m", "pip", "install", "--upgrade", "pip"],
        [
            python,
            "-m",
            "pip",
            "install",
            *(["--force-reinstall"] if force_torch else []),
            "--index-url",
            torch_index,
            *torch_packages,
        ],
        [python, "-m", "pip", "install", *other_packages],
    ]


# {
#   責務: [ensure_environment: 専用環境が無ければ作って導入し、印を書く。既にあれば何もしない]
#   処理: [1: GPU の有無と配布元を決める, 2: 用意が要るか判定する, 3: コマンドを順に実行する, 4: 成功したら指紋の印を書く]
#   引数: [root: プロジェクトの根, base_python: 作成に使う Python, runner: コマンド実行関数, log: 進み具合を出す関数]
#   戻り値: [bool: 専用環境が使える状態ならTrue]
#   エラー: [コマンドが失敗した時は False を返し、理由をlogへ出す]
# }
def ensure_environment(
    root: Path,
    base_python: str | None = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    log: Callable[[str], None] = print,
    gpu: bool | None = None,
) -> bool:
    env_dir = environment_dir(root)
    gpu_available = has_nvidia_gpu() if gpu is None else gpu
    torch_index = choose_torch_index(gpu_available)
    if not needs_setup(env_dir, torch_index):
        log("学習の専用環境は導入済みです。")
        return True
    env_dir.mkdir(parents=True, exist_ok=True)
    python = base_python or sys.executable
    log(f"学習の専用環境を用意します（{'GPU（CUDA）' if gpu_available else 'CPU'} 版）。")
    # 印が既にあれば以前の導入があるので、torch の配布元が変わった分を入れ直す
    force_torch = (env_dir / MARKER_NAME).is_file()
    for command in build_setup_commands(python, env_dir, torch_index, force_torch):
        log("実行: " + " ".join(command[-3:]))
        result = runner(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            log(f"導入に失敗しました: {(result.stderr or '').strip()[-400:]}")
            return False
    marker = env_dir / MARKER_NAME
    marker.write_text(
        json.dumps(
            {"fingerprint": requirements_fingerprint(torch_index), "torch_index": torch_index},
            indent=2,
        ),
        encoding="utf-8",
    )
    log("学習の専用環境の用意が終わりました。")
    return True
