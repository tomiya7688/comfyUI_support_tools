from __future__ import annotations

from io import BytesIO
from pathlib import Path

from ..context import _load_pillow_image


class ImageFailureInspector:
    """画像のデコード不能・極端な単色化を保守的に検出する。"""

    def __init__(self, minimum_variance=8.0):
        self.minimum_variance = max(0.0, float(minimum_variance))

    def inspect(self, image_bytes):
        try:
            image_module = _load_pillow_image()
            with image_module.open(BytesIO(image_bytes)) as source:
                image = source.convert("RGB")
        except Exception as error:
            return {"reason": "image_decode_error", "detail": str(error)}
        image.thumbnail((256, 256))
        pixels = list(image.getdata())
        if not pixels:
            return {"reason": "empty_image", "detail": "decoded image has no pixels"}
        channels = tuple(zip(*pixels))
        variance = sum(self._variance(channel) for channel in channels) / len(channels)
        if variance < self.minimum_variance:
            return {
                "reason": "extremely_low_color_variance",
                "detail": f"color variance {variance:.3f} is below {self.minimum_variance:.3f}",
                "color_variance": round(variance, 4),
            }
        return None

    @staticmethod
    def _variance(values):
        average = sum(values) / len(values)
        return sum((value - average) ** 2 for value in values) / len(values)


# {
#   責務: [failure_output_dir: 隔離判定の結果から画像の保存先フォルダを決める]
#   処理: [1: 失敗がなければ指定フォルダをそのまま返す, 2: 失敗があれば配下の_image_failureを返す]
#   引数: [output_dir: 通常の保存先フォルダ, failure: 隔離判定の結果（問題なしはNone）]
#   戻り値: [Path: 画像を保存するフォルダ]
# }
def failure_output_dir(output_dir, failure) -> Path:
    base = Path(output_dir)
    return base / "_image_failure" if failure else base
