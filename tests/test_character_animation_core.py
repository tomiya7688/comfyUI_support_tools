from __future__ import annotations

import pathlib
import unittest

from comfyui_support_tools.shared.character_animation.backend_contract import (
    CAP_CANCEL,
    CAP_FULL_BODY_MOTION,
    CAP_PRECISION_SMALL_MOTION,
    AnimationResult,
    BackendRegistry,
)
from comfyui_support_tools.shared.character_animation.evaluation import (
    cosine_distance,
    evaluate_frame,
    fixed_region_pixel_drift,
)
from comfyui_support_tools.shared.character_animation.request import (
    MODE_POSE_FULL_BODY,
    MODE_PRECISION_IDLE,
    AnimationRequest,
    validate_animation_request,
)
from comfyui_support_tools.shared.character_animation.review_loop import (
    ACTION_ACCEPT,
    ACTION_FREEZE_REGION,
    ACTION_RAISE_IDENTITY,
    ACTION_STOP_FAILED,
    decide_revision,
    select_best_candidate,
)
from comfyui_support_tools.shared.character_animation.routing import dispatch_animation

PACKAGE_DIR = (
    pathlib.Path(__file__).resolve().parents[1]
    / "src"
    / "comfyui_support_tools"
    / "shared"
    / "character_animation"
)


# {
#   責務: [FakeBackend: テスト用の backend（契約を満たす固定の応答を返す）]
#   フィールド: [
#     name: backend の名前
#     runtime: 実行 runtime の種類（comfyui、service など）
#     caps: 対応能力の集合
#     state: health が返す状態文字列
#   ]
# }
class FakeBackend:
    # {
    #   責務: [__init__: テスト用 backend の設定を保持する]
    #   処理: [1: 名前・runtime・能力・状態を属性に保存する]
    #   引数: [
    #     name: backend の名前
    #     runtime: runtime の種類
    #     caps: 対応能力の集合
    #     state: health の状態文字列
    #   ]
    #   戻り値: []
    # }
    def __init__(self, name: str, runtime: str, caps: frozenset[str], state: str = "ok") -> None:
        self.name = name
        self.runtime = runtime
        self.caps = caps
        self.state = state

    # {
    #   責務: [describe: backend の名前と runtime を返す]
    #   処理: [1: name と runtime の辞書を返す]
    #   引数: []
    #   戻り値: [name と runtime を含む辞書]
    # }
    def describe(self) -> dict[str, str]:
        return {"name": self.name, "runtime": self.runtime}

    # {
    #   責務: [capabilities: 対応能力の集合を返す]
    #   処理: [1: 保存した能力の集合を返す]
    #   引数: []
    #   戻り値: [能力名の frozenset]
    # }
    def capabilities(self) -> frozenset[str]:
        return self.caps

    # {
    #   責務: [health: 設定された状態文字列を返す]
    #   処理: [1: state を返す]
    #   引数: []
    #   戻り値: [状態文字列]
    # }
    def health(self) -> str:
        return self.state

    # {
    #   責務: [animate: 参照画像の数を含む固定の結果を返す]
    #   処理: [1: backend 名と参照画像数を含む AnimationResult を返す]
    #   引数: [
    #     request: 検証済みの AnimationRequest
    #   ]
    #   戻り値: [AnimationResult]
    # }
    def animate(self, request: AnimationRequest) -> AnimationResult:
        return AnimationResult(
            backend=self.name,
            frames=(f"{self.name}-frame",),
            parameters={"images": len(request.reference_images)},
        )

    # {
    #   責務: [cancel: テスト用に常に取消成功を返す]
    #   処理: [1: True を返す]
    #   引数: [
    #     job_id: 取り消す job の ID
    #   ]
    #   戻り値: [True]
    # }
    def cancel(self, job_id: str) -> bool:
        return True


# {
#   責務: [_request: テスト用の標準的な開始要求を作り、項目を上書きできるようにする]
#   処理: [
#     1: 参考画像1枚・prompt・2秒・12fps・精密モードの既定値を用意する
#     2: 引数 overrides の項目で既定値を上書きし、AnimationRequest を作る
#   ]
#   引数: [
#     overrides: 上書きする項目名と値
#   ]
#   戻り値: [AnimationRequest]
# }
def _request(**overrides: object) -> AnimationRequest:
    base: dict[str, object] = {
        "reference_images": ("canonical.png",),
        "prompt": "まばたき",
        "duration_seconds": 2.0,
        "fps": 12,
        "mode": MODE_PRECISION_IDLE,
    }
    base.update(overrides)
    return AnimationRequest(**base)  # type: ignore[arg-type]


