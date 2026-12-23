"""Transport media IO requests/results without interpreting their contents."""
from comfyui_support_tools.applications.main_gui.data.messenger.media_messenger import MediaDataMessenger


# {
# 責務: [ メディアIOの要求と結果を、内容を解釈せずData層へ転送するMessengerです ]
# フィールド: [ _target: 転送先のMediaDataMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送する ]
# }
class MediaDataRequests:
    # {
    # 責務: [ 転送先のMediaDataMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のMediaDataMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: MediaDataMessenger):
        self._target = target

    # {
    # 責務: [ フォルダ走査要求を転送する ]
    # 処理: [ 1: folderとcollectionを転送先のscanへ渡す, 2: 結果を返す ]
    # 引数: [ folder: 走査するフォルダ, collection: 分類名 ]
    # 戻り値: [ 転送先のscanの戻り値 ]
    # }
    def scan(self, folder, collection):
        return self._target.scan(folder, collection)

    # {
    # 責務: [ サムネイル要求を転送する ]
    # 処理: [ 1: tokenとitemsを転送先のthumbnailsへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, items: 対象メディア一覧 ]
    # 戻り値: [ 転送先のthumbnailsの戻り値 ]
    # }
    def thumbnails(self, token, items):
        return self._target.thumbnails(token, items)

    # {
    # 責務: [ プレビュー要求を転送する ]
    # 処理: [ 1: 引数を転送先のpreviewへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, item: 対象メディア, fraction: 動画の位置（0から1） ]
    # 戻り値: [ 転送先のpreviewの戻り値 ]
    # }
    def preview(self, token, item, fraction):
        return self._target.preview(token, item, fraction)

    # {
    # 責務: [ 結果の取り出し要求を転送する ]
    # 処理: [ 1: 転送先のpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のpollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: 転送先のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcloseの戻り値 ]
    # }
    def close(self):
        return self._target.close()
