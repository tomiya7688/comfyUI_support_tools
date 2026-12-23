"""外部モデル取得の純粋ロジック（登録簿・取得計画・SHA-256照合）の単体テスト。"""

from __future__ import annotations

import dataclasses
import unittest
from pathlib import PurePosixPath

from comfyui_support_tools.shared.model_acquisition.digest import (
    DigestMismatchError,
    check_sha256,
    compute_sha256_hex,
)
from comfyui_support_tools.shared.model_acquisition.plan import (
    STATE_ACQUIRED,
    STATE_NOT_ACQUIRED,
    STATE_UPDATE_AVAILABLE,
    build_acquisition_plan,
    classify_install_state,
)
from comfyui_support_tools.shared.model_acquisition.registry import (
    SLOT_CHECKPOINTS,
    USAGE_PERMITTED,
    USAGE_PROHIBITED,
    ModelEntry,
    validate_model_entry,
)

_SHA_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
_SHA_OTHER = "0" * 64


# {
#   責務: [_valid_entry: 検証を通る登録簿1件の見本を作る]
#   処理: [
#     1: 機能・版固定・配置先など全項目が正しい取得定義を返す
#   ]
#   引数: []
#   戻り値: [entry: 検証を通る取得定義]
# }
def _valid_entry() -> ModelEntry:
    # テスト用の正しい取得定義（実在のモデルではない）
    return ModelEntry(
        feature="image_generation",
        model_id="sd15_base",
        source_url="https://example.invalid/models/sd15.safetensors",
        revision="abc123",
        file_name="sd15.safetensors",
        sha256=_SHA_ABC,
        file_format="safetensors",
        slot=SLOT_CHECKPOINTS,
        license_name="test-license",
        license_usage=USAGE_PERMITTED,
        commercial_use="unknown",
        auth_env="HF_TOKEN",
    )


# {
#   責務: [ModelEntryValidationTests: 登録簿1件の項目検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ModelEntryValidationTests(unittest.TestCase):
    # {
    #   責務: [test_valid_entry_passes: 正しい取得定義が検証を通ることを確認する]
    #   処理: [
    #     1: 見本の取得定義を検証する
    #     2: 例外が出ないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_entry_passes(self) -> None:
        validate_model_entry(_valid_entry())

    # {
    #   責務: [test_rejects_non_https_or_credentialed_url: httpsでない、または認証情報を含むURLを拒否することを確認する]
    #   処理: [
    #     1: http のURLを拒否することを確認する
    #     2: userinfo を含む https のURLを拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_https_or_credentialed_url(self) -> None:
        for url in (
            "http://example.invalid/a.safetensors",
            "https://user:secret@example.invalid/a.safetensors",
        ):
            entry = dataclasses.replace(_valid_entry(), source_url=url)
            with self.assertRaises(ValueError):
                validate_model_entry(entry)

    # {
    #   責務: [test_rejects_path_like_file_name: パス区切りを含むファイル名を拒否することを確認する]
    #   処理: [
    #     1: 上位ディレクトリ参照と区切り文字を含む名前を拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_path_like_file_name(self) -> None:
        for name in ("../evil.safetensors", "sub/a.safetensors", "..\\a.safetensors", ""):
            entry = dataclasses.replace(_valid_entry(), file_name=name)
            with self.assertRaises(ValueError):
                validate_model_entry(entry)

    # {
    #   責務: [test_rejects_bad_sha256_and_unknown_enums: SHA-256の形式と未知の列挙値を拒否することを確認する]
    #   処理: [
    #     1: 大文字や桁数違いのSHA-256を拒否する
    #     2: 未知の形式・スロット・商用可否を拒否する
    #     3: トークンの値のような形の認証環境変数名を拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_bad_sha256_and_unknown_enums(self) -> None:
        base = _valid_entry()
        bad_entries = (
            dataclasses.replace(base, sha256=_SHA_ABC.upper()),
            dataclasses.replace(base, sha256="abc"),
            dataclasses.replace(base, file_format="ckpt"),
            dataclasses.replace(base, slot="unknown_slot"),
            dataclasses.replace(base, commercial_use="maybe"),
            dataclasses.replace(base, auth_env="hf_abcdef123"),
        )
        for entry in bad_entries:
            with self.assertRaises(ValueError):
                validate_model_entry(entry)

    # {
    #   責務: [test_rejects_empty_license_and_revision: ライセンス名と版固定の空を拒否することを確認する]
    #   処理: [
    #     1: 空のライセンス名を拒否する
    #     2: 空白を含む版固定を拒否する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_empty_license_and_revision(self) -> None:
        base = _valid_entry()
        for entry in (
            dataclasses.replace(base, license_name="  "),
            dataclasses.replace(base, revision="v 1"),
        ):
            with self.assertRaises(ValueError):
                validate_model_entry(entry)