# {
#   責務: [CharacterAnimationCoreTests: 開始要求・backend 登録・評価・再生成判定・振り分けを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CharacterAnimationCoreTests(unittest.TestCase):
    # {
    #   責務: [test_single_canonical_image_is_enough: 参考画像1枚・prompt付きの要求が検証を通ることを確認する]
    #   処理: [
    #     1: 画像1枚と prompt を指定した要求を作る
    #     2: 検証が例外なく通り、同じ要求が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_single_canonical_image_is_enough(self) -> None:
        request = _request()
        self.assertIs(validate_animation_request(request), request)
        self.assertEqual(request.prompt, "まばたき")

    # {
    #   責務: [test_invalid_requests_are_rejected: 画像数・モード・強度・型などの不正な要求を拒否することを確認する]
    #   処理: [
    #     1: 参考画像0枚、9枚、未知のモードを不正として例外を確認する
    #     2: 強度の範囲外、長さの範囲外、bool の fps を不正として例外を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_requests_are_rejected(self) -> None:
        invalid = [
            _request(reference_images=()),
            _request(reference_images=tuple(f"{i}.png" for i in range(9))),
            _request(mode="txt2mov"),
            _request(motion_strength=1.5),
            _request(identity_strength=-0.1),
            _request(duration_seconds=0.01),
            _request(fps=True),
        ]
        for request in invalid:
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    validate_animation_request(request)

    # {
    #   責務: [test_registry_rejects_duplicates_and_unknown_capabilities: 登録簿の重複と未知の能力を拒否することを確認する]
    #   処理: [
    #     1: 同名の backend を二度登録して例外を確認する
    #     2: 未知の能力を持つ backend の登録が例外になることを確認する
    #     3: 未登録の名前の取得が例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_registry_rejects_duplicates_and_unknown_capabilities(self) -> None:
        registry = BackendRegistry()
        registry.register(FakeBackend("a", "comfyui", frozenset({CAP_PRECISION_SMALL_MOTION})))
        with self.assertRaises(ValueError):
            registry.register(FakeBackend("a", "service", frozenset()))
        with self.assertRaises(ValueError):
            registry.register(FakeBackend("b", "service", frozenset({"unknown_cap"})))
        with self.assertRaises(ValueError):
            registry.get("missing")

    # {
    #   責務: [test_swapping_backend_does_not_change_consumer: backend を差し替えても同じ呼び出しで結果が得られることを確認する]
    #   処理: [
    #     1: 精密系の backend を登録して振り分けると、その名前の結果になることを確認する
    #     2: 別 runtime の全身モーション backend を追加し、同じ関数で全身モードが振り分けられることを確認する
    #     3: 能力が無いモードを指定した場合は例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_swapping_backend_does_not_change_consumer(self) -> None:
        registry = BackendRegistry()
        registry.register(
            FakeBackend("precision", "comfyui", frozenset({CAP_PRECISION_SMALL_MOTION}))
        )
        result = dispatch_animation(registry, _request())
        self.assertEqual(result.backend, "precision")
        registry.register(
            FakeBackend(
                "full_body_service", "service", frozenset({CAP_FULL_BODY_MOTION, CAP_CANCEL})
            )
        )
        result = dispatch_animation(registry, _request(mode=MODE_POSE_FULL_BODY))
        self.assertEqual(result.backend, "full_body_service")
        with self.assertRaises(ValueError):
            dispatch_animation(BackendRegistry(), _request())

    # {
    #   責務: [test_unavailable_backend_is_not_dispatched: 利用不可の backend へ振り分けないことを確認する]
    #   処理: [
    #     1: health が unavailable の backend だけを登録する
    #     2: 振り分けが例外になることを確認する
    #     3: backend_name で能力の無い backend を指定すると例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unavailable_backend_is_not_dispatched(self) -> None:
        registry = BackendRegistry()
        registry.register(
            FakeBackend(
                "down", "comfyui", frozenset({CAP_PRECISION_SMALL_MOTION}), state="unavailable"
            )
        )
        with self.assertRaises(ValueError):
            dispatch_animation(registry, _request())
        registry.register(FakeBackend("other", "service", frozenset({CAP_FULL_BODY_MOTION})))
        with self.assertRaises(ValueError):
            dispatch_animation(registry, _request(backend_name="other"))

    # {
    #   責務: [test_pixel_drift_counts_only_fixed_region: 固定領域の画素ずれだけを平均することを確認する]
    #   処理: [
    #     1: 同一画素のずれが0になることを確認する
    #     2: マスク内の差だけが平均に入ることを確認する
    #     3: マスクが空なら0、長さ不一致なら例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pixel_drift_counts_only_fixed_region(self) -> None:
        self.assertEqual(fixed_region_pixel_drift([10, 20], [10, 20], [True, True]), 0.0)
        self.assertAlmostEqual(
            fixed_region_pixel_drift([0, 0, 0], [255, 0, 0], [True, False, False]), 1.0
        )
        self.assertAlmostEqual(fixed_region_pixel_drift([0, 0], [255, 0], [True, False]), 1.0)
        self.assertEqual(fixed_region_pixel_drift([0, 0], [255, 255], [False, False]), 0.0)
        with self.assertRaises(ValueError):
            fixed_region_pixel_drift([0], [0, 0], [True])

    # {
    #   責務: [test_cosine_distance_and_zero_vector: コサイン距離の値とゼロベクトルの拒否を確認する]
    #   処理: [
    #     1: 同じ方向のベクトルの距離が0、直交が1になることを確認する
    #     2: ゼロベクトルが例外になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cosine_distance_and_zero_vector(self) -> None:
        self.assertAlmostEqual(cosine_distance([1.0, 2.0], [2.0, 4.0]), 0.0)
        self.assertAlmostEqual(cosine_distance([1.0, 0.0], [0.0, 1.0]), 1.0)
        with self.assertRaises(ValueError):
            cosine_distance([0.0, 0.0], [1.0, 0.0])

    # {
    #   責務: [test_cosine_distance_rejects_non_numeric_with_value_error: 非数値の要素が TypeError ではなく ValueError になることを確認する]
    #   処理: [
    #     1: 文字列や None を含むベクトルを渡し、ValueError が上がることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cosine_distance_rejects_non_numeric_with_value_error(self) -> None:
        with self.assertRaises(ValueError):
            cosine_distance([1.0, "a"], [1.0, 0.0])
        with self.assertRaises(ValueError):
            cosine_distance([1.0, 0.0], [None, 1.0])

    # {
    #   責務: [test_evaluate_frame_detects_identity_and_pixel_drift: 部位別の同一性ずれと固定領域の画素ずれで hard reject することを確認する]
    #   処理: [
    #     1: 画素も同一性も閾値内なら hard reject にならないことを確認する
    #     2: 髪だけが大きくずれたら髪が drifted_parts に入り hard reject になることを確認する
    #     3: 固定領域の画素が大きく変わったら画素ずれの理由が付くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_evaluate_frame_detects_identity_and_pixel_drift(self) -> None:
        reference = [100, 100, 100, 100]
        mask = [True, True, True, True]
        ref_feat = {"face": [1.0, 0.0], "hair": [0.0, 1.0]}
        clean = evaluate_frame(
            reference, reference, mask, ref_feat, {"face": [1.0, 0.01], "hair": [0.0, 1.0]}
        )
        self.assertFalse(clean.hard_reject)
        hair_drift = evaluate_frame(
            reference, reference, mask, ref_feat, {"face": [1.0, 0.0], "hair": [1.0, 0.0]}
        )
        self.assertTrue(hair_drift.hard_reject)
        self.assertEqual(hair_drift.drifted_parts, ("hair",))
        pixel_drift = evaluate_frame(
            [0, 0], [255, 255], [True, True], {"face": [1.0]}, {"face": [1.0]}
        )
        self.assertTrue(pixel_drift.hard_reject)
        self.assertTrue(any("画素ずれ" in reason for reason in pixel_drift.reasons))

    # {
    #   責務: [test_revision_decision_and_best_of_n: 次の手の決定と Best-of-N の候補選択を確認する]
    #   処理: [
    #     1: 合格なら accept、試行上限到達なら stop_failed になることを確認する
    #     2: 同一性ずれは同一性の強化、画素ずれは固定領域の強化になることを確認する
    #     3: Best-of-N は hard reject を除き、最小スコアの候補を選ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_revision_decision_and_best_of_n(self) -> None:
        reference = [100, 100]
        mask = [True, True]
        ok = evaluate_frame(reference, reference, mask, {"face": [1.0]}, {"face": [1.0]})
        self.assertEqual(decide_revision(ok, attempt=1).action, ACTION_ACCEPT)
        bad_identity = evaluate_frame(
            reference, reference, mask, {"face": [1.0, 0.0]}, {"face": [0.0, 1.0]}
        )
        self.assertEqual(decide_revision(bad_identity, attempt=1).action, ACTION_RAISE_IDENTITY)
        self.assertEqual(
            decide_revision(bad_identity, attempt=3, max_attempts=3).action, ACTION_STOP_FAILED
        )
        bad_pixel = evaluate_frame(
            [0, 0], [255, 255], [True, True], {"face": [1.0]}, {"face": [1.0]}
        )
        self.assertEqual(decide_revision(bad_pixel, attempt=1).action, ACTION_FREEZE_REGION)
        with self.assertRaises(ValueError):
            decide_revision(ok, attempt=0)
        candidates = [
            bad_identity,
            ok,
            evaluate_frame(reference, reference, mask, {"face": [1.0]}, {"face": [1.0]}),
        ]
        self.assertEqual(select_best_candidate(candidates), 1)
        self.assertIsNone(select_best_candidate([bad_identity, bad_pixel]))

    # {
    #   責務: [test_package_does_not_depend_on_txt2mov: キャラクターアニメーションのコードが txt2mov に依存しないことを確認する]
    #   処理: [
    #     1: パッケージ内の各 .py ファイルを読む
    #     2: txt2mov の文字列が含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_package_does_not_depend_on_txt2mov(self) -> None:
        for path in PACKAGE_DIR.glob("*.py"):
            with self.subTest(path=path.name):
                self.assertNotIn("txt2mov", path.read_text(encoding="utf-8").lower())


if __name__ == "__main__":
    unittest.main()
