"""Built-in Tagger Service 第1段階（契約・登録・検証・正規化）の単体テスト。推論は行わない。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.built_in_tagger_service import (  # noqa: E402
    BuiltInTaggerRegistry,
    BuiltInTaggerService,
)
from comfyui_support_tools.shared.contracts.built_in_tagger import (  # noqa: E402
    BuiltInTagResult,
    TaggerBackendSpec,
    TaggerRequest,
    TaggerThresholds,
)


# {
# 責務: [ FakeBackend: テスト用の差し替え可能なbackend実装を表す ]
# フィールド: [ spec: backend仕様, response: infer が返す固定の生応答 ]
# 処理: [ 1: 仕様を公開する, 2: 固定応答を返す ]
# 補足: [ 推論は行わず、登録と差し替えの契約だけを確認する ]
# }
class FakeBackend:
    # {
    # 責務: [ __init__: 仕様と固定応答を保持する ]
    # 処理: [ 1: 仕様を保持する, 2: 応答を保持する ]
    # 引数: [ spec: backend仕様, response: 固定の生応答 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, spec: TaggerBackendSpec, response: object) -> None:
        self.spec = spec
        self._response = response

    # {
    # 責務: [ infer: 固定の生応答を返す ]
    # 処理: [ 1: 保持している応答を返す ]
    # 引数: [ image_ref: 画像参照（テストでは未使用） ]
    # 戻り値: [ payload: 固定の生応答 ]
    # }
    def infer(self, image_ref: str) -> object:
        return self._response


PIXAI_LIKE_PAYLOAD = {
    "general": {"1girl": 0.9, "hat": 0.2, "smile": 0.5},
    "character": {"hatsune": 0.95, "unknown": 0.4},
    "rating": {"safe": 0.8, "explicit": 0.1},
}


# {
# 責務: [ BuiltInTaggerContractTests: 契約・登録・正規化の振る舞いを検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 閾値と要求の検証を確認する, 2: 登録と解決を確認する, 3: 正規化結果を確認する ]
# }
class BuiltInTaggerContractTests(unittest.TestCase):
    # {
    # 責務: [ _spec: テスト用のbackend仕様を作る ]
    # 処理: [ 1: 引数から TaggerBackendSpec を作る ]
    # 引数: [ backend_id: backend識別子, version: バージョン ]
    # 戻り値: [ spec: backend仕様 ]
    # }
    def _spec(self, backend_id: str, version: str = "1.0") -> TaggerBackendSpec:
        return TaggerBackendSpec(backend_id, f"{backend_id} label", f"{backend_id}-model", version)

    # {
    # 責務: [ test_thresholds_default_and_bounds: 既定値と範囲境界を検証する ]
    # 処理: [ 1: 既定値を確認する, 2: 境界値0と1を許可する, 3: 範囲外を拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_thresholds_default_and_bounds(self) -> None:
        defaults = TaggerThresholds()
        self.assertEqual((defaults.general, defaults.character), (0.35, 0.85))
        TaggerThresholds(0, 1)
        for bad in (-0.1, 1.1, float("nan"), float("inf"), True, "0.5"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                TaggerThresholds(general=bad)

    # {
    # 責務: [ test_spec_and_request_reject_empty_fields: 仕様と要求の必須項目を検証する ]
    # 処理: [ 1: 空の仕様項目を拒否する, 2: 空の画像参照とbackend_idを拒否する, 3: 閾値型の誤りを拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_spec_and_request_reject_empty_fields(self) -> None:
        with self.assertRaises(ValueError):
            TaggerBackendSpec("", "label", "model", "1")
        with self.assertRaises(ValueError):
            TaggerBackendSpec("id", "  ", "model", "1")
        with self.assertRaises(ValueError):
            TaggerRequest("", "id")
        with self.assertRaises(ValueError):
            TaggerRequest("image.png", " ")
        with self.assertRaises(ValueError):
            TaggerRequest("image.png", "id", thresholds={"general": 0.5})  # type: ignore[arg-type]
        request = TaggerRequest("image.png", "id")
        self.assertEqual(request.thresholds, TaggerThresholds())

    # {
    # 責務: [ test_registry_rejects_duplicates_and_unknown_ids: 登録簿の重複と未登録を検証する ]
    # 処理: [ 1: 登録順を確認する, 2: 重複登録を拒否する, 3: 未登録idを拒否する, 4: 仕様の無いbackendを拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_registry_rejects_duplicates_and_unknown_ids(self) -> None:
        registry = BuiltInTaggerRegistry()
        registry.register(FakeBackend(self._spec("alpha"), {}))
        registry.register(FakeBackend(self._spec("beta"), {}))
        self.assertEqual(registry.backend_ids(), ("alpha", "beta"))
        with self.assertRaises(ValueError):
            registry.register(FakeBackend(self._spec("alpha", "2.0"), {}))
        with self.assertRaises(ValueError):
            registry.get("gamma")
        with self.assertRaises(ValueError):
            registry.register(object())  # type: ignore[arg-type]

    # {
    # 責務: [ test_service_resolves_request_to_registered_backend: 要求のbackend解決を検証する ]
    # 処理: [ 1: 登録済みidの仕様を返すことを確認する, 2: 未登録idを拒否する, 3: 要求型の誤りを拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_service_resolves_request_to_registered_backend(self) -> None:
        registry = BuiltInTaggerRegistry()
        registry.register(FakeBackend(self._spec("alpha"), PIXAI_LIKE_PAYLOAD))
        service = BuiltInTaggerService(registry)
        self.assertEqual(service.resolve(TaggerRequest("a.png", "alpha")), self._spec("alpha"))
        with self.assertRaises(ValueError):
            service.resolve(TaggerRequest("a.png", "missing"))
        with self.assertRaises(ValueError):
            service.resolve("a.png")  # type: ignore[arg-type]

    # {
    # 責務: [ test_normalize_applies_thresholds_and_metadata: 閾値適用と版情報付与を検証する ]
    # 処理: [ 1: 一般タグを一般閾値で絞る, 2: キャラクタータグをキャラクター閾値で絞る, 3: backend/モデル/版を付与する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_normalize_applies_thresholds_and_metadata(self) -> None:
        registry = BuiltInTaggerRegistry()
        registry.register(FakeBackend(self._spec("alpha", "3.2"), PIXAI_LIKE_PAYLOAD))
        service = BuiltInTaggerService(registry)
        request = TaggerRequest("a.png", "alpha", TaggerThresholds(general=0.4, character=0.9))
        output = service.normalize(request, PIXAI_LIKE_PAYLOAD)
        self.assertIsInstance(output, BuiltInTagResult)
        self.assertEqual(output.result.content_tags, ("1girl", "smile"))
        self.assertEqual(output.result.character_tags, ("hatsune",))
        self.assertEqual(output.result.rating, "safe")
        self.assertEqual(output.result.backend, "alpha")
        self.assertEqual(output.result.model, "alpha-model")
        self.assertEqual(output.backend_id, "alpha")
        self.assertEqual(output.model_id, "alpha-model")
        self.assertEqual(output.backend_version, "3.2")

    # {
    # 責務: [ test_backend_swap_keeps_caller_code: backend差し替えで呼び出し側が変わらないことを検証する ]
    # 処理: [ 1: 同じ要求処理を2つのbackendに対して実行する, 2: 同じ形の結果が返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_backend_swap_keeps_caller_code(self) -> None:
        registry = BuiltInTaggerRegistry()
        registry.register(FakeBackend(self._spec("alpha"), PIXAI_LIKE_PAYLOAD))
        registry.register(FakeBackend(self._spec("beta"), {"general": {"cat": 0.7}}))
        service = BuiltInTaggerService(registry)
        for backend_id in ("alpha", "beta"):
            request = TaggerRequest("a.png", backend_id)
            backend = registry.get(backend_id)
            output = service.normalize(request, backend.infer("a.png"))
            self.assertEqual(output.backend_id, backend_id)
            self.assertIsInstance(output.result.content_tags, tuple)

    # {
    # 責務: [ test_normalize_rejects_invalid_payload: 不正な生応答を拒否することを検証する ]
    # 処理: [ 1: error応答を拒否する, 2: 未対応形式を拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_normalize_rejects_invalid_payload(self) -> None:
        registry = BuiltInTaggerRegistry()
        registry.register(FakeBackend(self._spec("alpha"), {}))
        service = BuiltInTaggerService(registry)
        request = TaggerRequest("a.png", "alpha")
        with self.assertRaises(ValueError):
            service.normalize(request, {"error": "boom"})
        with self.assertRaises(ValueError):
            service.normalize(request, 12.5)


if __name__ == "__main__":
    unittest.main()
