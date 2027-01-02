from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy
from comfyui_support_tools.shared.flat_file_copy_plan import COPY, FlatCopyPlan

MANIFEST_NAME = "flat_copy_manifest.json"


# {
#   責務: [execute_plan: 実行前に確定した転送予定をそのまま実行し、結果をまとめる]
#   処理: [1: 転送対象ごとにコピーまたは移動する, 2: 失敗を記録して処理を続ける, 3: 件数と明細を返す]
#   引数: [plan: 転送予定, operation: 操作種別(copy/move), dry_run: 実行せず件数だけ返すか]
#   戻り値: [dict: 件数・明細・失敗一覧を含む結果]
#   副作用: [dry_runが偽のときファイルをコピーまたは移動する]
#   補足: [計画の順序と名前をそのまま使うため、実行中の再走査は行わない]
# }
def execute_plan(plan: FlatCopyPlan, operation: str, dry_run: bool = True) -> dict[str, object]:
    copied = 0
    moved = 0
    entries: list[dict[str, object]] = []
    failures: list[dict[str, str]] = []
    for entry in plan.planned:
        record: dict[str, object] = {
            "source": str(entry.source),
            "target": str(entry.target),
            "done": False,
        }
        if not dry_run:
            try:
                entry.target.parent.mkdir(parents=True, exist_ok=True)
                if operation == COPY:
                    shutil.copy2(entry.source, entry.target)
                    copied += 1
                else:
                    shutil.move(str(entry.source), str(entry.target))
                    moved += 1
                record["done"] = True
            except OSError as error:
                failures.append(
                    {
                        "source": str(entry.source),
                        "target": str(entry.target),
                        "error": str(error),
                    }
                )
                record["error"] = str(error)
        entries.append(record)
    return {
        "operation": operation,
        "dry_run": dry_run,
        "planned": len(plan.planned),
        "skipped": len(plan.skipped),
        "renamed": plan.renamed,
        "copied": copied,
        "moved": moved,
        "failures": failures,
        "entries": entries,
    }


# {
#   責務: [write_manifest: 転送結果を出力フォルダへ原子的に記録する]
#   処理: [1: 記録用のJSONへ整形する, 2: UTF-8で原子的に書き込む, 3: 書き込んだパスを返す]
#   引数: [result: execute_planの結果, destination_dir: 出力フォルダ]
#   戻り値: [Path: 書き込んだmanifestのパス]
#   副作用: [出力フォルダへmanifestファイルを作成または置き換える]
#   エラー: [OSError: 書き込みに失敗した場合]
#   補足: [dry_runの結果は記録しない前提で、呼出し側が実行時だけ呼ぶ]
# }
def write_manifest(result: dict[str, object], destination_dir: Path) -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    payload = dict(result)
    payload["recorded_at"] = datetime.now(timezone.utc).isoformat()
    target = destination_dir / MANIFEST_NAME
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    atomic_write_bytes(target, text.encode("utf-8"), policy=ConflictPolicy.OVERWRITE)
    return target
