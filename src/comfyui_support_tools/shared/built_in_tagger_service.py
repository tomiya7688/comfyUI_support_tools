"""Built-in Tagger Service の backend 登録・要求検証・結果正規化（第1段階: 推論は行わない）。"""

from __future__ import annotations

from typing import Any, Protocol

from comfyui_support_tools.shared.contracts.built_in_tagger import (
    BuiltInTagResult,
    TaggerBackendSpec,
    TaggerRequest,
    TaggerThresholds,
)
from comfyui_support_tools.shared.tag_result_normalizer import parse_tag_result


# {
# 責務: [ TaggerBackend: Built-in backendが満たす共通インターフェースを定義する ]
# フィールド: [ spec: backendの識別情報 ]
# 処理: [ 1: 識別情報を公開する, 2: 画像参照から生のタグ応答を作る ]
# 補足: [ 第1段階では契約のみ。infer の実装は後続段階のbackendが行う ]
# }
class TaggerBackend(Protocol):
    spec: TaggerBackendSpec

    # {
    # 責務: [ infer: 画像参照から生のタグ応答を得る ]
    # 処理: [ 1: 後続段階のbackendが推論を実行する, 2: backend固有の生応答を返す ]
    # 引数: [ image_ref: 画像のパスまたは識別子 ]
    # 戻り値: [ payload: backend固有の生応答 ]
    # }
    def infer(self, image_ref: str) -> Any: ...


# {
# 責務: [ BuiltInTaggerRegistry: backend識別子と実装の対応を保持する ]
# フィールド: [ _backends: backend_idから登録済みbackendへの対応 ]
# 処理: [ 1: 同一backend_idの重複登録を拒否する, 2: 識別子で実装を引き当てる, 3: 登録順の識別子一覧を返す ]
# }
class BuiltInTaggerRegistry:
    # {
    # 責務: [ __init__: 空のbackend登録簿を作る ]
    # 処理: [ 1: 空の辞書を作る ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self) -> None:
        self._backends: dict[str, TaggerBackend] = {}

    # {
    # 責務: [ register: backendを登録する ]
    # 処理: [ 1: specの型を確認する, 2: 重複idを拒否する, 3: 登録する ]
    # 引数: [ backend: 登録するbackend ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: spec不正またはbackend_id重複 ]
    # 副作用: [ _backends に1件追加する ]
    # }
    def register(self, backend: TaggerBackend) -> None:
        spec = getattr(backend, "spec", None)
        if not isinstance(spec, TaggerBackendSpec):
            raise ValueError("backend.spec must be a TaggerBackendSpec")
        if spec.backend_id in self._backends:
            raise ValueError(f"backend_id is already registered: {spec.backend_id}")
        self._backends[spec.backend_id] = backend

    # {
    # 責務: [ get: backend_idに対応するbackendを返す ]
    # 処理: [ 1: 登録簿を引く, 2: 未登録なら例外にする ]
    # 引数: [ backend_id: backend識別子 ]
    # 戻り値: [ backend: 登録済みbackend ]
    # エラー: [ ValueError: 未登録のbackend_id ]
    # }
    def get(self, backend_id: str) -> TaggerBackend:
        backend = self._backends.get(backend_id)
        if backend is None:
            raise ValueError(f"未登録のTagger backendです: {backend_id}")
        return backend

    # {
    # 責務: [ backend_ids: 登録済みbackend識別子を登録順で返す ]
    # 処理: [ 1: 登録簿のキーを取り出す, 2: タプルにする ]
    # 引数: [ なし ]
    # 戻り値: [ ids: backend識別子のタプル ]
    # }
    def backend_ids(self) -> tuple[str, ...]:
        return tuple(self._backends)


# {
# 責務: [ BuiltInTaggerService: 要求の検証と生応答の正規化を行う ]
# フィールド: [ _registry: 登録済みbackendの登録簿 ]
# 処理: [ 1: 要求のbackendを登録簿で解決する, 2: 生応答を共通TagResultへ正規化する ]
# 補足: [ 推論の実行（infer の呼び出し）は後続段階で追加する ]
# }
class BuiltInTaggerService:
    # {
    # 責務: [ __init__: 登録簿を受け取りサービスを作る ]
    # 処理: [ 1: 登録簿を保持する ]
    # 引数: [ registry: backend登録簿 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, registry: BuiltInTaggerRegistry) -> None:
        self._registry = registry

    # {
    # 責務: [ resolve: 要求に対応するbackend仕様を検証して返す ]
    # 処理: [ 1: 要求の型を確認する, 2: backend_idを登録簿で解決する, 3: 仕様を返す ]
    # 引数: [ request: タグ付け要求 ]
    # 戻り値: [ spec: 解決されたbackend仕様 ]
    # エラー: [ ValueError: 要求の型不正または未登録backend ]
    # }
    def resolve(self, request: TaggerRequest) -> TaggerBackendSpec:
        if not isinstance(request, TaggerRequest):
            raise ValueError("request must be a TaggerRequest")
        return self._registry.get(request.backend_id).spec

    # {
    # 責務: [ normalize: backendの生応答を共通のタグ結果へ正規化する ]
    # 処理: [ 1: 要求からbackend仕様を解決する, 2: 閾値で既存の正規化処理を呼ぶ, 3: backend/モデル/バージョンを付与する ]
    # 引数: [ request: タグ付け要求, payload: backend固有の生応答 ]
    # 戻り値: [ tag_result: 正規化済みタグ結果 ]
    # エラー: [ ValueError: 要求不正、未登録backend、または応答形式が不正 ]
    # }
    def normalize(self, request: TaggerRequest, payload: Any) -> BuiltInTagResult:
        spec = self.resolve(request)
        thresholds: TaggerThresholds = request.thresholds
        result = parse_tag_result(
            payload,
            thresholds.general,
            thresholds.character,
            backend_id=spec.backend_id,
            model=spec.model_id,
        )
        return BuiltInTagResult(
            result=result,
            backend_id=spec.backend_id,
            model_id=spec.model_id,
            backend_version=spec.version,
        )
