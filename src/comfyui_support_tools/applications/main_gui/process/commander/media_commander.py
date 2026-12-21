"""Coordinate query state and asynchronous Data requests; no filesystem/Tk work."""
from comfyui_support_tools.applications.main_gui.process.messenger.media_data_messenger import MediaDataRequests
from comfyui_support_tools.applications.main_gui.process.processing.media_session import MediaSession


# {
# 責務: [ メディア検索の状態と非同期のData依頼を調整するCommanderです（ファイル操作やTk処理は行わない） ]
# フィールド: [ _state: 検索セッション状態（MediaSession）, _data: メディアのData依頼先（MediaDataRequests） ]
# 処理: [ 1: 読込依頼を出し、要求識別子を状態へ登録する, 2: Data層の結果を状態へ反映する, 3: 表示・絞り込み・選択を状態へ委譲する ]
# }
class MediaCommander:
    # {
    # 責務: [ 検索状態とData依頼先を受け取り保持する ]
    # 処理: [ 1: stateを_stateへ保存する, 2: dataを_dataへ保存する ]
    # 引数: [ state: 検索セッション状態, data: メディアのData依頼先 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, state: MediaSession, data: MediaDataRequests):
        self._state = state
        self._data = data

    # {
    # 責務: [ フォルダの読込を依頼し、その要求識別子で状態を開始する ]
    # 処理: [ 1: Data層のscanでtokenを得る, 2: 状態へtokenを渡して読込を開始する ]
    # 引数: [ folder: 読込フォルダ, collection: 分類名 ]
    # 戻り値: [ なし ]
    # }
    def load(self, folder, collection):
        token = self._data.scan(folder, collection)
        self._state.begin(token)

    # {
    # 責務: [ Data層のイベントを取り出し、状態へ反映する ]
    # 処理: [ 1: Data層のpollでイベントを取る, 2: 状態のacceptで変化の有無を得る ]
    # 引数: [ なし ]
    # 戻り値: [ tuple: (変化の有無, イベント一覧) ]
    # }
    def poll(self):
        events = self._data.poll()
        changed = self._state.accept(events)
        return changed, events

    # {
    # 責務: [ 表示中のページの項目と概要を得る ]
    # 処理: [ 1: 状態からページ内の項目を取る, 2: 状態から概要を取る ]
    # 引数: [ なし ]
    # 戻り値: [ tuple: (項目一覧, 概要) ]
    # }
    def view(self):
        items = self._state.page_items()
        return items, self._state.summary()

    # {
    # 責務: [ 検索条件（分類・文字列・並び順・降順）を状態へ設定する ]
    # 処理: [ 1: 条件を状態のqueryへ渡す ]
    # 引数: [ section: 分類, text: 検索文字列, sort: 並び順, descending: 降順かどうか ]
    # 戻り値: [ なし ]
    # }
    def query(self, section, text, sort, descending):
        self._state.query(section, text, sort, descending)

    # {
    # 責務: [ 表示ページを前後へ移動する ]
    # 処理: [ 1: 移動量を状態のmove_pageへ渡す ]
    # 引数: [ delta: ページの移動量 ]
    # 戻り値: [ なし ]
    # }
    def move_page(self, delta):
        self._state.move_page(delta)

    # {
    # 責務: [ キーで指定された項目を選択状態にする ]
    # 処理: [ 1: キーを状態のselectへ渡す, 2: 結果を返す ]
    # 引数: [ keys: 選択する項目のキー ]
    # 戻り値: [ 状態のselectの戻り値 ]
    # }
    def select(self, keys):
        return self._state.select(keys)

    # {
    # 責務: [ 現在の選択を状態から得る ]
    # 処理: [ 1: 状態のselectionを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 選択中の項目 ]
    # }
    def selection(self):
        return self._state.selection()

    # {
    # 責務: [ お気に入りの表示を切り替える ]
    # 処理: [ 1: 状態のtoggle_favoritesを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def toggle_favorites(self):
        self._state.toggle_favorites()

    # {
    # 責務: [ 表示中のページのサムネイル生成を依頼する ]
    # 処理: [ 1: 有効なら表示中の項目を、無効なら空を取る, 2: Data層のthumbnailsへ渡す ]
    # 引数: [ token: 要求識別子, enabled: サムネイルを生成するか ]
    # 戻り値: [ Data層のthumbnailsの戻り値 ]
    # }
    def thumbnails(self, token, enabled=True):
        return self._data.thumbnails(token, self._state.page_items() if enabled else ())

    # {
    # 責務: [ 選択中の先頭項目のプレビュー生成を依頼する ]
    # 処理: [ 1: 選択があるか確認する, 2: 先頭の項目と動画位置をData層のpreviewへ渡す ]
    # 引数: [ token: 要求識別子, fraction: 動画の位置（0から1） ]
    # 戻り値: [ なし ]
    # }
    def preview(self, token, fraction):
        selection = self._state.selection()
        if selection:
            self._data.preview(token, selection[0], fraction)

    # {
    # 責務: [ メディアのData層を終了する ]
    # 処理: [ 1: Data層のcloseを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        self._data.close()
