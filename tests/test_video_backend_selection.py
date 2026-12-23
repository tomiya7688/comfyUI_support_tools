from __future__ import annotations

import unittest
from pathlib import PurePath

from comfyui_support_tools.shared.video_backend.backend_selection import (
    BACKEND_BUILT_IN_LIBAV,
    BACKEND_BUNDLED_CLI,
    BACKEND_EXTERNAL_CLI,
    CAPABILITY_FRAME_EXTRACT,
    CAPABILITY_PROBE,
    CAPABILITY_REENCODE,
    CAPABILITY_REMUX_REPAIR,
    MODE_AUTO,
    MODE_BUNDLED_CLI,
    Availability,
    BackendCandidate,
    BackendUnavailableError,
    enumerate_backend_candidates,
    evaluate_builtin_candidate,
    evaluate_cli_candidate,
    resolve_backend,
)

ALL_CLI = frozenset(
    {CAPABILITY_PROBE, CAPABILITY_FRAME_EXTRACT, CAPABILITY_REENCODE, CAPABILITY_REMUX_REPAIR}
)
BUILTIN_CAPS = frozenset({CAPABILITY_PROBE, CAPABILITY_FRAME_EXTRACT})


# {
#   責務: [BackendCandidateEnumerationTests: 候補の列挙と優先順位をファイルへ触れずに確認する]
#   フィールド: [なし（テストクラスは状態を持たない）]
# }
class BackendCandidateEnumerationTests(unittest.TestCase):
    # {
    #   責務: [test_order_is_builtin_bundled_external: 候補が優先順位どおりに並ぶことを確認する]
    #   処理: [1: 全指定で列挙し、種類の順序を比較する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_order_is_builtin_bundled_external(self) -> None:
        candidates = enumerate_backend_candidates(
            "/app/tools/ffmpeg", "/opt/ff/ffmpeg", "/opt/ff/ffprobe", ""
        )
        self.assertEqual(
            [item.kind for item in candidates],
            [BACKEND_BUILT_IN_LIBAV, BACKEND_BUNDLED_CLI, BACKEND_EXTERNAL_CLI],
        )

    # {
    #   責務: [test_bundled_paths_use_injected_dir_and_suffix: 同梱パスが注入されたディレクトリと拡張子から作られることを確認する]
    #   処理: [1: スペースと日本語を含むディレクトリで同梱候補を作り、パスを比較する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_bundled_paths_use_injected_dir_and_suffix(self) -> None:
        bundled_dir = "/apps/コマンド ツール/tools/ffmpeg"
        candidates = enumerate_backend_candidates(bundled_dir, None, None, ".exe")
        bundled = candidates[1]
        self.assertEqual(bundled.ffmpeg_path, str(PurePath(bundled_dir) / "ffmpeg.exe"))
        self.assertEqual(bundled.ffprobe_path, str(PurePath(bundled_dir) / "ffprobe.exe"))

    # {
    #   責務: [test_unconfigured_candidates_have_no_paths: 未同梱・未指定の候補はパスを持たないことを確認する]
    #   処理: [1: 何も指定せずに列挙し、CLI候補のパスが None であることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_unconfigured_candidates_have_no_paths(self) -> None:
        candidates = enumerate_backend_candidates(None, None, None)
        self.assertIsNone(candidates[1].ffmpeg_path)
        self.assertIsNone(candidates[2].ffmpeg_path)
        self.assertIsNone(candidates[2].ffprobe_path)

    # {
    #   責務: [test_unknown_kind_is_rejected: 未知の候補種類を拒否することを確認する]
    #   処理: [1: 未知の種類で候補を作り、ValueError になることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_unknown_kind_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BackendCandidate(kind="gpu_magic")


