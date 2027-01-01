from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.llm_capability.backend_registry import (
    BackendDeclaration,
    LLMBackendRegistry,
)
from comfyui_support_tools.shared.llm_capability.capability_contract import (
    CapabilityRequirement,
)


# {
#   責務: [MatchResult: 1つのbackendの要求適合判定結果（可否と拒否理由）を保持する]
#   フィールド: [
#     backend_id: 判定したbackendの識別子
#     accepted: 要求を満たす場合true
#     reasons: 満たさない理由の順序付きタプル（満たす場合は空）
#   ]
#   処理: [1: 判定結果を不変値として保持する]
#   引数: []
#   戻り値: []
# }
@dataclass(frozen=True)
class MatchResult:
    backend_id: str
    accepted: bool
    reasons: tuple[str, ...] = ()


# {
#   責務: [CapabilityRejectedError: 要求を満たすbackendが1つも無い場合に理由付きで拒否を表す]
#   フィールド: [results: 全backendの判定結果のタプル]
#   処理: [1: 判定結果を保持する, 2: 拒否理由を含むメッセージを作る]
#   引数: [results: 全backendの判定結果]
#   戻り値: []
# }
class CapabilityRejectedError(Exception):
    # {
    #   責務: [__init__: 判定結果から理由付きの拒否例外を作る]
    #   処理: [1: 判定結果を保持する, 2: backendごとの拒否理由を1つの文言にまとめる]
    #   引数: [results: 全backendの判定結果]
    #   戻り値: []
    # }
    def __init__(self, results: tuple[MatchResult, ...]) -> None:
        self.results = results
        if not results:
            message = "要求を満たすbackendがありません（登録backendが0件）"
        else:
            details = "; ".join(
                f"{result.backend_id}: {', '.join(result.reasons)}" for result in results
            )
            message = f"要求を満たすbackendがありません: {details}"
        super().__init__(message)


# {
#   責務: [match_backend: 1つのbackend宣言が要求を満たすか判定し、満たさない理由を集める]
#   処理: [1: 要求種別の宣言有無を確認する, 2: 必須入力と必須出力の不足を確認する, 3: 最低制約を名前順に確認する, 4: 理由の有無で可否を決める]
#   引数: [
#     backend: 判定対象のbackend宣言
#     requirement: 利用側の要求
#   ]
#   戻り値: [MatchResult: backend_id・可否・理由を含む判定結果]
# }
def match_backend(backend: BackendDeclaration, requirement: CapabilityRequirement) -> MatchResult:
    reasons: list[str] = []
    declared = backend.capability_for(requirement.kind)
    if declared is None:
        # 種別そのものが無い場合は入出力や制約を比べる意味が無いため、ここで終える
        reasons.append(f"{requirement.kind.value} を宣言していません")
        return MatchResult(backend_id=backend.backend_id, accepted=False, reasons=tuple(reasons))

    missing_inputs = sorted(requirement.required_inputs - declared.inputs)
    if missing_inputs:
        reasons.append(f"入力に未対応の形式があります: {', '.join(missing_inputs)}")

    missing_outputs = sorted(requirement.required_outputs - declared.outputs)
    if missing_outputs:
        reasons.append(f"出力に未対応の形式があります: {', '.join(missing_outputs)}")

    for name, minimum in requirement.min_constraints:
        actual = declared.constraint_value(name)
        if actual is None:
            reasons.append(f"制約 {name} が未宣言です（要求: {minimum} 以上）")
        elif actual < minimum:
            reasons.append(f"制約 {name} が不足しています（宣言: {actual}、要求: {minimum} 以上）")

    return MatchResult(backend_id=backend.backend_id, accepted=not reasons, reasons=tuple(reasons))


# {
#   責務: [match_backends: 登録済み全backendについて要求への適合判定を行う]
#   処理: [1: 登録簿をbackend_id昇順で取得する, 2: 各backendをmatch_backendで判定する, 3: 判定順のまま返す]
#   引数: [
#     registry: backend登録簿
#     requirement: 利用側の要求
#   ]
#   戻り値: [tuple[MatchResult, ...]: backend_id昇順の判定結果]
# }
def match_backends(
    registry: LLMBackendRegistry, requirement: CapabilityRequirement
) -> tuple[MatchResult, ...]:
    return tuple(match_backend(backend, requirement) for backend in registry.list_backends())


# {
#   責務: [resolve_backend: 要求を満たす最初のbackendを決定的順序で選び、無ければ理由付きで拒否する]
#   処理: [1: 全backendの判定結果を求める, 2: backend_id昇順で最初に適合したものを返す, 3: 適合が無ければ理由付き例外を送出する]
#   引数: [
#     registry: backend登録簿
#     requirement: 利用側の要求
#   ]
#   戻り値: [BackendDeclaration: 要求を満たす最初のbackend宣言]
#   エラー: [CapabilityRejectedError: 要求を満たすbackendが無い場合（各backendの拒否理由を含む）]
# }
def resolve_backend(
    registry: LLMBackendRegistry, requirement: CapabilityRequirement
) -> BackendDeclaration:
    results = match_backends(registry, requirement)
    for result in results:
        if result.accepted:
            return registry.get_backend(result.backend_id)
    raise CapabilityRejectedError(results)
