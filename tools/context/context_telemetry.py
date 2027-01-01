from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# Context Telemetry（Issue #53 第1段階）の純粋関数群。
# ファイル入出力・外部呼び出し・自動チューニングは行わない。
# 入力は呼び出し側が集めた文脈使用量の記録（トークン数・ツール呼び出し数）のみ。

DEFAULT_THRESHOLD_TOKENS = 150_000


# {
#   責務: [UsageSample: 1回分の文脈使用量の記録（トークン数・ツール呼び出し数）を保持する]
#   フィールド: [tokens: その時点の文脈トークン数, tool_calls: その時点までのツール呼び出し数]
# }
@dataclass(frozen=True)
class UsageSample:
    tokens: int
    tool_calls: int


# {
#   責務: [UsageSummary: 文脈使用量の集計結果と閾値超過の判定を保持する]
#   フィールド: [enabled: 集計が有効か, sample_count: 集計した記録数, peak_tokens: 最大文脈トークン数, total_tool_calls: ツール呼び出し数の合計, threshold_tokens: 判定に使った閾値, exceeded: 閾値を超えたか, exceeded_at: 初めて超えた記録の0始まり番号（未超過はNone）]
# }
@dataclass(frozen=True)
class UsageSummary:
    enabled: bool
    sample_count: int
    peak_tokens: int
    total_tool_calls: int
    threshold_tokens: int
    exceeded: bool
    exceeded_at: int | None


# {
#   責務: [summarize_usage: 文脈使用量の記録を集計し、閾値超過を判定して要約を返す]
#   処理: [1: 閾値と記録の値を検証する, 2: 無効時は空の要約を返す, 3: 最大トークン数とツール呼び出し数の合計を求める, 4: 閾値を初めて超えた記録を探す, 5: 集計結果を返す]
#   引数: [samples: 時系列順の文脈使用量の記録, threshold_tokens: 超過判定の閾値（トークン数）, enabled: 集計を行うかどうか]
#   戻り値: [summary: 集計結果と閾値超過の判定]
#   エラー: [ValueError: 閾値が1未満、またはトークン数・ツール呼び出し数が負の場合]
#   副作用: [なし（純粋関数）]
# }
def summarize_usage(
    samples: Sequence[UsageSample],
    threshold_tokens: int = DEFAULT_THRESHOLD_TOKENS,
    enabled: bool = True,
) -> UsageSummary:
    if threshold_tokens < 1:
        raise ValueError("threshold_tokens は1以上で指定してください")
    for index, sample in enumerate(samples):
        if sample.tokens < 0 or sample.tool_calls < 0:
            raise ValueError(
                f"記録 {index} のトークン数・ツール呼び出し数は0以上で指定してください"
            )
    # 無効時は集計せず、空の要約を返す（設定で telemetry を止められるようにする）。
    if not enabled:
        return UsageSummary(
            enabled=False,
            sample_count=0,
            peak_tokens=0,
            total_tool_calls=0,
            threshold_tokens=threshold_tokens,
            exceeded=False,
            exceeded_at=None,
        )
    peak_tokens = max((sample.tokens for sample in samples), default=0)
    total_tool_calls = sum(sample.tool_calls for sample in samples)
    # 閾値を「超えた」（より大きい）記録のみ超過とみなす。ちょうど閾値は超過ではない。
    exceeded_at = next(
        (index for index, sample in enumerate(samples) if sample.tokens > threshold_tokens),
        None,
    )
    return UsageSummary(
        enabled=True,
        sample_count=len(samples),
        peak_tokens=peak_tokens,
        total_tool_calls=total_tool_calls,
        threshold_tokens=threshold_tokens,
        exceeded=exceeded_at is not None,
        exceeded_at=exceeded_at,
    )


# {
#   責務: [format_usage_summary: 集計結果を1行の日本語要約文字列にする]
#   処理: [1: 無効時は無効と表示する, 2: 最大トークン数・ツール呼び出し数・閾値を並べる, 3: 超過時は超過した記録番号を添える]
#   引数: [summary: summarize_usage の戻り値]
#   戻り値: [text: 1行の要約文字列]
#   副作用: [なし（純粋関数）]
# }
def format_usage_summary(summary: UsageSummary) -> str:
    if not summary.enabled:
        return "文脈telemetry: 無効"
    text = (
        f"文脈telemetry: 記録{summary.sample_count}件, "
        f"最大{summary.peak_tokens}トークン, "
        f"ツール呼び出し{summary.total_tool_calls}回, "
        f"閾値{summary.threshold_tokens}トークン"
    )
    if summary.exceeded:
        text += f", 閾値超過（記録{summary.exceeded_at}で初めて超過）"
    else:
        text += ", 閾値内"
    return text
