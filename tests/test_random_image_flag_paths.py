"""Random Imageの補正・モザイク・隔離の有効時の経路を検証する。"""

from __future__ import annotations

import base64
import io
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from scripts.backend.embedded_random_image import EmbeddedRandomImage
from scripts.backend.image_failure_inspector import ImageFailureInspector, failure_output_dir


# {
#   責務: [RandomImageFlagPathTests: 既定で無効な補正・モザイク・隔離が有効な時に動くことを検証する]
#   フィールド: [なし: 各testで生成器と外部呼び出しの代役を作る]
# }
class RandomImageFlagPathTests(unittest.TestCase):
    # {
    #   責務: [_png: 指定色の単色PNGのbytesを作る]
    #   処理: [64x64の画像をPNGとしてメモリへ保存する]
    #   引数: [self: テストcase, color: RGB色]
    #   戻り値: [bytes: PNG画像]
    # }
    def _png(self, color):
        buffer = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buffer, format="PNG")
        return buffer.getvalue()

    # {
    #   責務: [test_prompt_correction_uses_ollama_when_enabled: 補正が有効な時だけOllamaの補正結果を使うことを検証する]
    #   処理: [無効時は元のプロンプトのままで、有効時はOllamaCorrectorの戻り値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_prompt_correction_uses_ollama_when_enabled(self):
        generator = EmbeddedRandomImage()
        # ログは標準出力へ流さず捕まえる（Windows CI の cp1252 で文字化け例外になるため）
        generator._log = Mock()
        generator.enable_prompt_correction = False
        self.assertEqual(generator._correct_prompt("a cat"), "a cat")

        generator.enable_prompt_correction = True
        generator.ollama_api_url = "http://127.0.0.1:11434"
        generator.ollama_model = "m"
        corrector = Mock()
        corrector.correct.return_value = "a corrected cat"
        with patch(
            "scripts.backend.embedded_random_image.OllamaPromptCorrector", return_value=corrector
        ):
            self.assertEqual(generator._correct_prompt("a cat"), "a corrected cat")
        corrector.correct.assert_called_once()

    # {
    #   責務: [test_mosaic_posts_to_censor_endpoint_when_supported: モザイクが対応backendでcensorへ送られ、結果画像を返すことを検証する]
    #   処理: [capabilityを対応にし、requests.postを差し替えて返却画像とURLを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_mosaic_posts_to_censor_endpoint_when_supported(self):
        generator = EmbeddedRandomImage()
        # ログは標準出力へ流さず捕まえる（Windows CI の cp1252 で文字化け例外になるため）
        generator._log = Mock()
        generator.enable_nsfw_mosaic = True
        generator.api_url = "http://127.0.0.1:7860/sdapi/v1/txt2img"
        backend = Mock()
        backend.capabilities.supports.return_value = True
        response = Mock()
        response.json.return_value = {"image": base64.b64encode(b"censored").decode("ascii")}
        with patch(
            "scripts.backend.embedded_random_image.requests.post", return_value=response
        ) as post:
            result = generator._apply_nsfw_mosaic(b"original", backend)
        self.assertEqual(result, b"censored")
        self.assertEqual(post.call_args.args[0], "http://127.0.0.1:7860/nudenet/censor")

    # {
    #   責務: [test_mosaic_keeps_original_when_unsupported: 非対応backendではAPIを呼ばず元画像を返すことを検証する]
    #   処理: [capabilityを非対応にしてrequests.postが呼ばれないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_mosaic_keeps_original_when_unsupported(self):
        generator = EmbeddedRandomImage()
        # ログは標準出力へ流さず捕まえる（Windows CI の cp1252 で文字化け例外になるため）
        generator._log = Mock()
        generator.enable_nsfw_mosaic = True
        backend = Mock()
        backend.capabilities.supports.return_value = False
        with patch("scripts.backend.embedded_random_image.requests.post") as post:
            self.assertEqual(generator._apply_nsfw_mosaic(b"original", backend), b"original")
        post.assert_not_called()

    # {
    #   責務: [test_failure_isolation_flags_uniform_image: 極端な単色画像を隔離対象として検出することを検証する]
    #   処理: [単色PNGは低分散の理由を返し、模様のある画像はNoneになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_failure_isolation_flags_uniform_image(self):
        inspector = ImageFailureInspector(8.0)
        failure = inspector.inspect(self._png((10, 10, 10)))
        self.assertEqual(failure["reason"], "extremely_low_color_variance")
        buffer = io.BytesIO()
        Image.effect_noise((64, 64), 60).convert("RGB").save(buffer, format="PNG")
        self.assertIsNone(inspector.inspect(buffer.getvalue()))

    # {
    #   責務: [test_failure_output_dir_routes_isolated_images: 隔離された画像だけが_image_failureへ保存されることを検証する]
    #   処理: [失敗なしでは元のフォルダ、失敗ありでは_image_failure配下になることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_failure_output_dir_routes_isolated_images(self):
        base = "out"
        self.assertEqual(failure_output_dir(base, None), Path(base))
        self.assertEqual(
            failure_output_dir(base, {"reason": "extremely_low_color_variance"}),
            Path(base) / "_image_failure",
        )


if __name__ == "__main__":
    unittest.main()
