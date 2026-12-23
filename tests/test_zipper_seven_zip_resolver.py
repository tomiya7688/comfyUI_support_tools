from __future__ import annotations

import unittest

from comfyui_support_tools.shared.zipper.seven_zip_resolver import (
    SOURCE_BUNDLED,
    SOURCE_CUSTOM,
    SOURCE_LEGACY_SYSTEM,
    STATUS_INVALID_CUSTOM,
    STATUS_RESOLVED,
    STATUS_UNAVAILABLE,
    SevenZipCandidate,
    SevenZipResolutionPolicy,
    build_candidates,
    bundled_executable_path,
    resolve_seven_zip,
)

BUNDLED = "C:/Apps/KadokaTools/tools/7zip/7z.exe"
CUSTOM = "D:/ツール/7-Zip 最新/7z.exe"
LEGACY = "C:/Program Files/7-Zip/7z.exe"


# {
#   責務: [SevenZipResolverTests: 7-Zip実行ファイルの候補組み立てと解決順序を確認する]
#   フィールド: [なし: 各testで入力を作る]
# }
class SevenZipResolverTests(unittest.TestCase):
    # {
    #   責務: [_available_only: 指定したパスだけ利用可能とする検証関数を作る]
    #   処理: [
    #     1: 利用可能なパスの集合を受け取る
    #     2: パスが集合に含まれるかを返す関数を作る
    #   ]
    #   引数: [paths: 利用可能とするパスの集合]
    #   戻り値: [checker: パスを受け取り利用可否を返す関数]
    # }
    def _available_only(self, *paths: str):
        available = frozenset(paths)
        return lambda path: path in available

    # {
    #   責務: [test_bundled_path_keeps_spaces_and_japanese: 同梱版パスが空白と日本語を保って組み立てられることを確認する]
    #   処理: [
    #     1: 空白と日本語を含むアプリ配置先から同梱版パスを組み立てる
    #     2: tools/7zip/7z.exe が連結された Windows 形式のパスになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_bundled_path_keeps_spaces_and_japanese(self) -> None:
        path = bundled_executable_path("C:/配布 先/KadokaTools")
        self.assertEqual(path, "C:\\配布 先\\KadokaTools\\tools\\7zip\\7z.exe")

    # {
    #   責務: [test_bundled_path_is_none_without_app_dir: 配置先が無い場合に同梱版なしとなることを確認する]
    #   処理: [
    #     1: Noneと空白のみの配置先を渡す
    #     2: どちらも None になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_bundled_path_is_none_without_app_dir(self) -> None:
        self.assertIsNone(bundled_executable_path(None))
        self.assertIsNone(bundled_executable_path("   "))

    # {
    #   責務: [test_build_candidates_order_and_default_policy: 既定方針では既存インストールを候補に含めず順序を確認する]
    #   処理: [
    #     1: 指定・同梱・既存インストールの全パスを渡す
    #     2: 既定方針では指定と同梱の2件だけになり、この順序になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_candidates_order_and_default_policy(self) -> None:
        candidates = build_candidates(CUSTOM, BUNDLED, LEGACY, SevenZipResolutionPolicy())
        self.assertEqual(
            candidates,
            (SevenZipCandidate(SOURCE_CUSTOM, CUSTOM), SevenZipCandidate(SOURCE_BUNDLED, BUNDLED)),
        )

    # {
    #   責務: [test_build_candidates_includes_legacy_when_allowed: 移行方針が許可した場合のみ既存インストールを最後に加えることを確認する]
    #   処理: [
    #     1: 移行方針を有効にして候補を組み立てる
    #     2: 既存インストールが最後の候補になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_candidates_includes_legacy_when_allowed(self) -> None:
        policy = SevenZipResolutionPolicy(allow_legacy_system_fallback=True)
        candidates = build_candidates("", BUNDLED, LEGACY, policy)
        self.assertEqual(
            candidates,
            (
                SevenZipCandidate(SOURCE_BUNDLED, BUNDLED),
                SevenZipCandidate(SOURCE_LEGACY_SYSTEM, LEGACY),
            ),
        )

    # {
    #   責務: [test_build_candidates_skips_blank_custom: 空白だけの指定パスを未指定として扱うことを確認する]
    #   処理: [
    #     1: 空白だけの指定パスで候補を組み立てる
    #     2: 指定候補が作られず同梱版だけになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_candidates_skips_blank_custom(self) -> None:
        candidates = build_candidates("   ", BUNDLED, None, SevenZipResolutionPolicy())
        self.assertEqual(candidates, (SevenZipCandidate(SOURCE_BUNDLED, BUNDLED),))

    # {
    #   責務: [test_custom_path_is_preferred_over_bundled: 有効な指定パスが同梱版より優先されることを確認する]
    #   処理: [
    #     1: 指定と同梱の両方が利用可能な状態で解決する
    #     2: 指定パスが選ばれ、同梱版は検証されないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_custom_path_is_preferred_over_bundled(self) -> None:
        candidates = build_candidates(CUSTOM, BUNDLED, None, SevenZipResolutionPolicy())
        resolution = resolve_seven_zip(
            candidates, self._available_only(CUSTOM, BUNDLED), SevenZipResolutionPolicy()
        )
        self.assertEqual(resolution.status, STATUS_RESOLVED)
        self.assertEqual(resolution.selected, SevenZipCandidate(SOURCE_CUSTOM, CUSTOM))
        self.assertEqual(len(resolution.checks), 1)
        self.assertEqual(resolution.message, "")

    # {
    #   責務: [test_bundled_is_used_when_custom_absent: 指定が無い場合に同梱版が標準で使われることを確認する]
    #   処理: [
    #     1: 指定パスなしで同梱版だけ利用可能な状態で解決する
    #     2: 同梱版が選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_bundled_is_used_when_custom_absent(self) -> None:
        candidates = build_candidates("", BUNDLED, None, SevenZipResolutionPolicy())
        resolution = resolve_seven_zip(
            candidates, self._available_only(BUNDLED), SevenZipResolutionPolicy()
        )
        self.assertEqual(resolution.status, STATUS_RESOLVED)
        self.assertEqual(resolution.selected, SevenZipCandidate(SOURCE_BUNDLED, BUNDLED))

    # {
    #   責務: [test_invalid_custom_stops_without_fallback: 既定方針では無効な指定パスで黙って別候補へ進まず停止することを確認する]
    #   処理: [
    #     1: 指定パスが無効で同梱版が利用可能な状態で解決する
    #     2: invalid_custom で停止し、選択候補が無く、同梱版は検証されないことを確認する
    #     3: 通知文に無効だった指定パスが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_custom_stops_without_fallback(self) -> None:
        candidates = build_candidates(CUSTOM, BUNDLED, None, SevenZipResolutionPolicy())
        resolution = resolve_seven_zip(
            candidates, self._available_only(BUNDLED), SevenZipResolutionPolicy()
        )
        self.assertEqual(resolution.status, STATUS_INVALID_CUSTOM)
        self.assertIsNone(resolution.selected)
        self.assertEqual(len(resolution.checks), 1)
        self.assertIn(CUSTOM, resolution.message)

    # {
    #   責務: [test_invalid_custom_falls_back_with_notice: 方針が許す場合は同梱版へ進み、無効だった指定パスを通知することを確認する]
    #   処理: [
    #     1: 同梱版へのfallbackを許可して、指定パスが無効な状態で解決する
    #     2: 同梱版が選ばれ、検証履歴が指定→同梱の順になることを確認する
    #     3: 通知文に無効だった指定パスが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_custom_falls_back_with_notice(self) -> None:
        policy = SevenZipResolutionPolicy(fallback_to_bundled_on_invalid_custom=True)
        candidates = build_candidates(CUSTOM, BUNDLED, None, policy)
        resolution = resolve_seven_zip(candidates, self._available_only(BUNDLED), policy)
        self.assertEqual(resolution.status, STATUS_RESOLVED)
        self.assertEqual(resolution.selected, SevenZipCandidate(SOURCE_BUNDLED, BUNDLED))
        self.assertEqual([check.available for check in resolution.checks], [False, True])
        self.assertIn(CUSTOM, resolution.message)

    # {
    #   責務: [test_legacy_used_only_when_allowed: 既存インストールは移行方針が許可した場合だけ使われることを確認する]
    #   処理: [
    #     1: 同梱版が無く既存インストールだけ利用可能な状態で、許可なしに解決する
    #     2: 利用不可になることを確認する
    #     3: 許可ありで解決し、既存インストールが選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_legacy_used_only_when_allowed(self) -> None:
        denied = resolve_seven_zip(
            build_candidates("", None, LEGACY, SevenZipResolutionPolicy()),
            self._available_only(LEGACY),
            SevenZipResolutionPolicy(),
        )
        self.assertEqual(denied.status, STATUS_UNAVAILABLE)

        policy = SevenZipResolutionPolicy(allow_legacy_system_fallback=True)
        allowed = resolve_seven_zip(
            build_candidates("", None, LEGACY, policy), self._available_only(LEGACY), policy
        )
        self.assertEqual(allowed.status, STATUS_RESOLVED)
        self.assertEqual(allowed.selected, SevenZipCandidate(SOURCE_LEGACY_SYSTEM, LEGACY))

    # {
    #   責務: [test_unavailable_when_no_candidate_usable: 全候補が利用不可なら利用不可として通知することを確認する]
    #   処理: [
    #     1: 候補が1件もない状態で解決する
    #     2: unavailable になり、選択候補が無く、通知文があることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unavailable_when_no_candidate_usable(self) -> None:
        resolution = resolve_seven_zip((), self._available_only(), SevenZipResolutionPolicy())
        self.assertEqual(resolution.status, STATUS_UNAVAILABLE)
        self.assertIsNone(resolution.selected)
        self.assertEqual(resolution.checks, ())
        self.assertNotEqual(resolution.message, "")

    # {
    #   責務: [test_checker_receives_exact_path: 検証関数へ候補パスがそのまま渡されることを確認する]
    #   処理: [
    #     1: 検証関数が受け取ったパスを記録する
    #     2: 指定パスの空白と日本語が変形されずに渡されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checker_receives_exact_path(self) -> None:
        received: list[str] = []

        # {
        #   責務: [checker: 受け取ったパスを記録し、利用不可として返す]
        #   処理: [1: パスを記録する, 2: 利用不可を返す]
        #   引数: [path: 検証対象の実行ファイルパス]
        #   戻り値: [available: 常にFalse]
        # }
        def checker(path: str) -> bool:
            received.append(path)
            return False

        resolve_seven_zip(
            build_candidates(CUSTOM, None, None, SevenZipResolutionPolicy()),
            checker,
            SevenZipResolutionPolicy(),
        )
        self.assertEqual(received, [CUSTOM])

    # {
    #   責務: [test_candidate_rejects_unknown_source_and_empty_path: 候補生成時に不正な出所と空パスを拒否することを確認する]
    #   処理: [
    #     1: 未知の出所で候補を作り ValueError になることを確認する
    #     2: 空パスで候補を作り ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_candidate_rejects_unknown_source_and_empty_path(self) -> None:
        with self.assertRaises(ValueError):
            SevenZipCandidate("unknown", BUNDLED)
        with self.assertRaises(ValueError):
            SevenZipCandidate(SOURCE_BUNDLED, "")


if __name__ == "__main__":
    unittest.main()
