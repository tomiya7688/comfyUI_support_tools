from __future__ import annotations

from io import BytesIO
from pathlib import Path

from ..context import _load_pillow_image


# {
# 責務: [ ImageFailureInspector: 画像のデコード不能と極端な単色化を保守的に検出する ]
# フィールド: [ minimum_variance: 単色とみなす色分散の下限 ]
# 処理: [ 1: 画像をRGBで読み込む, 2: 縮小して画素を取り出す, 3: チャンネルごとの分散を平均する, 4: 下限未満なら失敗情報を返す ]
# }
class ImageFailureInspector:
    """画像のデコード不能・極端な単色化を保守的に検出する。"""

    # {
    # 責務: [ __init__: 単色判定の色分散下限を設定する ]
    # 処理: [ 1: 下限値を実数にし0以上に収める, 2: 下限値を保存する ]
    # 引数: [ minimum_variance: 色分散の下限 ]
    # 戻り値: []
    # }
    def __init__(self, minimum_variance=8.0):
        self.minimum_variance = max(0.0, float(minimum_variance))

    # {
    # 責務: [ inspect: 画像バイト列を検査し、失敗があれば理由を返す ]
    # 処理: [ 1: Pillowで画像を開きRGBへ変換する, 2: デコード失敗なら理由を返す, 3: 256ピクセル以内に縮小する, 4: 画素が無ければ空画像として返す, 5: チャンネル分散を求め下限と比べる, 6: 問題が無ければNoneを返す ]
    # 引数: [ image_bytes: 画像のバイト列 ]
    # 戻り値: [ failure: reasonとdetailを持つ辞書、問題が無ければNone ]
    # }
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

    # {
    # 責務: [ _variance: 数値列の分散を求める ]
    # 処理: [ 1: 平均を求める, 2: 各値の平均との差の二乗を平均する ]
    # 引数: [ values: 数値の列 ]
    # 戻り値: [ variance: 分散 ]
    # }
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
