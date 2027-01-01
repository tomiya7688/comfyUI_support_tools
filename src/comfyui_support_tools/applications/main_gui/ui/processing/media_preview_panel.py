"""Basic Inspector preview only; editable Actions belong to issue #220."""
import base64
import math
import tkinter as tk
from tkinter import ttk


# {
# 責務: [ 選択中メディアの簡易プレビューと、動画の静止フレーム位置の指定を表示するパネルです ]
# フィールド: [ on_seek: 位置変更時の関数, item_id: 表示中の項目ID, photo: 表示中の画像, _seek_after: 位置変更の遅延呼出しID, _setting: 内部で値を設定中か, image: プレビュー表示ラベル, details: 寸法・長さの表示ラベル, seek_frame: 動画の位置指定欄, position: 位置スライダーの値（0から100） ]
# 処理: [ 1: 選択された項目の表示を初期化する, 2: プレビュー結果を画像として表示する, 3: 位置スライダーを遅延させて読込みを依頼する ]
# }
class MediaPreviewPanel(ttk.Frame):
    # {
    # 責務: [ 親ウィジェットと位置変更の関数を受け取り、表示部品を作る ]
    # 処理: [ 1: 状態の初期値を設定する, 2: 画像・寸法・位置指定欄を配置する, 3: 破棄時に遅延呼出しを取り消すよう結びつける ]
    # 引数: [ master: 親ウィジェット, on_seek: 位置変更時の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master, on_seek):
        super().__init__(master)
        self.on_seek = on_seek
        self.item_id = None
        self.photo = None
        self._seek_after = None
        self._setting = False
        self.image = ttk.Label(self, text="メディア未選択")
        self.image.pack(anchor="center", pady=8)
        self.details = ttk.Label(self, text="", wraplength=210)
        self.details.pack(anchor="w")
        self.seek_frame = ttk.Frame(self)
        ttk.Label(self.seek_frame, text="動画: 静止フレーム位置", wraplength=200).pack(anchor="w")
        self.position = tk.DoubleVar(self, value=0)
        ttk.Scale(self.seek_frame, from_=0, to=100, variable=self.position,
                  command=self._schedule_seek).pack(fill="x")
        ttk.Label(self.seek_frame, text="連続再生・音声再生は未対応", wraplength=200).pack(anchor="w")
        self.bind("<Destroy>", self._destroyed, add=True)

    # {
    # 責務: [ 選択された項目に合わせて表示を初期化し、動画なら位置指定欄を出す ]
    # 処理: [ 1: 項目IDを保存し画像と寸法を空にする, 2: 遅延呼出しを取り消す, 3: 位置を0に戻す, 4: 動画なら位置指定欄を表示する ]
    # 引数: [ items: 選択された項目の列 ]
    # 戻り値: [ なし ]
    # }
    def select(self, items):
        self.item_id = items[0].id if items else None
        self.photo = None
        self.image.configure(image="", text="プレビュー読込中…" if items else "メディア未選択")
        self.details.configure(text="")
        if self._seek_after:
            self.after_cancel(self._seek_after)
            self._seek_after = None
        self._setting = True
        self.position.set(0)
        self._setting = False
        self.seek_frame.pack_forget()
        if items and items[0].kind == "video":
            self.seek_frame.pack(fill="x", pady=8)

    # {
    # 責務: [ プレビュー結果を表示する（別の項目の結果は無視する） ]
    # 処理: [ 1: 項目IDが一致するか確認する, 2: エラーなら説明を表示する, 3: PNGを縮小して画像と寸法・長さを表示する ]
    # 引数: [ preview: MediaPreview（PNGまたはエラー） ]
    # 戻り値: [ なし ]
    # }
    def render(self, preview):
        if preview.item_id != self.item_id:
            return
        if preview.error:
            self.image.configure(image="", text="プレビューなし")
            self.details.configure(text=preview.error[:300])
            return
        photo = tk.PhotoImage(master=self, data=base64.b64encode(preview.png))
        scale = max(1, math.ceil(photo.width()/210), math.ceil(photo.height()/240))
        self.photo = photo.subsample(scale, scale)
        self.image.configure(image=self.photo, text="")
        duration = f" / 約 {preview.duration:.1f} 秒" if preview.duration else ""
        self.details.configure(text=f"{preview.width} × {preview.height}{duration}")

    # {
    # 責務: [ 位置スライダーの変更を200ミリ秒後の読込みに予約する ]
    # 処理: [ 1: 設定中か項目が無ければ何もしない, 2: 既存の予約を取り消す, 3: 200ミリ秒後の_seekを予約する ]
    # 引数: [ _value: スライダーの値（未使用） ]
    # 戻り値: [ なし ]
    # }
    def _schedule_seek(self, _value):
        if self._setting or not self.item_id:
            return
        if self._seek_after:
            self.after_cancel(self._seek_after)
        self._seek_after = self.after(200, self._seek)

    # {
    # 責務: [ 予約された位置変更を通知する ]
    # 処理: [ 1: 予約IDを消す, 2: 読込中の表示にする, 3: 位置を0から1の割合にしてon_seekへ渡す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _seek(self):
        self._seek_after = None
        self.image.configure(text="位置を読込中…")
        self.on_seek(self.position.get()/100)

    # {
    # 責務: [ 破棄時に、残っている遅延呼出しを取り消す ]
    # 処理: [ 1: 破棄されたのがこのパネルか確認する, 2: 予約があれば取り消す ]
    # 引数: [ event: 破棄イベント ]
    # 戻り値: [ なし ]
    # }
    def _destroyed(self, event):
        if event.widget is self and self._seek_after:
            self.after_cancel(self._seek_after)
