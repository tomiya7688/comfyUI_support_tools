"""OCR認識結果の正規化・信頼度フィルタ・行への組み立てを行う純粋関数群。

OCRエンジンの呼び出しや外部I/Oは行わない。入力は認識結果の値だけとする。
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass


# {
#   責務: [
#     _validate_unit_interval: 値が0以上1以下の有限数であることを検証する
#   ]
#   処理: [
#     1: 数値型（bool以外）であることを確認する
#     2: 有限数かつ0以上1以下であることを確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [
#     None: 検証に成功した場合は何も返さない
#   ]
#   エラー: [
#     ValueError: 値が範囲外、または数値でない場合
#   ]
# }
def _validate_unit_interval(value: float, name: str) -> None:
    # bool は int の派生型なので、数値として扱わず除外する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number between 0 and 1")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number between 0 and 1")


# {
#   責務: [
#     _validate_non_negative: 値が0以上の有限数であることを検証する
#   ]
#   処理: [
#     1: 数値型（bool以外）であることを確認する
#     2: 有限数かつ0以上であることを確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [
#     None: 検証に成功した場合は何も返さない
#   ]
#   エラー: [
#     ValueError: 値が負、非有限、または数値でない場合
#   ]
# }
def _validate_non_negative(value: float, name: str) -> None:
    # bool は int の派生型なので、数値として扱わず除外する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a non-negative number")
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be a non-negative number")


# {
#   責務: [
#     OcrTextItem: OCR認識結果1件（文字列・信頼度・位置）を保持する
#   ]
#   フィールド: [
#     text: 認識された文字列
#     confidence: 認識信頼度（0.0以上1.0以下）
#     top: 認識領域の上端Y座標（行の並び順に使う）
#     left: 認識領域の左端X座標（行内の並び順に使う）
#   ]
#   エラー: [
#     ValueError: confidenceが0.0以上1.0以下の有限数でない場合
#   ]
# }
@dataclass(frozen=True)
class OcrTextItem:
    text: str
    confidence: float
    top: float = 0.0
    left: float = 0.0

    # {
    #   責務: [
    #     __post_init__: 生成直後に信頼度の範囲を検証する
    #   ]
    #   処理: [
    #     1: confidenceを0.0以上1.0以下の有限数として検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [
    #     ValueError: confidenceが範囲外の場合
    #   ]
    # }
    def __post_init__(self) -> None:
        # 信頼度の範囲を生成時に検証し、不正な値を後続処理へ渡さない
        _validate_unit_interval(self.confidence, "confidence")


# {
#   責務: [
#     normalize_word: 1つの認識単語を正規化する
#   ]
#   処理: [
#     1: NFKC正規化で全角英数・半角カナを統一する
#     2: 空白類（改行・タブ・全角空白を含む）を半角スペース1つにまとめる
#     3: 前後の空白を除去する
#   ]
#   引数: [
#     word: 正規化する単語
#   ]
#   戻り値: [
#     normalized: 正規化後の単語（空の場合は空文字列）
#   ]
# }
def normalize_word(word: str) -> str:
    # NFKCで全角・半角の表記揺れを統一する
    normalized = unicodedata.normalize("NFKC", word)
    # split() は改行やタブも区切りとして扱うため、単語内の空白を1つにまとめられる
    return " ".join(normalized.split())


# {
#   責務: [
#     normalize_recognized_text: 複数行の認識テキストを表示用に整形する
#   ]
#   処理: [
#     1: NFKC正規化する
#     2: 改行コードをLFへ統一する
#     3: 各行の空白を半角スペース1つにまとめ、行頭・行末の空白を除去する
#     4: 連続する空行を1行へ圧縮する
#     5: 先頭と末尾の空行を除去する
#   ]
#   引数: [
#     text: 整形する認識テキスト
#   ]
#   戻り値: [
#     normalized: 整形後のテキスト（内容がなければ空文字列）
#   ]
# }
def normalize_recognized_text(text: str) -> str:
    # NFKCと改行コード統一を先に行い、以降の処理を単純にする
    unified = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(raw_line.split()) for raw_line in unified.split("\n")]
    compacted: list[str] = []
    for line in lines:
        # 直前も空行なら追加せず、空行の連続を1行にまとめる
        if line == "" and compacted and compacted[-1] == "":
            continue
        compacted.append(line)
    return "\n".join(compacted).strip("\n")


# {
#   責務: [
#     filter_items_by_confidence: 信頼度が下限以上の認識結果だけを残す
#   ]
#   処理: [
#     1: 下限値が0.0以上1.0以下であることを検証する
#     2: 入力の順序を保ったまま信頼度が下限以上の項目を残す
#   ]
#   引数: [
#     items: 認識結果の列
#     min_confidence: 残す信頼度の下限（この値以上を残す）
#   ]
#   戻り値: [
#     filtered: 信頼度フィルタ後の認識結果（入力順を維持）
#   ]
#   エラー: [
#     ValueError: min_confidenceが0.0以上1.0以下の有限数でない場合
#   ]
# }
def filter_items_by_confidence(
    items: Sequence[OcrTextItem],
    min_confidence: float,
) -> tuple[OcrTextItem, ...]:
    _validate_unit_interval(min_confidence, "min_confidence")
    # 下限ちょうどの値は残す（以上の条件）
    return tuple(item for item in items if item.confidence >= min_confidence)


# {
#   責務: [
#     group_items_into_lines: 認識結果を上から下、左から右の行単位に並べる
#   ]
#   処理: [
#     1: line_toleranceが0以上であることを検証する
#     2: 上端Y座標の昇順に並べる（同値は入力順を維持）
#     3: 現在行の先頭Y座標との差が許容値以内なら同じ行へ追加し、超えたら新しい行を作る
#     4: 各行の中を左端X座標の昇順に並べる
#   ]
#   引数: [
#     items: 認識結果の列
#     line_tolerance: 同じ行とみなす上端Y座標の最大差（0.0以上）
#   ]
#   戻り値: [
#     lines: 行ごとの認識結果の列（上の行から順に並ぶ）
#   ]
#   エラー: [
#     ValueError: line_toleranceが0以上の有限数でない場合
#   ]
# }
def group_items_into_lines(
    items: Sequence[OcrTextItem],
    line_tolerance: float = 0.0,
) -> tuple[tuple[OcrTextItem, ...], ...]:
    _validate_non_negative(line_tolerance, "line_tolerance")
    lines: list[list[OcrTextItem]] = []
    line_tops: list[float] = []
    for item in sorted(items, key=lambda entry: entry.top):
        # 行の先頭は最も上にあるため、そこからの差で同じ行かを判定する
        if lines and item.top - line_tops[-1] <= line_tolerance:
            lines[-1].append(item)
        else:
            lines.append([item])
            line_tops.append(item.top)
    return tuple(tuple(sorted(line, key=lambda entry: entry.left)) for line in lines)


# {
#   責務: [
#     join_items_text: 認識結果を読み順に結合した表示用テキストを作る
#   ]
#   処理: [
#     1: group_items_into_linesで行単位に並べる
#     2: 各項目の単語を正規化し、空になった項目は捨てる
#     3: 同じ行の単語を半角スペースで結ぶ
#     4: 行を改行で結ぶ
#     5: 結果を整形する
#   ]
#   引数: [
#     items: 認識結果の列
#     line_tolerance: 同じ行とみなす上端Y座標の最大差（0.0以上）
#   ]
#   戻り値: [
#     text: 結合後の整形済みテキスト（内容がなければ空文字列）
#   ]
#   エラー: [
#     ValueError: line_toleranceが0以上の有限数でない場合
#   ]
# }
def join_items_text(
    items: Sequence[OcrTextItem],
    line_tolerance: float = 0.0,
) -> str:
    rendered_lines: list[str] = []
    for line in group_items_into_lines(items, line_tolerance):
        words = [normalize_word(item.text) for item in line]
        non_empty = [word for word in words if word]
        if non_empty:
            rendered_lines.append(" ".join(non_empty))
    return normalize_recognized_text("\n".join(rendered_lines))


# {
#   責務: [
#     build_ocr_text: 信頼度フィルタと読み順の結合をまとめて行う
#   ]
#   処理: [
#     1: filter_items_by_confidenceで下限未満の認識結果を除く
#     2: join_items_textで読み順に結合し整形する
#   ]
#   引数: [
#     items: 認識結果の列
#     min_confidence: 残す信頼度の下限（0.0以上1.0以下）
#     line_tolerance: 同じ行とみなす上端Y座標の最大差（0.0以上）
#   ]
#   戻り値: [
#     text: フィルタと結合を適用した整形済みテキスト
#   ]
#   エラー: [
#     ValueError: min_confidenceまたはline_toleranceが不正な場合
#   ]
# }
def build_ocr_text(
    items: Sequence[OcrTextItem],
    min_confidence: float,
    line_tolerance: float = 0.0,
) -> str:
    kept = filter_items_by_confidence(items, min_confidence)
    return join_items_text(kept, line_tolerance)
