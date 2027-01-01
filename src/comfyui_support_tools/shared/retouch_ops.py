from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

# レタッチ操作の種類（正規化後の並び順もこの順）
RETOUCH_KIND_BRIGHTNESS = "brightness"
RETOUCH_KIND_CONTRAST = "contrast"
RETOUCH_KIND_COLOR_SHIFT = "color_shift"
RETOUCH_KINDS: tuple[str, ...] = (
    RETOUCH_KIND_BRIGHTNESS,
    RETOUCH_KIND_CONTRAST,
    RETOUCH_KIND_COLOR_SHIFT,
)
# 各操作量の許容範囲（整数、両端を含む）
RETOUCH_AMOUNT_MIN = -100
RETOUCH_AMOUNT_MAX = 100


# {
#   責務: [RetouchOp: 1つのレタッチ操作（種類と操作量）を保持する不変値]
#   処理: [種類と操作量を組で保持し、生成後の変更を禁止する]
#   フィールド: [kind: RETOUCH_KINDSのいずれか, amount: RETOUCH_AMOUNT_MIN〜RETOUCH_AMOUNT_MAXの整数]
# }
@dataclass(frozen=True)
class RetouchOp:
    kind: str
    amount: int


# {
#   責務: [_is_int_amount: 操作量が範囲内の整数（bool除く）かを判定する]
#   処理: [boolを除外して整数型かを確認し、許容範囲に収まるかを比較する]
#   引数: [amount: 判定対象の値]
#   戻り値: [bool: 範囲内の整数ならTrue]
# }
def _is_int_amount(amount: object) -> bool:
    return (
        isinstance(amount, int)
        and not isinstance(amount, bool)
        and RETOUCH_AMOUNT_MIN <= amount <= RETOUCH_AMOUNT_MAX
    )


# {
#   責務: [validate_retouch_op: レタッチ操作の種類と操作量の範囲を検査する]
#   処理: [種類が既知かを確認し、操作量が範囲内の整数かを確認する。問題があればValueErrorを送出する]
#   引数: [kind: 操作の種類, amount: 操作量]
#   戻り値: [RetouchOp: 検証済みの操作]
#   エラー: [ValueError: 種類が未知、または操作量が範囲外・整数以外の場合]
# }
def validate_retouch_op(kind: str, amount: int) -> RetouchOp:
    if kind not in RETOUCH_KINDS:
        raise ValueError(f"kindは{', '.join(RETOUCH_KINDS)}のいずれかで指定してください")
    if not _is_int_amount(amount):
        raise ValueError(
            f"amountは{RETOUCH_AMOUNT_MIN}〜{RETOUCH_AMOUNT_MAX}の整数で指定してください"
        )
    return RetouchOp(kind=kind, amount=amount)


# {
#   責務: [normalize_retouch_ops: レタッチ操作列を決定的な正規形へ変換する]
#   処理: [同じ種類の操作量を合算し、合計を許容範囲へ丸めてから、操作量0の操作を除去する。結果は RETOUCH_KINDS の順に並べる]
#   引数: [ops: 検証済みRetouchOpの反復可能オブジェクト（順序は任意）]
#   戻り値: [tuple[RetouchOp, ...]: 種類ごとに1つ、操作量0以外、RETOUCH_KINDS順の操作列]
#   エラー: [ValueError: 要素がRetouchOpでない場合]
# }
def normalize_retouch_ops(ops: Iterable[RetouchOp]) -> tuple[RetouchOp, ...]:
    totals: dict[str, int] = dict.fromkeys(RETOUCH_KINDS, 0)
    for op in ops:
        # RetouchOpを直接生成された値も含め、種類と操作量を再検査する
        if not isinstance(op, RetouchOp):
            raise ValueError("opsはRetouchOpの並びで指定してください")
        validate_retouch_op(op.kind, op.amount)
        totals[op.kind] += op.amount
    normalized: list[RetouchOp] = []
    for kind in RETOUCH_KINDS:
        # 合算後の値は許容範囲へ丸める（同種の操作を重ねても範囲を超えないようにする）
        amount = max(RETOUCH_AMOUNT_MIN, min(RETOUCH_AMOUNT_MAX, totals[kind]))
        if amount != 0:
            normalized.append(RetouchOp(kind=kind, amount=amount))
    return tuple(normalized)
