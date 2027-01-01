"""Forward media requests over the explicit UPD boundary."""
from comfyui_support_tools.applications.main_gui.process.messenger.media_messenger import MediaProcessMessenger


# {
# 責務: [ メディアの要求を、内容を解釈せずMediaProcessMessengerへ転送するMessengerです ]
# フィールド: [ _target: 転送先のMediaProcessMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送先へそのまま渡す ]
# }
class MediaUiMessenger:
    # {
    # 責務: [ 転送先のMediaProcessMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のMediaProcessMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: MediaProcessMessenger):
        self._target = target

    # {
    # 責務: [ フォルダの読込要求を転送する ]
    # 処理: [ 1: folderとcollectionを転送先のloadへ渡す, 2: 結果を返す ]
    # 引数: [ folder: 読込フォルダ, collection: 分類名 ]
    # 戻り値: [ 転送先のloadの戻り値 ]
    # }
    def load(self, folder, collection):
        return self._target.load(folder, collection)

    # {
    # 責務: [ イベントの取り出し要求を転送する ]
    # 処理: [ 1: 転送先のpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のpollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 表示中の項目と概要の取得要求を転送する ]
    # 処理: [ 1: 転送先のviewを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のviewの戻り値 ]
    # }
    def view(self):
        return self._target.view()

    # {
    # 責務: [ 検索条件の設定要求を転送する ]
    # 処理: [ 1: 条件を転送先のqueryへ渡す, 2: 結果を返す ]
    # 引数: [ section: 分類, text: 検索文字列, sort: 並び順, descending: 降順かどうか ]
    # 戻り値: [ 転送先のqueryの戻り値 ]
    # }
    def query(self, section, text, sort, descending):
        return self._target.query(section, text, sort, descending)

    # {
    # 責務: [ ページ移動要求を転送する ]
    # 処理: [ 1: deltaを転送先のmove_pageへ渡す, 2: 結果を返す ]
    # 引数: [ delta: ページの移動量 ]
    # 戻り値: [ 転送先のmove_pageの戻り値 ]
    # }
    def move_page(self, delta):
        return self._target.move_page(delta)

    # {
    # 責務: [ 項目の選択要求を転送する ]
    # 処理: [ 1: itemsを転送先のselectへ渡す, 2: 結果を返す ]
    # 引数: [ items: 選択された項目の列 ]
    # 戻り値: [ 転送先のselectの戻り値 ]
    # }
    def select(self, keys):
        return self._target.select(keys)

    # {
    # 責務: [ 現在の選択の取得要求を転送する ]
    # 処理: [ 1: 転送先のselectionを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のselectionの戻り値 ]
    # }
    def selection(self):
        return self._target.selection()

    # {
    # 責務: [ お気に入り切替え要求を転送する ]
    # 処理: [ 1: 転送先のtoggle_favoritesを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のtoggle_favoritesの戻り値 ]
    # }
    def toggle_favorites(self):
        return self._target.toggle_favorites()

    # {
    # 責務: [ サムネイル要求を転送する ]
    # 処理: [ 1: token・enabledを転送先のthumbnailsへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, enabled: サムネイルを生成するか ]
    # 戻り値: [ 転送先のthumbnailsの戻り値 ]
    # }
    def thumbnails(self, token, enabled=True):
        return self._target.thumbnails(token, enabled)

    # {
    # 責務: [ プレビュー要求を転送する ]
    # 処理: [ 1: token・fractionを転送先のpreviewへ渡す, 2: 結果を返す ]
    # 引数: [ token: 要求識別子, fraction: 動画の位置（0から1） ]
    # 戻り値: [ 転送先のpreviewの戻り値 ]
    # }
    def preview(self, token, fraction):
        return self._target.preview(token, fraction)

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: 転送先のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcloseの戻り値 ]
    # }
    def close(self):
        return self._target.close()
