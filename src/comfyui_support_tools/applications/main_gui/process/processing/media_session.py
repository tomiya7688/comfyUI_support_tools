"""Browser query/selection state; independent of widgets, filesystem and codecs."""
from comfyui_support_tools.shared.contracts.media_item import MediaItem

PAGE_SIZE = 60
SECTIONS = {"all", "images", "videos", "dataset", "generated", "favorites", "recent"}
SORTS = {"name", "modified", "size"}


# {
# 責務: [ メディア一覧の検索条件・ページ・選択・お気に入り・最近使用を保持するセッション状態です ]
# フィールド: [ items: 読込済みメディア（ID別）, selected: 選択中のID, favorites: お気に入りID集合, recent: 最近選択したIDの列（上限200）, section: 表示分類, text: 正規化した検索語, sort: 並び順, descending: 降順か, page: 表示ページ番号, token: 読込要求の識別子, loading: 読込中か, message: 表示メッセージ, _ordered: 並べ替え結果のキャッシュ ]
# 処理: [ 1: 読込イベントを取り込む, 2: 分類・検索語・並び順で一覧を絞って並べる, 3: ページ単位で選択を管理する, 4: 非表示の選択を残さない ]
# }
class MediaSession:
    # {
    # 責務: [ 検索セッションの初期状態を作る ]
    # 処理: [ 1: 空の一覧と既定の検索条件を設定する, 2: 初期メッセージを設定する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __init__(self):
        self.items: dict[str, MediaItem] = {}
        self.selected: tuple[str, ...] = ()
        self.favorites: set[str] = set()
        self.recent: list[str] = []
        self.section, self.text, self.sort, self.descending = "all", "", "name", False
        self.page = 0
        self.token = 0
        self.loading = False
        self.message = "フォルダを開いてください。バックエンド接続は不要です。"
        self._ordered = None

    # {
    # 責務: [ 新しい読込を開始し、前の一覧と選択を消す ]
    # 処理: [ 1: 要求識別子を保存する, 2: 一覧・選択・ページ・並べ替えキャッシュを初期化する, 3: 読込中の表示にする ]
    # 引数: [ token: 読込要求の識別子 ]
    # 戻り値: [ なし ]
    # }
    def begin(self, token):
        self.token = token
        self.items.clear()
        self.selected = ()
        self.page = 0
        self.loading = True
        self.message = "フォルダ読込中…"
        self._ordered = None

    # {
    # 責務: [ 読込イベントのうち現在の要求のものを一覧へ反映する ]
    # 処理: [ 1: 要求識別子が違うイベントは無視する, 2: batchなら項目を追加する, 3: done・errorなら読込を終えてメッセージを更新する ]
    # 引数: [ events: 読込イベントの列 ]
    # 戻り値: [ bool: 表示が変わったか ]
    # }
    def accept(self, events):
        changed = False
        for event in events:
            if event.token != self.token:
                continue
            if event.kind == "batch":
                self.items.update((item.id, item) for item in event.items)
                self._ordered = None
                changed = True
            elif event.kind in ("done", "error"):
                self.loading = False
                self.message = event.message
                changed = True
        return changed

    # {
    # 責務: [ 分類・検索語・並び順・降順を設定し、ページを先頭に戻す ]
    # 処理: [ 1: 未知の分類・並び順を拒否する, 2: 検索語を正規化して保存する, 3: 表示外になった選択を消す ]
    # 引数: [ section: 分類, text: 検索語, sort: 並び順, descending: 降順かどうか ]
    # 戻り値: [ なし ]
    # }
    def query(self, section, text, sort, descending):
        if section not in SECTIONS or sort not in SORTS:
            raise ValueError("Unknown media query")
        self.section, self.text = section, text.strip().casefold()
        self.sort, self.descending = sort, bool(descending)
        self.page = 0
        self._ordered = None
        # Hidden selections must never leak into a later Action.
        visible = {item.id for item in self.ordered()}
        self.selected = tuple(key for key in self.selected if key in visible)

    # {
    # 責務: [ 条件に合う項目を並べて返す（結果はキャッシュする） ]
    # 処理: [ 1: 分類・お気に入り・最近使用・検索語で絞る, 2: 並び順のキーで並べる, 3: キャッシュへ保存する ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[MediaItem]: 並べ替え後の項目 ]
    # }
    def ordered(self):
        if self._ordered is None:
            items = self.items.values()
            section = self.section
            result = [item for item in items
                      if (section not in ("images", "videos") or item.kind == section[:-1])
                      and (section not in ("dataset", "generated") or item.collection == section)
                      and (section != "favorites" or item.id in self.favorites)
                      and (section != "recent" or item.id in self.recent)
                      and (not self.text or self.text in item.path.casefold())]
            key = {"name": lambda item: (item.name.casefold(), item.path),
                   "modified": lambda item: (item.modified_ns, item.path),
                   "size": lambda item: (item.size, item.path)}[self.sort]
            self._ordered = tuple(sorted(result, key=key, reverse=self.descending))
        return self._ordered

    # {
    # 責務: [ 現在のページの項目を返し、ページ番号と選択を整える ]
    # 処理: [ 1: ページ番号を有効範囲へ収める, 2: 該当範囲を切り出す, 3: ページ外の選択を消す ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[MediaItem]: ページ内の項目 ]
    # }
    def page_items(self):
        ordered = self.ordered()
        self.page = min(max(0, self.page), max(0, (len(ordered) - 1) // PAGE_SIZE))
        start = self.page * PAGE_SIZE
        page = ordered[start:start + PAGE_SIZE]
        visible = {item.id for item in page}
        self.selected = tuple(key for key in self.selected if key in visible)
        return page

    # {
    # 責務: [ ページを移動し、ページ単位の選択を解除する ]
    # 処理: [ 1: ページ番号に移動量を加える, 2: 有効範囲へ収める, 3: 選択を空にする ]
    # 引数: [ delta: ページの移動量 ]
    # 戻り値: [ なし ]
    # }
    def move_page(self, delta):
        self.page += delta
        self.page_items()
        # Selection is page-scoped, avoiding accidentally acting on hidden files.
        self.selected = ()

    # {
    # 責務: [ 表示中のページの項目だけを選択し、最近使用へ記録する ]
    # 処理: [ 1: ページ内のIDだけを残す, 2: 重複を除く, 3: 最近使用の先頭へ入れ200件に制限する, 4: 選択中の項目を返す ]
    # 引数: [ keys: 選択するID ]
    # 戻り値: [ tuple[MediaItem]: 選択中の項目 ]
    # }
    def select(self, keys):
        visible = {item.id for item in self.page_items()}
        self.selected = tuple(dict.fromkeys(key for key in keys if key in visible))
        self.recent = list(dict.fromkeys((*self.selected, *self.recent)))[:200]
        return self.selection()

    # {
    # 責務: [ 選択中のうち読込済みの項目を返す ]
    # 処理: [ 1: 選択IDを読込済み一覧から引く ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[MediaItem]: 選択中の項目 ]
    # }
    def selection(self):
        return tuple(self.items[key] for key in self.selected if key in self.items)

    # {
    # 責務: [ 選択中の項目のお気に入りを切り替える ]
    # 処理: [ 1: 全てお気に入りなら外し、そうでなければ追加する, 2: 並べ替えキャッシュを捨てる, 3: 表示外の選択を消す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def toggle_favorites(self):
        if self.selected and all(key in self.favorites for key in self.selected):
            self.favorites.difference_update(self.selected)
        else:
            self.favorites.update(self.selected)
        self._ordered = None
        visible = {item.id for item in self.ordered()}
        self.selected = tuple(key for key in self.selected if key in visible)

    # {
    # 責務: [ 件数・ページ・読込状況の概要を返す ]
    # 処理: [ 1: 並べ替え後の件数を数える, 2: ページ数と読込数を計算する, 3: 読込状況とメッセージを添える ]
    # 引数: [ なし ]
    # 戻り値: [ dict: 概要（total・loaded・page・pages・loading・message） ]
    # }
    def summary(self):
        total = len(self.ordered())
        return {"total": total, "loaded": len(self.items), "page": self.page,
                "pages": max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE),
                "loading": self.loading, "message": self.message}
