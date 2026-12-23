"""Route local-media IO to its worker implementation."""
from comfyui_support_tools.applications.main_gui.data.processing.media_io import MediaIO


# {
# 責務: [ ローカルメディアIOを担当workerへ振り分けるCommanderです ]
# フィールド: [ _io: 転送先のMediaIO ]
# 処理: [ 1: MediaIOを保持する, 2: 各操作をMediaIOへ委譲する ]
# }
class MediaDataCommander:
    # {
    # 責務: [ MediaIOを受け取り保持する ]
    # 処理: [ 1: ioを_ioへ保存する ]
    # 引数: [ io: 転送先のMediaIO ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, io: MediaIO):
        self._io = io

    # {
    # 責務: [ フォルダのメディア走査を依頼する ]
    # 処理: [ 1: folderとcollectionをMediaIOのscanへ渡す, 2: 結果を返す ]
    # 引数: [ folder: 走査するフォルダ, collection: 分類名 ]
    # 戻り値: [ MediaIO.scanの戻り値 ]
    # }
    def scan(self, folder, collection):
        return self._io.scan(folder, collection)

    # {
    # 責務: [ サムネイル生成を依頼する ]
    # 処理: [ 1: tokenとitemsをMediaIOのthumbnailsへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, items: 対象メディア一覧 ]
    # 戻り値: [ MediaIO.thumbnailsの戻り値 ]
    # }
    def thumbnails(self, token, items):
        return self._io.thumbnails(token, items)

    # {
    # 責務: [ プレビュー生成を依頼する ]
    # 処理: [ 1: 引数をMediaIOのpreviewへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, item: 対象メディア, fraction: 動画の位置（0から1） ]
    # 戻り値: [ MediaIO.previewの戻り値 ]
    # }
    def preview(self, token, item, fraction):
        return self._io.preview(token, item, fraction)

    # {
    # 責務: [ MediaIOの結果を取り出す ]
    # 処理: [ 1: MediaIOのpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ MediaIO.pollの戻り値 ]
    # }
    def poll(self):
        return self._io.poll()

    # {
    # 責務: [ MediaIOを終了する ]
    # 処理: [ 1: MediaIOのcloseを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        self._io.close()
