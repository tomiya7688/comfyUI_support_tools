"""東華の参考画像解析の提案結果を、Tkinter非依存で組み立てて読み取る。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from scripts.backend.touka_run_plan import OBJECT_PRESET_LABELS


@dataclass(frozen=True)
class ReferenceSuggestion:
    # {
    #   責務: [ReferenceSuggestion: 参考画像解析から提案された対象物プリセットと集計値を表す]
    #   フィールド: [label: 提案する対象物プリセットの表示名, image_count: 解析画像数, confidence: 確信度, common_count: 共通候補数, shape_consistency: 形状一致率, outlier_count: 除外候補数, distribution: 形状ごとの内訳]
    #   処理: [読み取った提案値を画面へ反映する前の値として保持する]
    #   補足: [表示用の文字列化は呼び出し側が行う]
    # }
    label: str
    image_count: int
    confidence: float
    common_count: int
    shape_consistency: float
    outlier_count: int
    distribution: dict[str, object] = field(default_factory=dict)


# {
#   責務: [build_analysis_command: 参考画像解析の起動コマンドを組み立てる]
#   処理: [1: 解析オプションと参考画像フォルダを並べる, 2: ノイズ除去が有効なら末尾に追加する]
#   引数: [executable: 東華本体のパス文字列, reference_dir: 参考画像フォルダのパス文字列, denoise: 参照画像のノイズ除去有無]
#   戻り値: [list[str]: 起動コマンドの引数列]
# }
def build_analysis_command(executable: str, reference_dir: str, denoise: bool) -> list[str]:
    command = [executable, "--analyze-reference", "--reference-dir", reference_dir]
    if denoise:
        command.append("--denoise-reference")
    return command


# {
#   責務: [parse_reference_suggestion: 東華の解析結果JSON文字列を提案値へ変換する]
#   処理: [1: JSONを読む, 2: 必須キーと型を検査する, 3: 内部プリセット名を表示名へ戻す, 4: 提案値を作る]
#   引数: [stdout: 解析コマンドの標準出力]
#   戻り値: [ReferenceSuggestion: 読み取った提案]
#   エラー: [ValueError: JSONが不正、キーや型が不正、未知のプリセットの場合]
#   補足: [JSONDecodeErrorもValueErrorなので、呼び出し側は1種類の例外を扱えばよい]
# }
def parse_reference_suggestion(stdout: str) -> ReferenceSuggestion:
    try:
        suggestion = json.loads(stdout)
        preset = suggestion["preset"]
        image_count = int(suggestion["image_count"])
        confidence = float(suggestion.get("confidence", 0.0))
        common_count = int(suggestion.get("common_object_count", image_count))
        shape_consistency = float(suggestion.get("common_shape_consistency", 0.0))
        outlier_count = int(suggestion.get("outlier_count", 0))
        distribution = suggestion.get("distribution", {})
    except (KeyError, TypeError) as error:
        raise ValueError(f"必要な項目が不正です: {error}") from None
    if not isinstance(distribution, dict):
        raise ValueError("形状内訳が不正です")
    label = next(
        (name for name, value in OBJECT_PRESET_LABELS.items() if value == preset),
        None,
    )
    if label is None:
        raise ValueError(f"未知の対象物プリセットです: {preset}")
    return ReferenceSuggestion(
        label=label,
        image_count=image_count,
        confidence=confidence,
        common_count=common_count,
        shape_consistency=shape_consistency,
        outlier_count=outlier_count,
        distribution=distribution,
    )


# {
#   責務: [format_suggestion_details: 提案の形状内訳を表示用の文字列にする]
#   処理: [内訳を「key: value」で連結し、空なら有効な形状なしと返す]
#   引数: [distribution: 形状ごとの内訳]
#   戻り値: [str: 表示用の文字列]
# }
def format_suggestion_details(distribution: dict[str, object]) -> str:
    return ", ".join(f"{key}: {value}" for key, value in distribution.items()) or "有効な形状なし"
