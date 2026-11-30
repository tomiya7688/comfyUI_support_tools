from __future__ import annotations

import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.touka_enhancer_settings import ToukaEnhancerSettings
from scripts.backend.touka_run_plan import (
    build_enhancer_command,
    parse_preview_range,
    resolve_history_dir,
    validate_run_request,
)


# {
#   責務: [ToukaRunPlanTests: 東華エンハンサーの実行条件検証とコマンド組立を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaRunPlanTests(unittest.TestCase):
    # {
    #   責務: [_ok_settings: 検証を通る基本の設定値を作る]
    #   処理: [入力と出力を指定し、他は既定値のままの設定値を返す]
    #   引数: [self: テストcase]
    #   戻り値: [ToukaEnhancerSettings: 基本の設定値]
    # }
    def _ok_settings(self) -> ToukaEnhancerSettings:
        return ToukaEnhancerSettings(input_path="in.png", output_path="out.png")

    # {
    #   責務: [_validate: 基本条件の存在フラグを指定して検証する]
    #   処理: [全フラグを既定値で渡し、validate_run_requestの結果を返す]
    #   引数: [self: テストcase, settings: 検証する設定値, source_exists: 入力の存在, source_is_dir: 入力がフォルダか]
    #   戻り値: [str | None: 検証結果]
    # }
    def _validate(self, settings, source_exists=True, source_is_dir=False) -> str | None:
        return validate_run_request(
            settings,
            source_exists=source_exists,
            source_is_dir=source_is_dir,
            reference_is_dir=True,
            surface_reference_is_dir=True,
        )

    # {
    #   責務: [test_valid_request_passes: 正しい設定では問題が返らないことを検証する]
    #   処理: [基本の設定値を検証しNoneになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_valid_request_passes(self):
        self.assertIsNone(self._validate(self._ok_settings()))

    # {
    #   責務: [test_missing_input_is_reported_first: 入力がない場合に最初の問題として報告することを検証する]
    #   処理: [入力の存在をFalseにし、入力が見つからないメッセージになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_input_is_reported_first(self):
        settings = ToukaEnhancerSettings(input_path="", output_path="")
        self.assertEqual(
            self._validate(settings, source_exists=False),
            f"入力が見つかりません: {Path('')}",
        )

    # {
    #   責務: [test_empty_output_is_rejected: 出力先が空の場合に拒否することを検証する]
    #   処理: [出力先を空白にして検証し、出力先の指定を求めるメッセージになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_output_is_rejected(self):
        settings = ToukaEnhancerSettings(input_path="in.png", output_path="  ")
        self.assertEqual(self._validate(settings), "出力先を指定してください")

    # {
    #   責務: [test_preview_values_must_be_numbers_and_non_negative: プレビュー値の数値と非負を検証する]
    #   処理: [数値でない値と負数で、それぞれ対応するメッセージになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preview_values_must_be_numbers_and_non_negative(self):
        not_number = ToukaEnhancerSettings(
            input_path="in.png", output_path="o", preview_seconds="x"
        )
        self.assertEqual(
            self._validate(not_number), "開始秒・プレビュー秒には数値を入力してください"
        )
        negative = ToukaEnhancerSettings(
            input_path="in.png", output_path="o", preview_start_seconds="-1"
        )
        self.assertEqual(self._validate(negative), "開始秒・プレビュー秒は0以上で指定してください")

    # {
    #   責務: [test_all_profile_needs_folder_output: 候補全生成でファイル出力先を拒否することを検証する]
    #   処理: [profileをallにし、拡張子つきの出力先で検証する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_all_profile_needs_folder_output(self):
        settings = ToukaEnhancerSettings(input_path="in.png", output_path="o.png", profile="all")
        self.assertEqual(
            self._validate(settings), "候補全生成（all）の出力先はフォルダを指定してください"
        )

    # {
    #   責務: [test_video_folder_input_needs_folder_output: 動画フォルダ入力でファイル出力先を拒否することを検証する]
    #   処理: [mode=video、入力フォルダ、拡張子つき出力先で検証する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_video_folder_input_needs_folder_output(self):
        settings = ToukaEnhancerSettings(input_path="d", output_path="o.mp4", mode="video")
        self.assertEqual(
            self._validate(settings, source_is_dir=True),
            "入力がフォルダの場合、出力先もフォルダを指定してください",
        )

    # {
    #   責務: [test_reference_folders_must_exist: 参考画像欄が存在しないフォルダの場合に拒否することを検証する]
    #   処理: [参考画像パスを指定し、フォルダでない扱いで検証して対応するメッセージになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_reference_folders_must_exist(self):
        settings = ToukaEnhancerSettings(input_path="in.png", output_path="o", reference_path="r")
        self.assertEqual(
            validate_run_request(
                settings,
                source_exists=True,
                source_is_dir=False,
                reference_is_dir=False,
                surface_reference_is_dir=True,
            ),
            "強調対象参考画像フォルダが見つかりません: r",
        )

    # {
    #   責務: [test_parse_preview_range_uses_zero_for_blank: 空欄を0として数値化することを検証する]
    #   処理: [空欄の設定値を読み、(0.0, 0.0)になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_preview_range_uses_zero_for_blank(self):
        settings = ToukaEnhancerSettings(preview_start_seconds=" ", preview_seconds="")
        self.assertEqual(parse_preview_range(settings), (0.0, 0.0))

    # {
    #   責務: [test_build_command_contains_required_options: 必須オプションが従来の順序で並ぶことを検証する]
    #   処理: [基本の設定値からコマンドを組み、先頭と入出力の並びを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_command_contains_required_options(self):
        command = build_enhancer_command(self._ok_settings(), "/bin/touka", 0.0, 5.0)
        self.assertEqual(command[0], "/bin/touka")
        self.assertEqual(
            command[1:],
            [
                "--mode",
                "image",
                "--profile",
                "balanced",
                "--object-preset",
                "generic",
                "--surface-preset",
                "auto",
                "--preview-start-seconds",
                "0.0",
                "--preview-seconds",
                "5.0",
                "--input",
                "in.png",
                "--output",
                "out.png",
            ],
        )

    # {
    #   責務: [test_build_command_adds_optional_options: 入力欄が空でない時だけ任意オプションを追加することを検証する]
    #   処理: [ROI・参考画像・ノイズ除去を指定し、対応するオプションが末尾に付くことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_command_adds_optional_options(self):
        settings = ToukaEnhancerSettings(
            input_path="in.png",
            output_path="out.png",
            roi=" 1,2,3,4 ",
            reference_path="ref",
            surface_reference_path="sref",
            denoise_references=True,
            object_preset="ブラジャー",
            surface_preset="Tシャツ",
        )
        command = build_enhancer_command(settings, "t", 1.0, 2.0)
        self.assertIn("--object-preset", command)
        self.assertEqual(command[command.index("--object-preset") + 1], "bra")
        self.assertEqual(command[command.index("--surface-preset") + 1], "t_shirt")
        self.assertEqual(command[command.index("--roi") + 1], "1,2,3,4")
        self.assertEqual(command[command.index("--reference-dir") + 1], "ref")
        self.assertEqual(command[command.index("--surface-reference-dir") + 1], "sref")
        self.assertEqual(command[-1], "--denoise-reference")

    # {
    #   責務: [test_history_dir_prefers_evaluation_path: 評価用パスを優先し、空なら出力先配下を使うことを検証する]
    #   処理: [評価用パスありと空の場合で保存先を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_history_dir_prefers_evaluation_path(self):
        explicit = ToukaEnhancerSettings(output_path="o", evaluation_path=" hist ")
        self.assertEqual(resolve_history_dir(explicit), "hist")
        default = ToukaEnhancerSettings(output_path="o")
        self.assertEqual(resolve_history_dir(default), str(Path("o") / "evaluation_history"))


if __name__ == "__main__":
    unittest.main()
