"""分類結果から copy / move の計画を作る純粋ロジック。ファイルI/Oは行わない。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# 操作種別: copy は移動元を残し、move は移動元を移す
TRANSFER_OPERATION_COPY = "copy"
TRANSFER_OPERATION_MOVE = "move"
_SUPPORTED_OPERATIONS = (TRANSFER_OPERATION_COPY, TRANSFER_OPERATION_MOVE)
# 出力先ラベルとして使えない値（出力ルート外や自身を指すため）
_INVALID_LABEL_NAMES = frozenset({"", ".", ".."})
# ラベルに含めてはいけない区切り文字（ラベルが複数階層を作らないようにする）
_PATH_SEPARATORS = ("/", "\\")


# {
#   責務: [
#     TransferPlanEntry: 1件のcopy / move計画を表す不変データ
#   ]
#   フィールド: [
#     operation: 操作種別（copy または move）
#     source: 移動元パス
#     destination: 移動先パス
#   ]
# }
@dataclass(frozen=True)
class TransferPlanEntry:
    operation: str
    source: Path
    destination: Path


# {
#   責務: [_validate_operation: 操作種別が copy / move のいずれかか検証する]
#   処理: [
#     1: 操作種別がサポート対象に含まれるかを確認する
#   ]
#   引数: [
#     operation: 検証対象の操作種別
#   ]
#   戻り値: [なし]
#   エラー: [
#     ValueError: copy / move 以外の値が渡された場合
#   ]
# }
def _validate_operation(operation: str) -> None:
    if operation not in _SUPPORTED_OPERATIONS:
        raise ValueError(
            f"未対応の操作種別です: {operation!r}（copy または move を指定してください）"
        )


# {
#   責務: [_validate_label: 出力先ラベルが1階層の安全な名前か検証する]
#   処理: [
#     1: 空・"."・".."ではないかを確認する
#     2: 区切り文字を含まないかを確認する
#   ]
#   引数: [
#     label: 検証対象の出力先ラベル
#   ]
#   戻り値: [なし]
#   エラー: [
#     ValueError: ラベルが空、予約名、または区切り文字を含む場合
#   ]
# }
def _validate_label(label: str) -> None:
    if label in _INVALID_LABEL_NAMES:
        raise ValueError(f"出力先ラベルとして使えない値です: {label!r}")
    if any(separator in label for separator in _PATH_SEPARATORS):
        raise ValueError(f"出力先ラベルに区切り文字を含めることはできません: {label!r}")


# {
#   責務: [_build_entry: 1件の分類結果から移動元と移動先の組を作る]
#   処理: [
#     1: 移動元パスからファイル名を取得する
#     2: 出力ルート / ラベル / ファイル名 を移動先として組み立てる
#     3: 操作種別を付けて計画を返す
#   ]
#   引数: [
#     operation: 操作種別（copy または move）
#     source_text: 移動元パス文字列
#     label: 出力先ラベル
#     output_root: 出力ルートのパス
#   ]
#   戻り値: [
#     entry: 生成したcopy / move計画
#   ]
#   エラー: [
#     ValueError: 移動元からファイル名を取得できない場合
#   ]
# }
def _build_entry(
    operation: str, source_text: str, label: str, output_root: Path
) -> TransferPlanEntry:
    source = Path(source_text)
    if source.name == "":
        raise ValueError(f"移動元パスからファイル名を取得できません: {source_text!r}")
    destination = output_root / label / source.name
    return TransferPlanEntry(operation=operation, source=source, destination=destination)


# {
#   責務: [
#     build_transfer_plan: 分類結果からcopy / moveの計画を決定的な順序で作る
#   ]
#   処理: [
#     1: 操作種別と出力ルートを検証する
#     2: 各(パス, ラベル)から移動先を組み立て、ラベルを検証する
#     3: 同じ移動先を同じ移動元が指す重複は1件にまとめる
#     4: 同じ移動先へ別の移動元が向かう衝突は拒否する
#     5: 移動先パスの順序で並べて返す
#   ]
#   引数: [
#     items: (パス文字列, 出力先ラベル) の組の列
#     operation: 操作種別（copy または move）
#     output_root: 出力ルートのパス
#   ]
#   戻り値: [
#     plan: 移動先パス順に並んだcopy / move計画のタプル（入力が空なら空タプル）
#   ]
#   エラー: [
#     ValueError: 操作種別が不正、出力ルートや出力先ラベルが不正、移動先が衝突する場合
#   ]
# }
def build_transfer_plan(
    items: Iterable[tuple[str, str]],
    operation: str,
    output_root: str | Path,
) -> tuple[TransferPlanEntry, ...]:
    _validate_operation(operation)
    if str(output_root) == "":
        raise ValueError("出力ルートを空にすることはできません")
    root = Path(output_root)

    entries_by_destination: dict[Path, TransferPlanEntry] = {}
    for source_text, label in items:
        _validate_label(label)
        entry = _build_entry(operation, source_text, label, root)
        existing = entries_by_destination.get(entry.destination)
        if existing is None:
            entries_by_destination[entry.destination] = entry
        elif existing.source != entry.source:
            raise ValueError(
                "移動先が衝突しています: "
                f"{entry.destination}（移動元 {existing.source} と {entry.source}）"
            )
        # 同じ移動元から同じ移動先への重複は1件として扱う

    return tuple(
        entries_by_destination[destination]
        for destination in sorted(entries_by_destination, key=str)
    )
