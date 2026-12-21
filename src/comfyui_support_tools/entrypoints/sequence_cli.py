"""Command-line entrypoint for saving, listing, and running saved sequences."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
import os
from pathlib import Path
import sys
from typing import Any, TextIO

from comfyui_support_tools.applications.sequence.data.processing.a1111_generate_command import (
    A1111GenerateCommand,
)
from comfyui_support_tools.applications.sequence.data.processing.comfyui_generate_command import (
    ComfyUIGenerateCommand,
)
from comfyui_support_tools.applications.sequence.data.processing.ollama_prompt_command import (
    OllamaPromptCommand,
)
from comfyui_support_tools.applications.sequence.data.processing.sequence_store import SequenceStore
from comfyui_support_tools.applications.sequence.data.processing.tagger_command import TaggerCommand
from comfyui_support_tools.applications.sequence.process.processing.sequence_runner import (
    SequenceRunner,
)
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy
from comfyui_support_tools.shared.contracts.sequence_contracts import SequenceRunResult
from comfyui_support_tools.shared.run_manifest_io import write_manifest
from comfyui_support_tools.shared.run_recorder import RunRecorder


DEFAULT_SEQUENCE_DIRECTORY = Path("user_data/input/config/sequences")
SEQUENCE_APPLICATION_ID = "sequence"
SEQUENCE_APPLICATION_VERSION = "1"


# {
# 責務: [ _build_runner: 登録済みコマンドからSequenceRunnerを組み立てる ]
# 処理: [ 1: 4種類のコマンドを名前付きで登録する, 2: SequenceRunnerを生成して返す ]
# 引数: [ なし ]
# 戻り値: [ runner: SequenceRunner ]
# }
def _build_runner() -> SequenceRunner:
    commands = {
        "a1111_generate": A1111GenerateCommand(),
        "comfyui_generate": ComfyUIGenerateCommand(),
        "ollama_prompt": OllamaPromptCommand(),
        "tagger": TaggerCommand(),
    }
    return SequenceRunner(commands)


# {
# 責務: [ _sequence_directory: 手順定義フォルダを決める ]
# 処理: [ 1: 引数の値を使う, 2: なければ環境変数KADOKA_SEQUENCE_DIRを使う, 3: それもなければ既定フォルダを使う, 4: ~を展開する ]
# 引数: [ value: 引数で指定されたフォルダ（None可） ]
# 戻り値: [ directory: Path ]
# }
def _sequence_directory(value: str | None) -> Path:
    configured = value or os.environ.get("KADOKA_SEQUENCE_DIR")
    return Path(configured).expanduser() if configured else DEFAULT_SEQUENCE_DIRECTORY


# {
# 責務: [ _definition_names: フォルダ内の手順定義名を整列して返す ]
# 処理: [ 1: フォルダがなければFileNotFoundErrorにする, 2: *.jsonのファイル名（拡張子なし）を整列する ]
# 引数: [ directory: 定義フォルダ ]
# 戻り値: [ names: 定義名のlist ]
# }
def _definition_names(directory: Path) -> list[str]:
    if not directory.is_dir():
        raise FileNotFoundError(f"sequence directory does not exist: {directory}")
    return sorted(path.stem for path in directory.glob("*.json") if path.is_file())


# {
# 責務: [ _json_value: 結果の値をJSON化可能な型へ再帰的に変換する ]
# 処理: [ 1: Mappingはキーを文字列にして再帰する, 2: list・tupleは要素を再帰する, 3: その他はそのまま返す ]
# 引数: [ value: 変換する値 ]
# 戻り値: [ converted: JSON互換の値 ]
# }
def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


# {
# 責務: [ _result_payload: 実行結果をCLI出力用のdictにする ]
# 処理: [ 1: 定義名と全体の状態を写す, 2: 各手順のid・command・state・errorを写す, 3: inputsとoutputsは_json_valueで変換する ]
# 引数: [ result: SequenceRunResult ]
# 戻り値: [ payload: 出力用のdict ]
# }
def _result_payload(result: SequenceRunResult) -> dict[str, Any]:
    return {
        "sequence_name": result.sequence_name,
        "state": result.state,
        "steps": [
            {
                "step_id": step.step_id,
                "command": step.command,
                "state": step.state,
                "inputs": _json_value(step.inputs),
                "outputs": _json_value(step.outputs),
                "error": step.error,
            }
            for step in result.steps
        ],
    }


# {
# 責務: [ _write_json: JSON値を整形して書き出す ]
# 処理: [ 1: indent 2・ensure_ascii無効で書く, 2: 末尾に改行を書く ]
# 引数: [ stream: 出力先, value: JSON化する値 ]
# 戻り値: [ None ]
# }
def _write_json(stream: TextIO, value: Any) -> None:
    stream.write(json.dumps(value, ensure_ascii=False, indent=2))
    stream.write("\n")


# {
# 責務: [ _parser: sequence CLIの引数定義を組み立てる ]
# 処理: [ 1: 共通の--directoryを定義する, 2: save・list・runのサブコマンドを定義する, 3: runに--manifestを定義する ]
# 引数: [ なし ]
# 戻り値: [ parser: argparse.ArgumentParser ]
# }
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sequence",
        description="List or run GUI-independent saved sequences.",
    )
    parser.add_argument(
        "--directory",
        help="definition folder (default: KADOKA_SEQUENCE_DIR or user_data/input/config/sequences)",
    )
    subparsers = parser.add_subparsers(dest="action", required=True)
    save_parser = subparsers.add_parser("save", help="import a saved sequence definition")
    save_parser.add_argument("source", help="path to an exported sequence JSON file")
    save_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an existing definition with the same name",
    )
    subparsers.add_parser("list", help="list saved sequence names")
    run_parser = subparsers.add_parser("run", help="run one saved sequence")
    run_parser.add_argument("name", help="sequence name (without .json)")
    run_parser.add_argument(
        "--manifest",
        help="also write a Run Manifest JSON to this path; an existing file is never replaced",
    )
    return parser


# {
# 責務: [ main: sequence CLIの入口として、一覧・保存・実行を振り分け、必要なら実行記録を書く ]
# 処理: [ 1: 引数を読む, 2: 一覧・保存・実行のいずれかを行う, 3: runの--manifest指定があれば実行記録を終えてJSONで書く, 4: 失敗は終了コード2で表示する ]
# 引数: [ argv: コマンドライン引数（省略時は実行環境の引数）, stdout: 結果の出力先（省略可）, stderr: 失敗の出力先（省略可）, runner: 実行器（省略可、テスト用の差し替え） ]
# 戻り値: [ code: 終了コード（0成功、1系列の失敗、2CLIのエラー） ]
# 副作用: [ 系列定義の保存、--manifest指定時の記録ファイル作成を行う ]
# エラー: [ OSError/ValueError/JSONDecodeError: 読み書きや解析の失敗は標準エラーへ出して2を返す ]
# 補足: [ 既存の記録ファイルは置き換えない（ConflictPolicy.FAIL） ]
# }
def main(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    runner: SequenceRunner | None = None,
) -> int:
    args = _parser().parse_args(argv)
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    directory = _sequence_directory(args.directory)
    try:
        if args.action == "list":
            _write_json(output, {"sequences": _definition_names(directory)})
            return 0
        if args.action == "save":
            source = Path(args.source).expanduser()
            definition = SequenceStore(source.parent).load(source.stem)
            store = SequenceStore(directory)
            try:
                store.load(definition.name)
            except FileNotFoundError:
                pass
            else:
                if not args.overwrite:
                    raise FileExistsError(
                        f"sequence already exists: {definition.name}; pass --overwrite to replace it"
                    )
            saved_path = store.save(definition)
            _write_json(
                output,
                {"state": "saved", "sequence_name": definition.name, "path": str(saved_path)},
            )
            return 0
        definition = SequenceStore(directory).load(args.name)
        recorder = (
            RunRecorder(
                SEQUENCE_APPLICATION_ID,
                SEQUENCE_APPLICATION_VERSION,
                settings={"sequence_name": definition.name},
            )
            if args.manifest
            else None
        )
        result = (runner or _build_runner()).run(definition, recorder=recorder)
        payload = _result_payload(result)
        if recorder is not None:
            manifest_ref = write_manifest(
                Path(args.manifest).expanduser(),
                recorder.finish(result.state),
                ConflictPolicy.FAIL,
            )
            payload["manifest_path"] = str(manifest_ref.path)
        _write_json(output, payload)
        return 0 if result.state == "done" else 1
    except (OSError, ValueError, json.JSONDecodeError) as error:
        _write_json(errors, {"state": "error", "error": f"{type(error).__name__}: {error}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
