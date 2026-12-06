from __future__ import annotations


# {
#   責務: [parse_webp_quality: WEBP品質の入力文字列を1-100の整数へ変換する]
#   処理: [1: 前後の空白を除いて整数化する, 2: 1-100の範囲外はValueErrorとする]
#   引数: [text: 品質の入力文字列]
#   戻り値: [int: 検証済みの品質値]
#   エラー: [ValueError: 整数でない、または1-100の範囲外の場合]
# }
def parse_webp_quality(text: str) -> int:
    quality = int(text.strip())
    if quality < 1 or quality > 100:
        raise ValueError(f"quality out of range: {quality}")
    return quality


# {
#   責務: [webp_save_kwargs: Pillowへ渡すWEBP保存オプションを作る]
#   処理: [1: ロスレス時はlossless=Trueを使う, 2: 通常時は品質値を整数化して使う, 3: いずれもmethod=6とする]
#   引数: [lossless: ロスレス保存するか, quality_text: 品質の入力文字列]
#   戻り値: [dict[str, object]: save呼び出しへ展開するキーワード引数]
#   エラー: [ValueError: ロスレスでなく品質が整数でない場合]
# }
def webp_save_kwargs(lossless: bool, quality_text: str) -> dict[str, object]:
    if lossless:
        return {"lossless": True, "method": 6}
    return {"quality": int(quality_text), "method": 6}
