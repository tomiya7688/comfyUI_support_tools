"""Transport media IO requests/results without interpreting their contents."""
from comfyui_support_tools.applications.main_gui.data.commander.media_commander import MediaDataCommander


# {
# 責務: [ メディアIOの要求と結果を、内容を解釈せず転送するMessengerです ]
# フィールド: [ _target: 転送先のMediaDataCommander ]
# 処理: [ 1: 転送先を保持する, 2: 各操作をCommanderへ転送する ]
# }
class MediaDataMessenger:
    # {
    # 責務: [ 転送先Commanderを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のMediaDataCommander ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: MediaDataCommander):
        self._target = target

    # {
    # 責務: [ フォルダ走査要求を転送する ]
    # 処理: [ 1: folderとcollectionをCommanderのscanへ渡す, 2: 結果を返す ]
    # 引数: [ folder: 走査するフォルダ, collection: 分類名 ]
    # 戻り値: [ Commander.scanの戻り値 ]
    # }
    def scan(self, folder, collection):
        return self._target.scan(folder, collection)

    # {
    # 責務: [ サムネイル要求を転送する ]
    # 処理: [ 1: tokenとitemsをCommanderのthumbnailsへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, items: 対象メディア一覧 ]
    # 戻り値: [ Commander.thumbnailsの戻り値 ]
    # }
    def thumbnails(self, token, items):
        return self._target.thumbnails(token, items)

    # {
    # 責務: [ プレビュー要求を転送する ]
    # 処理: [ 1: 引数をCommanderのpreviewへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, item: 対象メディア, fraction: 動画の位置（0から1） ]
    # 戻り値: [ Commander.previewの戻り値 ]
    # }
    def preview(self, token, item, fraction):
        return self._target.preview(token, item, fraction)

    # {
    # 責務: [ 結果の取り出し要求を転送する ]
    # 処理: [ 1: Commanderのpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.pollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: Commanderのcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.closeの戻り値 ]
    # }
    def close(self):
        return self._target.close()
