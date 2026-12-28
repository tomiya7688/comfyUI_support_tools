"""生成ドキュメントの鮮度を判定する純粋関数と、ファイルを扱う薄いCLI層。

本文の比較は文字列だけで行い、差分の行番号と要約を返す。
ファイルの読み書きは main() に限定する。
"""

from __future__ import annotations

import argparse
import difflib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path


# {
#   責務: [LineDifference: 生成物と期待本文の1つの差分範囲を保持する]
#   フィールド: [kind: 差分種別（変更/追加/削除/行末）, actual_line: 生成物側の開始行（1始まり）, actual_lines: 生成物側の行, expected_lines: 期待本文側の行]
#   処理: [不変値として差分情報を保持する]
# }
@dataclass(frozen=True)
class LineDifference:
    kind: str
    actual_line: int
    actual_lines: tuple[str, ...]
    expected_lines: tuple[str, ...]


# {
#   責務: [FreshnessResult: 1つの生成物の鮮度判定結果を保持する]
#   フィールド: [name: 判定対象の名前, is_fresh: 本文が一致したか, differences: 差分範囲の列, summary: 日本語の要約]
#   処理: [不変値として判定結果を保持する]
# }
@dataclass(frozen=True)
class FreshnessResult:
    name: str
    is_fresh: bool
    differences: tuple[LineDifference, ...]
    summary: str


# {
#   責務: [difference_kind_from_opcode: difflibの操作名を差分種別の日本語名へ変換する]
#   処理: [1: replaceを変更、insertを追加、deleteを削除へ対応付ける, 2: 未知の操作名はそのまま返す]
#   引数: [tag: difflib.SequenceMatcher.get_opcodes() が返す操作名]
#   戻り値: [差分種別の文字列]
# }
def difference_kind_from_opcode(tag: str) -> str:
    mapping = {"replace": "変更", "insert": "追加", "delete": "削除"}
    return mapping.get(tag, tag)


# {
#   責務: [compare_text: 生成物の本文と期待本文を行単位で比較し、差分範囲の列を返す]
#   処理: [1: 本文を行へ分割する, 2: SequenceMatcherで一致しない操作を抽出する, 3: 行番号を1始まりに換算して差分へ変換する, 4: 行内容が同じで改行だけ異なる場合は行末差分として扱う]
#   引数: [actual: 生成物の本文, expected: 期待される生成結果の本文]
#   戻り値: [LineDifferenceのtuple。本文が完全一致なら空tuple]
# }
def compare_text(actual: str, expected: str) -> tuple[LineDifference, ...]:
    if actual == expected:
        return ()

    actual_lines = actual.splitlines()
    expected_lines = expected.splitlines()
    matcher = difflib.SequenceMatcher(a=actual_lines, b=expected_lines, autojunk=False)

    differences: list[LineDifference] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        differences.append(
            LineDifference(
                kind=difference_kind_from_opcode(tag),
                actual_line=i1 + 1,
                actual_lines=tuple(actual_lines[i1:i2]),
                expected_lines=tuple(expected_lines[j1:j2]),
            )
        )

    # 行内容は同じで改行の有無だけが違う場合も、鮮度不一致として報告する。
    if not differences:
        differences.append(
            LineDifference(
                kind="行末",
                actual_line=max(1, len(actual_lines)),
                actual_lines=(),
                expected_lines=(),
            )
        )
    return tuple(differences)


# {
#   責務: [check_freshness: 1つの生成物の本文が期待本文と一致するかを判定する]
#   処理: [1: compare_textで差分範囲を求める, 2: 差分の有無から判定結果を組み立てる, 3: 不一致なら先頭差分の行番号と件数を含む要約を作る]
#   引数: [name: 判定対象の名前（ファイルパス等）, actual: 生成物の本文, expected: 期待される生成結果の本文]
#   戻り値: [FreshnessResult]
# }
def check_freshness(name: str, actual: str, expected: str) -> FreshnessResult:
    differences = compare_text(actual, expected)
    if not differences:
        return FreshnessResult(
            name=name, is_fresh=True, differences=(), summary=f"{name}: 最新です"
        )

    first_line = differences[0].actual_line
    summary = (
        f"{name}: 生成物が古い可能性があります。差分 {len(differences)} 件"
        f"（先頭は生成物の{first_line}行目）"
    )
    return FreshnessResult(name=name, is_fresh=False, differences=differences, summary=summary)


# {
#   責務: [check_freshness_batch: 複数の(名前, 生成物本文, 期待本文)の組を順に判定する]
#   処理: [1: 入力の組を順番に取り出す, 2: 組ごとにcheck_freshnessを呼ぶ, 3: 結果を入力順のlistで返す]
#   引数: [items: (名前, 生成物の本文, 期待される生成結果の本文) の組の列]
#   戻り値: [入力順のFreshnessResultのlist]
# }
def check_freshness_batch(items: Iterable[tuple[str, str, str]]) -> list[FreshnessResult]:
    return [check_freshness(name, actual, expected) for name, actual, expected in items]


# {
#   責務: [parse_pair_arguments: CLIの--pair引数（生成物パスと期待ファイルパス）をPathの組へ変換する]
#   処理: [1: 各組の2要素をPathへ変換する, 2: 組の順序を保つ]
#   引数: [pairs: 文字列2要素の組の列]
#   戻り値: [(生成物パス, 期待ファイルパス) のlist]
# }
def parse_pair_arguments(pairs: Sequence[Sequence[str]]) -> list[tuple[Path, Path]]:
    return [(Path(actual), Path(expected)) for actual, expected in pairs]


# {
#   責務: [main: 生成物ファイルと期待ファイルの組を読み込み、鮮度を検査してプロセス終了コードを返す]
#   処理: [1: 引数を解析する, 2: 各組のファイルを読み込む（ここだけがファイルI/O）, 3: check_freshness_batchで判定する, 4: 不一致と読み込み失敗を表示し終了コードを決める]
#   引数: [argv: コマンドライン引数（省略時はsys.argv）]
#   戻り値: [0=全て最新, 1=古い生成物あり, 2=読み込み失敗]
# }
def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成ドキュメントの鮮度を検査する")
    parser.add_argument(
        "--pair",
        nargs=2,
        action="append",
        metavar=("ACTUAL", "EXPECTED"),
        required=True,
        help="生成物ファイルと期待本文ファイルの組（複数指定可）",
    )
    args = parser.parse_args(argv)

    loaded: list[tuple[str, str, str]] = []
    for actual_path, expected_path in parse_pair_arguments(args.pair):
        try:
            actual = actual_path.read_text(encoding="utf-8")
            expected = expected_path.read_text(encoding="utf-8")
        except OSError as error:
            print(f"[ERROR] 読み込みに失敗しました: {error}")
            return 2
        loaded.append((str(actual_path), actual, expected))

    results = check_freshness_batch(loaded)
    stale = [result for result in results if not result.is_fresh]
    for result in results:
        print(f"[{'OK' if result.is_fresh else 'STALE'}] {result.summary}")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