# {
#   責務: [CliAndBuiltinEvaluationTests: CLI候補と Built-in の利用可否判定を注入された存在確認で確認する]
#   フィールド: [なし（テストクラスは状態を持たない）]
# }
class CliAndBuiltinEvaluationTests(unittest.TestCase):
    # {
    #   責務: [test_missing_ffmpeg_is_unavailable: ffmpeg が無い場合は利用不可と理由を返すことを確認する]
    #   処理: [1: 存在しないパスを注入して判定し、available と理由を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_missing_ffmpeg_is_unavailable(self) -> None:
        candidate = BackendCandidate(
            kind=BACKEND_EXTERNAL_CLI, ffmpeg_path="/x/ffmpeg", ffprobe_path="/x/ffprobe"
        )
        result = evaluate_cli_candidate(candidate, lambda path: False, ALL_CLI)
        self.assertFalse(result.available)
        self.assertIn("ffmpeg", result.reason)
        self.assertIn("/x/ffmpeg", result.reason)

    # {
    #   責務: [test_missing_ffprobe_is_unavailable: ffprobe だけ無い場合も利用不可になることを確認する]
    #   処理: [1: ffmpeg だけ存在する存在確認を注入して判定する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_missing_ffprobe_is_unavailable(self) -> None:
        candidate = BackendCandidate(
            kind=BACKEND_BUNDLED_CLI, ffmpeg_path="/t/ffmpeg", ffprobe_path="/t/ffprobe"
        )
        result = evaluate_cli_candidate(candidate, lambda path: path == "/t/ffmpeg", ALL_CLI)
        self.assertFalse(result.available)
        self.assertIn("ffprobe", result.reason)

    # {
    #   責務: [test_unset_path_is_unavailable: 未設定の CLI 候補は未設定の理由で利用不可になることを確認する]
    #   処理: [1: パス無しの外部候補を判定し、理由に未設定が含まれることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_unset_path_is_unavailable(self) -> None:
        candidate = BackendCandidate(kind=BACKEND_EXTERNAL_CLI)
        result = evaluate_cli_candidate(candidate, lambda path: True, ALL_CLI)
        self.assertFalse(result.available)
        self.assertIn("未設定", result.reason)

    # {
    #   責務: [test_present_cli_reports_declared_capabilities: 両方存在すれば宣言した機能で利用可能になることを確認する]
    #   処理: [1: 全て存在する注入で判定し、機能集合を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_present_cli_reports_declared_capabilities(self) -> None:
        candidate = BackendCandidate(
            kind=BACKEND_EXTERNAL_CLI, ffmpeg_path="/c/ffmpeg", ffprobe_path="/c/ffprobe"
        )
        result = evaluate_cli_candidate(candidate, lambda path: True, ALL_CLI)
        self.assertTrue(result.available)
        self.assertEqual(result.capabilities, ALL_CLI)

    # {
    #   責務: [test_builtin_cannot_use_cli_evaluator: Built-in 候補を CLI 判定へ渡すと拒否されることを確認する]
    #   処理: [1: built-in 候補で evaluate_cli_candidate を呼び ValueError を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_builtin_cannot_use_cli_evaluator(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_cli_candidate(
                BackendCandidate(kind=BACKEND_BUILT_IN_LIBAV), lambda path: True, ALL_CLI
            )

    # {
    #   責務: [test_builtin_evaluation_maps_load_result: libav の読み込み結果が判定へ変換されることを確認する]
    #   処理: [1: 成功と失敗それぞれで判定し、available と理由を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_builtin_evaluation_maps_load_result(self) -> None:
        ok = evaluate_builtin_candidate(True, BUILTIN_CAPS)
        ng = evaluate_builtin_candidate(False, BUILTIN_CAPS, "libavformat が無い")
        self.assertTrue(ok.available)
        self.assertEqual(ok.capabilities, BUILTIN_CAPS)
        self.assertFalse(ng.available)
        self.assertEqual(ng.reason, "libavformat が無い")

    # {
    #   責務: [test_availability_validation: 利用不可に理由が無い判定と未知の機能を拒否することを確認する]
    #   処理: [1: 理由なしの利用不可と未知の機能で Availability を作り ValueError を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_availability_validation(self) -> None:
        with self.assertRaises(ValueError):
            Availability(kind=BACKEND_BUNDLED_CLI, available=False)
        with self.assertRaises(ValueError):
            Availability(kind=BACKEND_BUNDLED_CLI, available=True, capabilities=frozenset({"nope"}))