# {
#   責務: [AcquisitionPlanTests: 取得計画の保存先・一時ファイル・利用禁止の扱いを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class AcquisitionPlanTests(unittest.TestCase):
    # {
    #   責務: [test_plan_paths_are_deterministic: 保存先と一時ファイルが決定的に決まることを確認する]
    #   処理: [
    #     1: 見本の取得定義から計画を作る
    #     2: 最終保存先が models/checkpoints/<ファイル名> になることを確認する
    #     3: 一時ファイルが同じ場所の .part になることを確認する
    #     4: 認証環境変数名だけが計画に入ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_paths_are_deterministic(self) -> None:
        plan = build_acquisition_plan(_valid_entry())
        self.assertEqual(plan.relative_path, PurePosixPath("models/checkpoints/sd15.safetensors"))
        self.assertEqual(
            plan.temp_relative_path, PurePosixPath("models/checkpoints/sd15.safetensors.part")
        )
        self.assertEqual(plan.expected_sha256, _SHA_ABC)
        self.assertEqual(plan.auth_env, "HF_TOKEN")
        self.assertEqual(build_acquisition_plan(_valid_entry()), plan)

    # {
    #   責務: [test_prohibited_license_builds_no_plan: 利用を禁じるライセンスのモデルは計画を作らないことを確認する]
    #   処理: [
    #     1: license_usage を prohibited にした取得定義から計画を作ろうとする
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_prohibited_license_builds_no_plan(self) -> None:
        entry = dataclasses.replace(_valid_entry(), license_usage=USAGE_PROHIBITED)
        with self.assertRaises(ValueError):
            build_acquisition_plan(entry)


# {
#   責務: [InstallStateTests: 配置済みファイルのSHA-256から取得状態を判定することを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class InstallStateTests(unittest.TestCase):
    # {
    #   責務: [test_three_states: 未取得・取得済み・更新ありの三つを判定できることを確認する]
    #   処理: [
    #     1: 未配置なら未取得になることを確認する
    #     2: 同じSHA-256なら取得済みになることを確認する（大文字小文字は同じ扱い）
    #     3: 違うSHA-256なら更新ありになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_three_states(self) -> None:
        self.assertEqual(classify_install_state(None, _SHA_ABC), STATE_NOT_ACQUIRED)
        self.assertEqual(classify_install_state(_SHA_ABC, _SHA_ABC), STATE_ACQUIRED)
        self.assertEqual(classify_install_state(_SHA_ABC.upper(), _SHA_ABC), STATE_ACQUIRED)
        self.assertEqual(classify_install_state(_SHA_OTHER, _SHA_ABC), STATE_UPDATE_AVAILABLE)


# {
#   責務: [DigestTests: SHA-256の計算と期待値との照合を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class DigestTests(unittest.TestCase):
    # {
    #   責務: [test_compute_known_vector: 既知の入力でSHA-256が正しく計算されることを確認する]
    #   処理: [
    #     1: b"abc" のSHA-256を計算する
    #     2: 既知の値と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_compute_known_vector(self) -> None:
        self.assertEqual(compute_sha256_hex(b"abc"), _SHA_ABC)

    # {
    #   責務: [test_mismatch_raises: 期待値と一致しない取得物を DigestMismatchError にすることを確認する]
    #   処理: [
    #     1: 一致する場合は例外が出ないことを確認する
    #     2: 不一致の場合は DigestMismatchError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_mismatch_raises(self) -> None:
        check_sha256(_SHA_ABC, _SHA_ABC)
        with self.assertRaises(DigestMismatchError):
            check_sha256(compute_sha256_hex(b"tampered"), _SHA_ABC)


if __name__ == "__main__":
    unittest.main()
