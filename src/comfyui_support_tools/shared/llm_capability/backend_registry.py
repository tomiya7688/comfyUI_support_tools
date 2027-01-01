from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from comfyui_support_tools.shared.llm_capability.capability_contract import (
    CapabilityDeclaration,
    CapabilityKind,
)


# {
#   責務: [BackendType: backendの配置種別（Built-in / External）を表す。API上の扱いは同一]
#   フィールド: [builtin, external]
# }
class BackendType(str, Enum):
    BUILTIN = "builtin"
    EXTERNAL = "external"


# {
#   責務: [BackendDeclaration: 1つのLLM backendの識別子・配置種別・宣言済みCapability集合を保持する]
#   フィールド: [
#     backend_id: backendの一意な識別子
#     backend_type: Built-in / Externalの区分
#     capabilities: backendが宣言したCapabilityの不変タプル（種別ごとに1件）
#   ]
#   処理: [1: backend_idの空でなさを検証する, 2: backend_typeをBackendTypeへ変換する, 3: Capabilityの種別重複を拒否する]
#   引数: [
#     backend_id: backendの一意な識別子
#     backend_type: Built-in / Externalの区分
#     capabilities: CapabilityDeclarationの反復可能オブジェクト
#   ]
#   戻り値: []
#   エラー: [ValueError: 識別子が空、区分が不正、またはCapability種別が重複する場合]
# }
@dataclass(frozen=True)
class BackendDeclaration:
    backend_id: str
    backend_type: BackendType
    capabilities: tuple[CapabilityDeclaration, ...] = ()

    # {
    #   責務: [__post_init__: backend宣言を検証して不変な形で保持する]
    #   処理: [1: backend_idを検証して前後空白を除く, 2: backend_typeを変換する, 3: capabilitiesを不変タプル化し種別重複を検査する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 宣言値が不正な場合]
    # }
    def __post_init__(self) -> None:
        identifier = self.backend_id.strip() if isinstance(self.backend_id, str) else ""
        if not identifier:
            raise ValueError("backend_id は空でない文字列で指定してください")
        object.__setattr__(self, "backend_id", identifier)
        object.__setattr__(self, "backend_type", BackendType(self.backend_type))
        capabilities = tuple(self.capabilities)
        seen_kinds: set[CapabilityKind] = set()
        for capability in capabilities:
            if not isinstance(capability, CapabilityDeclaration):
                raise ValueError("capabilities は CapabilityDeclaration のみ指定できます")
            # 同じ種別を2回宣言すると適合判定が曖昧になるため拒否する
            if capability.kind in seen_kinds:
                raise ValueError(f"Capability種別が重複しています: {capability.kind.value}")
            seen_kinds.add(capability.kind)
        object.__setattr__(self, "capabilities", capabilities)

    # {
    #   責務: [capability_for: 指定種別のCapability宣言を返す]
    #   処理: [1: 宣言済みCapabilityを種別で探す, 2: 見つからなければNoneを返す]
    #   引数: [kind: 探すCapability種別]
    #   戻り値: [CapabilityDeclaration | None: 宣言が有る場合はその値、無い場合None]
    # }
    def capability_for(self, kind: CapabilityKind) -> CapabilityDeclaration | None:
        for capability in self.capabilities:
            if capability.kind == kind:
                return capability
        return None


# {
#   責務: [LLMBackendRegistry: 登録されたLLM backendを保持し、決定的な順序で一覧を返す]
#   フィールド: [_backends: backend_idから宣言への辞書]
#   処理: [1: backendを重複なく登録する, 2: backend_idの昇順で一覧を返す, 3: 指定idの宣言を返す]
# }
class LLMBackendRegistry:
    # {
    #   責務: [__init__: 空のbackend登録簿を作る]
    #   処理: [1: backend_id keyの空辞書を用意する]
    #   引数: []
    #   戻り値: []
    # }
    def __init__(self) -> None:
        self._backends: dict[str, BackendDeclaration] = {}

    # {
    #   責務: [register: backend宣言を登録簿へ追加する]
    #   処理: [1: backend_idの重複を確認する, 2: 宣言を登録する]
    #   引数: [backend: 登録するbackend宣言]
    #   戻り値: []
    #   エラー: [ValueError: 同じbackend_idが既に登録されている場合]
    # }
    def register(self, backend: BackendDeclaration) -> None:
        if backend.backend_id in self._backends:
            raise ValueError(f"backend_id が重複しています: {backend.backend_id}")
        self._backends[backend.backend_id] = backend

    # {
    #   責務: [list_backends: 登録済みbackendをbackend_idの昇順で返す]
    #   処理: [1: 登録済み宣言を集める, 2: backend_idの昇順に並べて不変タプルで返す]
    #   引数: []
    #   戻り値: [tuple[BackendDeclaration, ...]: backend_id昇順のbackend宣言]
    # }
    def list_backends(self) -> tuple[BackendDeclaration, ...]:
        return tuple(self._backends[key] for key in sorted(self._backends))

    # {
    #   責務: [get_backend: 指定backend_idの宣言を返す]
    #   処理: [1: backend_idで登録簿を検索する, 2: 見つかった宣言を返す]
    #   引数: [backend_id: 取得するbackendの識別子]
    #   戻り値: [BackendDeclaration: 登録済みのbackend宣言]
    #   エラー: [KeyError: 未登録のbackend_idの場合]
    # }
    def get_backend(self, backend_id: str) -> BackendDeclaration:
        return self._backends[backend_id]
