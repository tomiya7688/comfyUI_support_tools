"""モデル学習の実行を組み立てる。計画を保存し、専用環境の Python で学習本体を起動する。

画面（タブ）はこの関数を呼ぶだけにし、学習の手順は画面から切り離しておく。
学習本体（tools/model_training/lora_trainer.py）は専用環境の Python で動かす。
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

from .model_training_env import ensure_environment, environment_dir, venv_python
from .model_training_plan import TrainingInputs, build_plan, validate_inputs, write_plan

TRAINER_RELATIVE = Path("tools") / "model_training" / "lora_trainer.py"


# {
#   責務: [app_root: アプリの根のフォルダを返す。配布版では実行ファイルの場所、開発時はソースの根]
#   処理: [1: 配布版（frozen）なら実行ファイルの親を返す, 2: 開発時はこのファイルから3つ上を返す]
#   引数: []
#   戻り値: [Path: アプリの根]
# }
def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


PLAN_DIR_RELATIVE = Path("user_data") / "input" / "models" / "model_training"


# {
#   責務: [trainer_command: 専用環境の Python で学習本体を起動するコマンドを作る]
#   処理: [1: 学習本体の場所を決める, 2: 計画ファイルと装置の指定を並べる]
#   引数: [root: プロジェクトの根, python: 専用環境の Python, plan_path: 計画JSONのパス, device: 使う装置（auto・cuda・mps・cpu）]
#   戻り値: [list[str]: 実行するコマンド]
# }
def trainer_command(root: Path, python: Path, plan_path: Path, device: str) -> list[str]:
    return [
        str(python),
        str(Path(root) / TRAINER_RELATIVE),
        "--plan",
        str(plan_path),
        "--device",
        device,
    ]


# {
#   責務: [run_training: 入力を検証し、専用環境を用意して、学習本体を起動し終わるまで待つ]
#   処理: [1: 入力を検証する, 2: 専用環境を用意する, 3: 計画を保存する, 4: 学習本体を起動して出力を1行ずつ渡す, 5: 終了コードを返す]
#   引数: [root: プロジェクトの根, inputs: 画面の入力, log: 1行ごとの表示関数]
#   戻り値: [int: 学習本体の終了コード（0が成功）]
#   エラー: [入力の不備・専用環境の用意の失敗は理由を log へ出し、学習は始めず 1 を返す]
#   副作用: [計画JSONを保存する。学習本体を子プロセスとして起動する]
# }
def run_training(root: Path, inputs: TrainingInputs, log: Callable[[str], None]) -> int:
    errors = validate_inputs(inputs)
    if errors:
        for message in errors:
            log(f"・{message}")
        return 1
    trainer = Path(root) / TRAINER_RELATIVE
    if not trainer.is_file():
        log(f"学習本体が見つかりません: {trainer}。アプリを作り直してください。")
        return 1
    if not ensure_environment(root, log=log):
        return 1
    # 実行ごとに別の計画ファイルを作り、別の起動と上書きし合わないようにする
    plan_path = write_plan(
        build_plan(inputs),
        Path(root) / PLAN_DIR_RELATIVE / f"training_plan_{uuid.uuid4().hex[:12]}.json",
    )
    log(f"計画を保存しました: {plan_path}")
    python = venv_python(environment_dir(root))
    command = trainer_command(root, python, plan_path, inputs.device)
    try:
        # 子の出力も UTF-8 にそろえる（Windows の既定の文字コードで日本語が崩れないように）
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "utf-8"
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=environment,
        )
    except OSError as error:
        log(f"学習本体を起動できませんでした: {error}")
        return 1
    assert process.stdout is not None
    for line in process.stdout:
        log(line.rstrip("\n"))
    return process.wait()
