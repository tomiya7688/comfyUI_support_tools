"""データセット解析の結果から学習戦略を決める Strategy Resolver の純粋関数を提供するモジュール。"""

from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.dataset_analysis import DatasetAnalysis
from comfyui_support_tools.shared.dataset_strategy import resolve_strategy_name

# 戦略を軽い順（少数枚向け）から並べた一覧
STRATEGY_ORDER: tuple[str, ...] = (
    "one_shot",
    "low_shot",
    "few_shot",
    "standard",
    "large",
    "very_large",
)
# 対象の種類の一覧（キャラクター・人物・衣装・物・画風・概念）
TARGET_TYPES: tuple[str, ...] = ("character", "person", "outfit", "object", "style", "concept")
# 選択方式の一覧。auto は自動、manual は手動指定、advanced は自動戦略に個別設定を重ねる
MODES: tuple[str, ...] = ("auto", "manual", "advanced")
# 情報量比（構図の多様性 × 非重複率）がこの値未満なら、冗長なデータセットとして1段軽い戦略へ補正する
LOW_INFORMATION_RATIO = 0.5


# {
#   責務: [
#     StrategyDecision: 学習戦略の決定結果と、その理由を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     strategy: 採用する戦略名, base_strategy: 枚数だけから決めた基準の戦略名,
#     mode: 選択方式, target_type: 対象の種類, effective_sample_count: 効果的サンプル数,
#     reasons: 推奨理由の文の列（ユーザーへ表示する）
#   ]
# }
@dataclass(frozen=True)
class StrategyDecision:
    strategy: str
    base_strategy: str
    mode: str
    target_type: str
    effective_sample_count: float
    reasons: tuple[str, ...]


# {
#   責務: [
#     _validate_choice: 値が許容された一覧に含まれることを確認する
#   ]
#   処理: [ 1: 一覧に無ければValueErrorにする ]
#   引数: [ name: 項目名, value: 指定された値, allowed: 許容する値の一覧 ]
#   戻り値: [ None ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 一覧に無い場合 ]
# }
def _validate_choice(name: str, value: str, allowed: tuple[str, ...]) -> None:
    if value not in allowed:
        raise ValueError(f"{name} は {', '.join(allowed)} のいずれかで指定してください: {value}")


# {
#   責務: [
#     resolve_training_strategy: 枚数の基準戦略を、重複・多様性による情報量の低さで1段だけ軽くして学習戦略を決める
#   ]
#   処理: [
#     1: mode と target_type を検査する,
#     2: 枚数から基準戦略を求める（第1段階の resolve_strategy_name を使う）,
#     3: 情報量比（構図の多様性 × 非重複率）が LOW_INFORMATION_RATIO 未満なら基準より1段軽い戦略へ補正する
#        （補正は下方向のみ。多様性の低い大量データを軽く扱うため。少数枚を重くしない）,
#     4: manual の場合は手動指定の戦略を採用する,
#     5: 採用結果と補正の理由を文の列にまとめる
#   ]
#   引数: [
#     analysis: analyze_dataset の結果, target_type: 対象の種類, mode: auto / manual / advanced,
#     manual_strategy: manual の場合の戦略名（それ以外では None）
#   ]
#   戻り値: [ StrategyDecision: 決定結果 ]
#   副作用: [ なし ]
#   エラー: [
#     ValueError: 不正な mode・target_type・戦略名、manual で戦略名が無い場合、
#     auto/advanced で戦略名を指定した場合
#   ]
#   補足: [ 同じ入力には常に同じ結果を返す ]
# }
def resolve_training_strategy(
    analysis: DatasetAnalysis,
    target_type: str,
    mode: str = "auto",
    manual_strategy: str | None = None,
) -> StrategyDecision:
    _validate_choice("target_type", target_type, TARGET_TYPES)
    _validate_choice("mode", mode, MODES)

    base_strategy = resolve_strategy_name(analysis.image_count)
    base_index = STRATEGY_ORDER.index(base_strategy)
    effective = analysis.effective_sample_count
    information_ratio = analysis.composition_factor * (1.0 - analysis.duplicate_ratio)
    shift = -1 if information_ratio < LOW_INFORMATION_RATIO and base_index > 0 else 0
    auto_strategy = STRATEGY_ORDER[base_index + shift]

    reasons = [
        f"画像枚数 {analysis.image_count} の基準戦略は {base_strategy}",
        f"効果的サンプル数は {effective:.1f}（重複率 {analysis.duplicate_ratio:.0%}、"
        f"多様性スコア {analysis.diversity_score:.2f}）",
    ]
    if shift:
        reasons.append(
            f"情報量比 {information_ratio:.2f} が低いため {base_strategy} から {auto_strategy} へ補正"
        )
    else:
        reasons.append("重複率と多様性による補正はなし")

    if mode == "manual":
        if manual_strategy is None:
            raise ValueError("manual の場合は manual_strategy を指定してください")
        _validate_choice("manual_strategy", manual_strategy, STRATEGY_ORDER)
        strategy = manual_strategy
        reasons = [f"手動指定の戦略 {strategy} を採用（自動推奨は {auto_strategy}）"]
    else:
        if manual_strategy is not None:
            raise ValueError("auto と advanced では manual_strategy を指定できません")
        strategy = auto_strategy

    return StrategyDecision(
        strategy=strategy,
        base_strategy=base_strategy,
        mode=mode,
        target_type=target_type,
        effective_sample_count=effective,
        reasons=tuple(reasons),
    )
