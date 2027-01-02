"""開始要求のモードから必要な能力を決め、登録済み backend へ振り分ける純粋ロジック。

呼び出し側は backend の種類を知らず、この関数へ要求と登録簿を渡す。
backend を差し替えても呼び出し側の変更は不要で、能力が一致する backend が選ばれる。
"""

from __future__ import annotations

from .backend_contract import (
    CAP_FACE_EXPRESSION,
    CAP_FULL_BODY_MOTION,
    CAP_PRECISION_SMALL_MOTION,
    CAP_PROMPT_VIEW,
    AnimationResult,
    BackendRegistry,
)
from .request import (
    MODE_EXPRESSION,
    MODE_POSE_FULL_BODY,
    MODE_PRECISION_IDLE,
    MODE_PROMPT_VIEW,
    AnimationRequest,
    validate_animation_request,
)

# モードごとに必要な能力。小さな動き（待機・表情）は Precision 系の能力を優先して要求する。
REQUIRED_CAPABILITY_BY_MODE = {
    MODE_PRECISION_IDLE: CAP_PRECISION_SMALL_MOTION,
    MODE_EXPRESSION: CAP_FACE_EXPRESSION,
    MODE_POSE_FULL_BODY: CAP_FULL_BODY_MOTION,
    MODE_PROMPT_VIEW: CAP_PROMPT_VIEW,
}


# {
#   責務: [select_backend_name: 要求に使う backend の名前を決める]
#   処理: [
#     1: 要求で backend_name が指定されていれば、その backend が必要な能力を持つか確認して返す
#     2: 指定が無ければ、モードの必要能力を持つ backend の先頭（名前順）を返す
#     3: 該当する backend が無ければ例外にする
#   ]
#   引数: [
#     registry: 登録済み backend の登録簿
#     request: 検証済みの AnimationRequest
#   ]
#   戻り値: [backend の名前]
#   エラー: [ValueError: 指定 backend が無い・能力不足、または該当 backend が無い場合]
# }
def select_backend_name(registry: BackendRegistry, request: AnimationRequest) -> str:
    capability = REQUIRED_CAPABILITY_BY_MODE[request.mode]
    if request.backend_name is not None:
        backend = registry.get(request.backend_name)
        if capability not in backend.capabilities():
            raise ValueError(
                f"backend {request.backend_name} はモード {request.mode} の能力を持ちません"
            )
        return request.backend_name
    candidates = registry.find_by_capability(capability)
    if not candidates:
        raise ValueError(f"モード {request.mode} に対応する backend が登録されていません")
    return candidates[0]


# {
#   責務: [dispatch_animation: 要求を検証し、選ばれた backend の animate へ渡して結果を返す]
#   処理: [
#     1: 要求を検証する
#     2: backend の名前を決める
#     3: backend の health が unavailable なら例外にする
#     4: backend の animate を呼び、結果を返す
#   ]
#   引数: [
#     registry: 登録済み backend の登録簿
#     request: 開始要求の AnimationRequest
#   ]
#   戻り値: [backend が返した AnimationResult]
#   エラー: [ValueError: 要求が不正、backend が無い・利用不可の場合]
# }
def dispatch_animation(registry: BackendRegistry, request: AnimationRequest) -> AnimationResult:
    validated = validate_animation_request(request)
    name = select_backend_name(registry, validated)
    backend = registry.get(name)
    if backend.health() == "unavailable":
        raise ValueError(f"backend {name} は現在利用できません")
    return backend.animate(validated)
