from ..context import tk, ttk


# {
#   責務: [縦長のタブ内容に縦スクロールを付けるコンテナ]
#   フィールド: [canvas: スクロール用のCanvas, scrollbar: 縦スクロールバー, content: スクロールされる内容frame, window_id: canvas上のcontent windowのID]
# }
class ScrollableTabContainer(ttk.Frame):
    """縦長のタブ内容へ共通の縦スクロールを提供するコンテナ。"""

    # {
    #   責務: [Canvas・縦スクロールバー・内容frameを組み立てる]
    #   処理: [1: 親frameを初期化する, 2: canvasとscrollbarを相互に接続して配置する, 3: contentをcanvasへ埋め込む, 4: サイズ変更とマウスホイールのイベントを接続する]
    #   引数: [master: 親widget]
    #   戻り値: [None]
    # }
    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.content = ttk.Frame(self.canvas)
        self.window_id = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Configure>", self._fit_content_width)
        self.canvas.bind("<Enter>", self._enable_mousewheel)
        self.canvas.bind("<Leave>", self._disable_mousewheel)

    # {
    #   責務: [内容の大きさに合わせてスクロール範囲を更新する]
    #   処理: [1: canvasのscrollregionをbbox('all')へ設定する]
    #   引数: [_event: Configureイベント（未使用可）]
    #   戻り値: [None]
    # }
    def _update_scroll_region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    # {
    #   責務: [内容の幅をcanvasの幅に合わせる]
    #   処理: [1: eventの幅でcanvas上のwindowの幅を設定する]
    #   引数: [event: canvasのConfigureイベント]
    #   戻り値: [None]
    # }
    def _fit_content_width(self, event):
        self.canvas.itemconfigure(self.window_id, width=event.width)

    # {
    #   責務: [マウスがcanvasに入った時だけホイール操作を接続する]
    #   処理: [1: bind_allで<MouseWheel>へ_on_mousewheelを登録する]
    #   引数: [_event: Enterイベント（未使用可）]
    #   戻り値: [None]
    #   副作用: [アプリ全体のbindingを変更する]
    # }
    def _enable_mousewheel(self, _event=None):
        self.bind_all("<MouseWheel>", self._on_mousewheel)

    # {
    #   責務: [マウスがcanvasから出た時にホイール操作の接続を解除する]
    #   処理: [1: unbind_allで<MouseWheel>を解除する]
    #   引数: [_event: Leaveイベント（未使用可）]
    #   戻り値: [None]
    #   副作用: [アプリ全体のbindingを解除する]
    # }
    def _disable_mousewheel(self, _event=None):
        self.unbind_all("<MouseWheel>")

    # {
    #   責務: [ホイールの量に応じてcanvasを縦にスクロールする]
    #   処理: [1: deltaが0なら何もしない, 2: 120単位へ換算して符号を反転し、unitsで縦スクロールする]
    #   引数: [event: MouseWheelイベント]
    #   戻り値: [None]
    # }
    def _on_mousewheel(self, event):
        if event.delta:
            self.canvas.yview_scroll(-int(event.delta / 120), "units")
