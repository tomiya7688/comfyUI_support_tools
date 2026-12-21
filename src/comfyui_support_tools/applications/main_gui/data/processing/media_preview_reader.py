"""Local Pillow/OpenCV previews with a versioned, byte-bounded LRU cache."""
from collections import OrderedDict
from io import BytesIO
import math
from pathlib import Path

from PIL import Image, ImageOps
from comfyui_support_tools.shared.contracts.media_item import MediaItem
from comfyui_support_tools.shared.contracts.media_preview import MediaPreview

MAX_PIXELS = 40_000_000


# {
# 責務: [ ワーカー内でPillow/OpenCVのプレビューを作り、バイト上限付きLRUキャッシュで保持する ]
# フィールド: [ cache: キー別のプレビュー結果（OrderedDict）, max_entries: キャッシュ最大件数, max_bytes: キャッシュ最大バイト数, cache_bytes: 現在のキャッシュ合計バイト数 ]
# 処理: [ 1: 画像・動画からプレビューPNGを作る, 2: キャッシュを更新し上限を超えた分を古い順に捨てる, 3: 失敗は例外ではなくエラー付きの結果として返す ]
# }
class MediaPreviewReader:
    """Used only by the decoder worker; GUI images are created by UI Processing."""
    # {
    # 責務: [ キャッシュの件数・バイト上限を設定して初期化する ]
    # 処理: [ 1: 空のキャッシュを作る, 2: 件数上限とバイト上限を保存する ]
    # 引数: [ max_entries: キャッシュ最大件数, max_bytes: キャッシュ最大バイト数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, max_entries: int = 128, max_bytes: int = 16 * 1024 * 1024):
        self.cache = OrderedDict()
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.cache_bytes = 0

    # {
    # 責務: [ 指定メディアのプレビューPNGを返す ]
    # 処理: [ 1: 条件とファイルの状態を検証する, 2: キャッシュがあれば返す, 3: 画像・動画からPNGを作り、キャッシュへ登録する, 4: 失敗時はエラー付きの結果を返す ]
    # 引数: [ item: 対象メディア, edge: 最大辺（128または480）, fraction: 動画の位置（0から1） ]
    # 戻り値: [ MediaPreview: PNGまたはエラー ]
    # }
    def read(self, item: MediaItem, edge: int, fraction: float = 0.0) -> MediaPreview:
        if edge not in (128, 480) or not math.isfinite(fraction) or not 0 <= fraction <= 1:
            return MediaPreview(item.id, error="プレビュー条件が不正です")
        try:
            path = Path(item.path)
            if not path.is_file() or path.is_symlink():
                raise ValueError("ファイルがありません / リンクはプレビューしません")
            stat = path.stat()
            key = (item.id, stat.st_size, stat.st_mtime_ns, edge, round(fraction, 3))
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            if item.kind == "image":
                with Image.open(path) as source:
                    width, height = source.size
                    if width * height > MAX_PIXELS:
                        raise ValueError("画像が大きすぎるためプレビューを省略しました")
                    orientation = source.getexif().get(274, 1)
                    source.thumbnail((edge, edge))
                    image = ImageOps.exif_transpose(source).convert("RGB")
                    if orientation in (5, 6, 7, 8):
                        width, height = height, width
                duration = 0.0
            else:
                image, width, height, duration = self._video(item.path, fraction)
                image.thumbnail((edge, edge))
            output = BytesIO()
            image.save(output, format="PNG")
            result = MediaPreview(item.id, output.getvalue(), width, height, duration)
            self.cache[key] = result
            self.cache_bytes += len(result.png)
            while self.cache and (len(self.cache) > self.max_entries or self.cache_bytes > self.max_bytes):
                self.cache_bytes -= len(self.cache.popitem(last=False)[1].png)
            return result
        except Exception as exc:
            # Broken files/codecs stay visible in the browser; errors are data,
            # not uncaught callbacks. Never execute a CLI/player to recover.
            return MediaPreview(item.id, error=f"プレビュー不可: {type(exc).__name__}: {exc}")

    # {
    # 責務: [ OpenCVで動画の指定位置のフレームを取り出しPIL画像にする ]
    # 処理: [ 1: 動画を開く, 2: 長さと指定位置のフレームを決める, 3: フレームを読んでRGB画像にする, 4: 必ずVideoCaptureを解放する ]
    # 引数: [ path: 動画ファイルのパス, fraction: 動画の位置（0から1） ]
    # 戻り値: [ タプル: (画像, 幅, 高さ, 再生時間秒) ]
    # }
    @staticmethod
    def _video(path: str, fraction: float):
        import cv2

        capture = cv2.VideoCapture(path)
        try:
            if not capture.isOpened():
                raise ValueError("動画を開けません（形式・コーデックを確認してください）")
            width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
            height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
            if width * height > MAX_PIXELS:
                raise ValueError("動画フレームが大きすぎるため省略しました")
            fps = capture.get(cv2.CAP_PROP_FPS)
            frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
            if not math.isfinite(frames) or frames < 0:
                frames = 0
            duration = frames / fps if math.isfinite(fps) and fps > 0 else 0.0
            if fraction and frames > 1:
                if not capture.set(cv2.CAP_PROP_POS_FRAMES, int((frames - 1) * fraction)):
                    raise ValueError("この動画は指定位置のプレビューに対応していません")
            ok, frame = capture.read()
            if not ok:
                raise ValueError("動画フレームを読み取れません")
            height, width = frame.shape[:2]
            if width * height > MAX_PIXELS:
                raise ValueError("動画フレームが大きすぎるため省略しました")
            return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), width, height, duration
        finally:
            capture.release()
