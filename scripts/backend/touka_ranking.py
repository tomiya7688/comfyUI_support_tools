"""東華の候補ランキングJSONを、Tkinter非依存で読み取り表の行へ変換する。"""

from __future__ import annotations

import json


# {
#   責務: [ranking_file_name: 処理プロファイルに応じたランキングJSONのファイル名を返す]
#   処理: [全候補生成ならcandidate_ranking.json、それ以外はcandidate_scores.jsonを返す]
#   引数: [profile: 処理プロファイル]
#   戻り値: [str: ランキングJSONのファイル名]
# }
def ranking_file_name(profile: str) -> str:
    return "candidate_ranking.json" if profile == "all" else "candidate_scores.json"


# {
#   責務: [parse_ranking_rows: ランキングJSON文字列を行データのlistへ変換する]
#   処理: [1: JSONを読む, 2: listであることを確認する]
#   引数: [text: ランキングJSONの文字列]
#   戻り値: [list[dict]: 候補ごとの行データ]
#   エラー: [ValueError: JSONが不正、またはlistでない場合]
# }
def parse_ranking_rows(text: str) -> list[dict]:
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError("ランキングはlistである必要があります")
    return rows


# {
#   責務: [ranking_row_values: 1候補の行データを表の列値へ変換する]
#   処理: [順位・プロファイル・スコア・形状一致・追跡信頼度・出力・マスクプレビューを既定値付きで並べる]
#   引数: [index: 表示順位, item: 候補の行データ, default_profile: プロファイルが無い時に使う値]
#   戻り値: [tuple: 表の列値]
#   エラー: [AttributeError: itemがdictでない場合]
# }
def ranking_row_values(index: int, item: dict, default_profile: str) -> tuple:
    return (
        index,
        item.get("profile", default_profile),
        f"{item.get('score', 0):.2f}",
        f"{item.get('temporal_shape_consistency', 0):.3f}",
        f"{item.get('tracking_confidence', 0):.2f}",
        item.get("output", ""),
        item.get("mask_preview", ""),
    )
