"""キャラクターアニメーション backend の共通契約と登録簿の純粋ロジック。

backend（ComfyUI、独立サービス、将来の runtime など）は同じ契約を実装し、登録簿へ名前で登録する。
呼び出し側は backend の種類を知らずに、名前または能力で選んで animate を呼ぶ。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .request import AnimationRequest

# backend が持てる能力の名前。経路（routing）はこの名前で backend を選ぶ。
CAP_PRECISION_SMALL_MOTION = "precision_small_motion"
CAP_FACE_EXPRESSION = "face_expression"
CAP_FULL_BODY_MOTION = "full_body_motion"
CAP_PROMPT_VIEW = "prompt_view"
CAP_CANCEL = "cancel"
KNOWN_CAPABILITIES = frozenset(
    {
        CAP_PRECISION_SMALL_MOTION,
        CAP_FACE_EXPRESSION,
        CAP_FULL_BODY_MOTION,
        CAP_PROMPT_VIEW,
        CAP_CANCEL,
    }
)


# {
#   責務: [AnimationResult: backend が返した生成結果（フレーム・由来・警告）を保持する]
#   フィールド: [
#     backend: 生成した backend の名前
#     frames: 生成したフレームの参照（パスや ID）。再生順
#     parameters: 実際に使った生成パラメータ（キーと値の辞書）
#     warnings: 利用者へ見せる警告文
#   ]
# }
@dataclass(frozen=True)
class AnimationResult:
    backend: str
    frames: tuple[str, ...]
    parameters: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


# {
#   責務: [AnimationBackend: キャラクターアニメーション backend が実装する共通契約（構造的な型）を定める]
#   処理: [1: describe・capabilities・health・animate・cancel の5メソッドを契約として宣言する]
#   フィールド: []
# }
class AnimationBackend(Protocol):
    # {
    #   責務: [describe: backend の名前と種類などの説明を返す]
    #   処理: [1: 名前（name）と runtime 種別（runtime）を含む辞書を返す]
    #   引数: []
    #   戻り値: [name と runtime を含む str の辞書]
    # }
    def describe(self) -> dict[str, str]: ...

    # {
    #   責務: [capabilities: backend が対応する能力の集合を返す]
    #   処理: [1: KNOWN_CAPABILITIES に含まれる能力名の集合を返す]
    #   引数: []
    #   戻り値: [能力名の frozenset]
    # }
    def capabilities(self) -> frozenset[str]: ...

    # {
    #   責務: [health: backend が今使えるかを表す状態文字列を返す]
    #   処理: [1: "ok"、"unavailable"、"unverified" のいずれかを返す]
    #   引数: []
    #   戻り値: [状態文字列]
    # }
    def health(self) -> str: ...

    # {
    #   責務: [animate: 開始要求から生成結果を作る]
    #   処理: [1: 検証済みの要求を受け取り、フレームを生成して結果を返す]
    #   引数: [
    #     request: 検証済みの AnimationRequest
    #   ]
    #   戻り値: [AnimationResult]
    # }
    def animate(self, request: AnimationRequest) -> AnimationResult: ...

    # {
    #   責務: [cancel: 実行中の job を取り消す]
    #   処理: [1: job_id の job を取り消せたかを返す]
    #   引数: [
    #     job_id: 取り消す job の ID
    #   ]
    #   戻り値: [取り消したら True、対象がなければ False]
    # }
    def cancel(self, job_id: str) -> bool: ...


# {
#   責務: [BackendRegistry: backend を名前で登録し、名前または能力で取り出す]
#   フィールド: [_backends: 名前から backend への辞書（登録順ではなく名前で管理）]
# }
class BackendRegistry:
    # {
    #   責務: [__init__: 空の登録簿を作る]
    #   処理: [1: 空の辞書を用意する]
    #   引数: []
    #   戻り値: []
    # }
    def __init__(self) -> None:
        self._backends: dict[str, AnimationBackend] = {}

    # {
    #   責務: [register: backend を名前で登録する]
    #   処理: [
    #     1: describe の name が空でないか確認する
    #     2: 同名の backend が未登録か確認する
    #     3: 能力名が既知のものだけか確認する
    #     4: 登録する
    #   ]
    #   引数: [
    #     backend: 登録する AnimationBackend
    #   ]
    #   戻り値: []
    #   エラー: [ValueError: 名前が空、同名登録済み、未知の能力を含む場合]
    # }
    def register(self, backend: AnimationBackend) -> None:
        name = backend.describe().get("name", "")
        if not name:
            raise ValueError("backend の name が空です")
        if name in self._backends:
            raise ValueError(f"同名の backend が登録済みです: {name}")
        unknown = set(backend.capabilities()) - KNOWN_CAPABILITIES
        if unknown:
            raise ValueError(f"未知の能力です: {sorted(unknown)}")
        self._backends[name] = backend

    # {
    #   責務: [get: 名前で backend を取り出す]
    #   処理: [1: 名前に対応する backend を返す。無ければ例外にする]
    #   引数: [
    #     name: backend の名前
    #   ]
    #   戻り値: [AnimationBackend]
    #   エラー: [ValueError: 未登録の名前の場合]
    # }
    def get(self, name: str) -> AnimationBackend:
        if name not in self._backends:
            raise ValueError(f"未登録の backend です: {name}")
        return self._backends[name]

    # {
    #   責務: [names: 登録済み backend の名前を昇順で返す]
    #   処理: [1: 名前を並べて返す]
    #   引数: []
    #   戻り値: [名前の tuple（昇順）]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._backends))

    # {
    #   責務: [find_by_capability: 指定能力を持つ backend の名前を昇順で返す]
    #   処理: [1: 能力集合に capability を含む backend の名前を集める]
    #   引数: [
    #     capability: 探す能力名
    #   ]
    #   戻り値: [名前の tuple（昇順）。無ければ空 tuple]
    # }
    def find_by_capability(self, capability: str) -> tuple[str, ...]:
        return tuple(
            name
            for name in sorted(self._backends)
            if capability in self._backends[name].capabilities()
        )