# {
#   責務: [BackendResolutionTests: 方式・優先順位・フォールバック・明確な失敗を確認する]
#   フィールド: [なし（テストクラスは状態を持たない）]
# }
class BackendResolutionTests(unittest.TestCase):
    # {
    #   責務: [_all_available: 3方式すべてが利用可能な判定の辞書を作る]
    #   処理: [1: 種類ごとに利用可能な Availability を作る]
    #   戻り値: [種類から判定への辞書]
    #   引数: []
    # }
    def _all_available(self) -> dict[str, Availability]:
        return {
            BACKEND_BUILT_IN_LIBAV: Availability(BACKEND_BUILT_IN_LIBAV, True, BUILTIN_CAPS),
            BACKEND_BUNDLED_CLI: Availability(BACKEND_BUNDLED_CLI, True, ALL_CLI),
            BACKEND_EXTERNAL_CLI: Availability(BACKEND_EXTERNAL_CLI, True, ALL_CLI),
        }

    # {
    #   責務: [test_auto_prefers_builtin_when_capable: auto では要求を満たす Built-in が優先されることを確認する]
    #   処理: [1: 全方式利用可能で probe を要求し、built-in が選ばれることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_auto_prefers_builtin_when_capable(self) -> None:
        result = resolve_backend(MODE_AUTO, frozenset({CAPABILITY_PROBE}), self._all_available())
        self.assertEqual(result.require_kind(), BACKEND_BUILT_IN_LIBAV)

    # {
    #   責務: [test_auto_falls_back_on_missing_capability: Built-in が機能不足なら次の CLI へ回ることを確認する]
    #   処理: [1: remux_repair を要求し、built-in を飛ばして bundled が選ばれることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_auto_falls_back_on_missing_capability(self) -> None:
        result = resolve_backend(
            MODE_AUTO, frozenset({CAPABILITY_REMUX_REPAIR}), self._all_available()
        )
        self.assertEqual(result.require_kind(), BACKEND_BUNDLED_CLI)
        self.assertFalse(result.judgements[0].usable)
        self.assertIn("必要な機能", result.judgements[0].reason)

    # {
    #   責務: [test_auto_skips_unavailable_and_uses_external: 同梱が無ければ External が選ばれることを確認する]
    #   処理: [1: bundled を利用不可にして reencode を要求し、external が選ばれることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_auto_skips_unavailable_and_uses_external(self) -> None:
        availabilities = self._all_available()
        availabilities[BACKEND_BUILT_IN_LIBAV] = evaluate_builtin_candidate(False, BUILTIN_CAPS)
        availabilities[BACKEND_BUNDLED_CLI] = Availability(
            BACKEND_BUNDLED_CLI, False, reason="同梱なし"
        )
        result = resolve_backend(MODE_AUTO, frozenset({CAPABILITY_REENCODE}), availabilities)
        self.assertEqual(result.require_kind(), BACKEND_EXTERNAL_CLI)

    # {
    #   責務: [test_explicit_mode_does_not_fallback: 個別指定が利用不可なら他方式へ回らず失敗することを確認する]
    #   処理: [1: bundled 指定で bundled を利用不可にし、BackendUnavailableError と理由を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_explicit_mode_does_not_fallback(self) -> None:
        availabilities = self._all_available()
        availabilities[BACKEND_BUNDLED_CLI] = Availability(
            BACKEND_BUNDLED_CLI, False, reason="同梱なし"
        )
        result = resolve_backend(MODE_BUNDLED_CLI, frozenset({CAPABILITY_PROBE}), availabilities)
        self.assertIsNone(result.selected_kind)
        self.assertEqual(len(result.judgements), 1)
        with self.assertRaises(BackendUnavailableError) as context:
            result.require_kind()
        self.assertIn("同梱なし", str(context.exception))

    # {
    #   責務: [test_no_backend_error_lists_every_reason: 全候補が不可なら各理由を含む明確な例外になることを確認する]
    #   処理: [1: 判定の無い auto で解決し、3候補分の理由がメッセージに含まれることを確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_no_backend_error_lists_every_reason(self) -> None:
        result = resolve_backend(MODE_AUTO, frozenset({CAPABILITY_PROBE}), {})
        self.assertIsNone(result.selected_kind)
        self.assertEqual(len(result.judgements), 3)
        with self.assertRaises(BackendUnavailableError) as context:
            result.require_kind()
        self.assertIn("未評価", str(context.exception))

    # {
    #   責務: [test_unknown_inputs_are_rejected: 未知の方式・機能・種類を拒否することを確認する]
    #   処理: [1: 各未知の入力で resolve_backend を呼び ValueError を確認する]
    #   引数: []
    #   戻り値: [なし（unittestの検証のみ）]
    # }
    def test_unknown_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            resolve_backend("turbo", frozenset(), {})
        with self.assertRaises(ValueError):
            resolve_backend(MODE_AUTO, frozenset({"teleport"}), {})
        with self.assertRaises(ValueError):
            resolve_backend(MODE_AUTO, frozenset(), {"gpu_magic": Availability("gpu_magic", True)})


if __name__ == "__main__":
    unittest.main()
