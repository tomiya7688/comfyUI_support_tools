"""WD（Waifu Diffusion）タガーをONNX Runtimeで動かし、一般タグを返す。モデルと語彙はユーザーが指定したローカルのフォルダから読む。"""

from __future__ import annotations

import csv
from pathlib import Path

WD_INPUT_SIZE = 448
DEFAULT_THRESHOLD = 0.35
GENERAL_CATEGORY = 0


# {
#   責務: [WdTagger: WDタガーのモデルを読み込み、画像から一般タグを求める]
#   フィールド: [session: ONNX Runtimeの推論セッション, input_name: 入力の名前, tags: （名前, カテゴリ）の列, threshold: 採用する最低確率]
#   副作用: [生成時にモデルと語彙を読み込む。重みはリポジトリに含めない]
#   エラー: [ImportError: onnxruntime・numpy・Pillowが入っていない場合]
# }
class WdTagger:
    # {
    #   責務: [__init__: モデルと語彙のフォルダから推論の準備をする]
    #   処理: [1: 語彙のCSVを読む, 2: ONNXモデルの推論セッションを作る, 3: 入力の名前を保持する]
    #   引数: [model_dir: model.onnx と selected_tags.csv があるフォルダ, threshold: 採用する最低確率]
    #   戻り値: []
    # }
    def __init__(self, model_dir: Path, threshold: float = DEFAULT_THRESHOLD) -> None:
        import onnxruntime as ort

        self.threshold = threshold
        self.tags = _load_tags(model_dir / "selected_tags.csv")
        self.session = ort.InferenceSession(
            str(model_dir / "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name

    # {
    #   責務: [general_tags: 1枚の画像について、閾値以上の一般タグを確率の高い順に返す]
    #   処理: [1: 画像を前処理する, 2: 推論する, 3: 一般カテゴリで閾値以上のものを並べる]
    #   引数: [path: 画像のパス]
    #   戻り値: [list[str]: タグ名の列（確率の高い順）]
    # }
    def general_tags(self, path: Path) -> list[str]:
        probs = self.session.run(None, {self.input_name: _preprocess(path)})[0][0]
        scored = [
            (float(probability), name)
            for probability, (name, category) in zip(probs, self.tags, strict=True)
            if category == GENERAL_CATEGORY and probability >= self.threshold
        ]
        return [name for _, name in sorted(scored, reverse=True)]


# {
#   責務: [_load_tags: WDの語彙CSVを読み、（タグ名, カテゴリ）の列にする]
#   処理: [1: CSVの各行からname・categoryを取り出す, 2: カテゴリを整数にする]
#   引数: [path: selected_tags.csvのパス]
#   戻り値: [list[tuple[str, int]]: （タグ名, カテゴリ）の列]
# }
def _load_tags(path: Path) -> list[tuple[str, int]]:
    with path.open(encoding="utf-8") as handle:
        return [(row["name"], int(row["category"])) for row in csv.DictReader(handle)]


# {
#   責務: [_preprocess: 画像をWDの入力（白背景の正方形、448px、BGR、0〜255）にする]
#   処理: [1: RGBAを白背景でRGBにする, 2: 正方形に白で余白を足す, 3: 448pxに縮小する, 4: BGRの配列にする]
#   引数: [path: 画像のパス]
#   戻り値: [np.ndarray: (1, 448, 448, 3) のfloat32]
# }
def _preprocess(path: Path):
    import numpy as np
    from PIL import Image

    with Image.open(path) as opened:
        image = opened.convert("RGBA")
    base = Image.new("RGBA", image.size, (255, 255, 255, 255))
    base.alpha_composite(image)
    rgb = base.convert("RGB")
    side = max(rgb.size)
    square = Image.new("RGB", (side, side), (255, 255, 255))
    square.paste(rgb, ((side - rgb.width) // 2, (side - rgb.height) // 2))
    resized = square.resize((WD_INPUT_SIZE, WD_INPUT_SIZE), Image.Resampling.BICUBIC)
    bgr = np.asarray(resized, dtype=np.float32)[:, :, ::-1]
    return np.expand_dims(bgr, 0).copy()
