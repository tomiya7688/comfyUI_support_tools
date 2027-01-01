"""General-purpose image enhancement utility.

Run ``python image_enhancer.py`` for the desktop UI, or use ``--smoke-test``
to exercise the processing pipeline without opening a window.
"""
from __future__ import annotations

import argparse
import os
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Sequence

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk


# {
# 責務: [ _curve_lut: 正規化された制御点からトーンカーブの256段階LUTを作る ]
# 処理: [ 1: 制御点をx順に並べる, 2: 0〜255の入力に対して線形補間する, 3: 0〜255へ丸めてuint8にする ]
# 引数: [ points: 0〜1に正規化された(x, y)の制御点列 ]
# 戻り値: [ lut: 256要素のuint8 LUT ]
# }
def _curve_lut(points: Sequence[tuple[float, float]]) -> np.ndarray:
    """Return a 256-entry monotonic-ish LUT from normalized control points."""
    pts = sorted((float(x), float(y)) for x, y in points)
    x, y = zip(*pts)
    values = np.interp(np.arange(256) / 255.0, x, y) * 255.0
    return np.clip(values, 0, 255).astype(np.uint8)


# {
# 責務: [ EnhanceSettings: 画像補正の調整値を保持する ]
# フィールド: [ master_curve: 全チャンネル共通のトーンカーブ制御点, red_curve: 赤チャンネルの制御点, green_curve: 緑チャンネルの制御点, blue_curve: 青チャンネルの制御点, contrast: コントラスト(-100〜100), highlights: ハイライト(-100〜100), shadows: シャドウ(-100〜100), detail: 詳細強調(0〜100), blend_mode: 合成モード名, opacity: 合成の不透明度(0〜100), passes: 補正の繰り返し回数 ]
# }
@dataclass
class EnhanceSettings:
    master_curve: list[tuple[float, float]] = field(default_factory=lambda: [(0, 0), (1, 1)])
    red_curve: list[tuple[float, float]] = field(default_factory=lambda: [(0, 0), (1, 1)])
    green_curve: list[tuple[float, float]] = field(default_factory=lambda: [(0, 0), (1, 1)])
    blue_curve: list[tuple[float, float]] = field(default_factory=lambda: [(0, 0), (1, 1)])
    contrast: float = 0.0       # -100..100
    highlights: float = 0.0     # -100..100
    shadows: float = 0.0       # -100..100
    detail: float = 0.0         # 0..100
    blend_mode: str = "Normal"
    opacity: float = 50.0       # 0..100
    passes: int = 1


# {
# 責務: [ _apply_curves: RGBの各チャンネルへトーンカーブを適用する ]
# 処理: [ 1: master曲線を全チャンネルへ適用する, 2: 赤・緑・青の各曲線を順に適用する ]
# 引数: [ rgb: float配列のRGB画像, settings: 曲線の制御点を持つ調整値 ]
# 戻り値: [ out: 曲線適用後のRGB配列 ]
# }
def _apply_curves(rgb: np.ndarray, settings: EnhanceSettings) -> np.ndarray:
    out = rgb
    master = _curve_lut(settings.master_curve)
    out = master[np.clip(out, 0, 255).astype(np.uint8)]
    for idx, points in enumerate((settings.red_curve, settings.green_curve, settings.blue_curve)):
        lut = _curve_lut(points)
        out[..., idx] = lut[np.clip(out[..., idx], 0, 255).astype(np.uint8)]
    return out


# {
# 責務: [ enhance_copy: 元画像を変えずに補正済みの1枚を作る ]
# 処理: [ 1: RGBAとアルファを分離する, 2: トーンカーブを適用する, 3: コントラストを中間灰中心に適用する, 4: ハイライトとシャドウを輝度で加減する, 5: detailが正のときアンシャープマスクで詳細を強調する ]
# 引数: [ image: 補正前の画像, settings: 調整値 ]
# 戻り値: [ result: 補正済みのRGBA画像（元画像は変更しない） ]
# }
def enhance_copy(image: Image.Image, settings: EnhanceSettings) -> Image.Image:
    """Make one processed copy, keeping the source image unchanged."""
    source = image.convert("RGBA")
    alpha = np.asarray(source)[..., 3].copy()
    rgb = np.asarray(source.convert("RGB"), dtype=np.float32)
    rgb = _apply_curves(rgb, settings).astype(np.float32)
    # Contrast is centered around middle gray.  Values are intentionally gentle.
    factor = max(0.0, 1.0 + settings.contrast / 100.0)
    rgb = (rgb - 127.5) * factor + 127.5
    # Highlights affect the brighter half; shadows affect the darker half.
    lum = rgb.mean(axis=2) / 255.0
    rgb += settings.highlights * 1.15 * np.clip((lum - 0.45) / 0.55, 0, 1)[..., None]
    rgb += settings.shadows * 1.15 * np.clip((0.55 - lum) / 0.55, 0, 1)[..., None]
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    result = Image.fromarray(np.dstack((rgb, alpha)), "RGBA")
    if settings.detail > 0:
        # UnsharpMask provides a predictable, local detail boost without changing size.
        radius = 0.6 + settings.detail / 100.0 * 1.8
        percent = int(40 + settings.detail * 2.2)
        sharpened = result.filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=2))
        result = Image.blend(result, sharpened, settings.detail / 100.0)
    return result


# {
# 責務: [ _blend_rgb: 基底画像と補正画像を合成モードに従って混ぜる ]
# 処理: [ 1: 0〜1へ正規化する, 2: 合成モードごとの式で値を求める, 3: 0〜255のuint8へ戻す ]
# 引数: [ base: 基底のRGB配列, layer: 重ねるRGB配列, mode: 合成モード名（未知の値は通常合成） ]
# 戻り値: [ blended: 合成後のuint8 RGB配列 ]
# }
def _blend_rgb(base: np.ndarray, layer: np.ndarray, mode: str) -> np.ndarray:
    a, b = base / 255.0, layer / 255.0
    mode = mode.lower()
    if mode == "darken": out = np.minimum(a, b)
    elif mode == "lighten": out = np.maximum(a, b)
    elif mode == "multiply": out = a * b
    elif mode == "screen": out = 1 - (1 - a) * (1 - b)
    elif mode == "overlay": out = np.where(a <= 0.5, 2 * a * b, 1 - 2 * (1 - a) * (1 - b))
    else: out = b
    return np.clip(out * 255.0, 0, 255).astype(np.uint8)


# {
# 責務: [ process_image: 補正を指定回数重ね、結果を元画像へ不透明度付きで合成する ]
# 処理: [ 1: RGBAへ変換して作業用コピーを作る, 2: 指定回数だけ補正・合成モードの混合・不透明度の混合を繰り返す, 3: 各回の結果をRGBAとして次の入力にする ]
# 引数: [ image: 処理する画像, settings: 調整値（passesは1以上に丸める） ]
# 戻り値: [ result: 処理後のRGBA画像 ]
# }
def process_image(image: Image.Image, settings: EnhanceSettings) -> Image.Image:
    """Process and blend one or more copies back over the original."""
    base = image.convert("RGBA")
    result = base.copy()
    for _ in range(max(1, int(settings.passes))):
        layer = enhance_copy(result, settings)
        base_rgb = np.asarray(result.convert("RGB"))
        layer_rgb = np.asarray(layer.convert("RGB"))
        blended = _blend_rgb(base_rgb, layer_rgb, settings.blend_mode)
        amount = np.clip(settings.opacity / 100.0, 0, 1)
        mixed = (base_rgb.astype(np.float32) * (1 - amount) + blended * amount).astype(np.uint8)
        result = Image.fromarray(np.dstack((mixed, np.asarray(result)[..., 3])), "RGBA")
    return result


# {
# 責務: [ CurveEditor: 1チャンネル分のトーンカーブをTkinterキャンバス上で編集する ]
# フィールド: [ channel: 表示するチャンネル名, changed: 曲線変更時に呼ぶ関数, points: 0〜1の制御点列, drag_index: ドラッグ中の制御点番号（なしはNone） ]
# 処理: [ 1: 初期の直線と操作イベントを登録する, 2: クリックで制御点を追加またはドラッグ対象を選ぶ, 3: ドラッグで制御点を動かし再描画する ]
# }
class CurveEditor(tk.Canvas):
# {
# 責務: [ __init__: カーブ編集キャンバスを初期化する ]
# 処理: [ 1: キャンバスを生成する, 2: 初期制御点を両端の直線にする, 3: マウス操作を登録して描画する ]
# 引数: [ master: 親ウィジェット, channel: 表示するチャンネル名, changed: 変更時に呼ぶ関数, kwargs: Canvasへ渡す追加引数 ]
# 戻り値: [ ]
# }
    def __init__(self, master, channel: str, changed: Callable[[], None], **kwargs):
        super().__init__(master, width=190, height=150, bg="#20242b", highlightthickness=0, **kwargs)
        self.channel, self.changed = channel, changed
        self.points = [(0.0, 0.0), (1.0, 1.0)]
        self.drag_index: int | None = None
        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "drag_index", None))
        self._draw()

# {
# 責務: [ reset: 制御点を初期の直線に戻す ]
# 処理: [ 1: 制御点を両端の2点にする, 2: 再描画する, 3: changed関数を呼ぶ ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def reset(self):
        self.points = [(0.0, 0.0), (1.0, 1.0)]
        self._draw(); self.changed()

# {
# 責務: [ get_points: 現在の制御点列のコピーを返す ]
# 処理: [ 1: 制御点列を複製する ]
# 引数: [ ]
# 戻り値: [ points: 0〜1の制御点リスト ]
# }
    def get_points(self): return list(self.points)

# {
# 責務: [ _xy: 正規化された制御点をキャンバス上の座標へ変換する ]
# 処理: [ 1: x・yを描画範囲(幅174、高さ134)へ拡大する, 2: y軸を上下反転する ]
# 引数: [ p: 0〜1の(x, y)制御点 ]
# 戻り値: [ xy: キャンバス座標(x, y) ]
# }
    def _xy(self, p): return (8 + p[0] * 174, 142 - p[1] * 134)
# {
# 責務: [ _point_at: マウス位置に最も近い制御点の番号を返す ]
# 処理: [ 1: 各制御点のキャンバス座標との距離の二乗を求める, 2: 最小距離の番号を返す ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ index: 最も近い制御点の番号 ]
# }
    def _point_at(self, event):
        return min(range(len(self.points)), key=lambda i: (self._xy(self.points[i])[0]-event.x)**2 + (self._xy(self.points[i])[1]-event.y)**2)

# {
# 責務: [ _click: クリック位置で制御点を選ぶか新しい制御点を追加する ]
# 処理: [ 1: 近い制御点があればドラッグ対象にする, 2: 描画範囲内で制御点が8個未満なら新しい制御点を追加して並べる, 3: 追加時は再描画しchangedを呼ぶ ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# }
    def _click(self, event):
        i = self._point_at(event)
        x, y = self._xy(self.points[i])
        if (x-event.x)**2 + (y-event.y)**2 < 180:
            self.drag_index = i
        elif 8 <= event.x <= 182 and 8 <= event.y <= 142 and len(self.points) < 8:
            inserted = ((event.x-8)/174, (142-event.y)/134)
            self.points.append(inserted); self.points.sort(); self.drag_index = self.points.index(inserted)
            self._draw(); self.changed()

# {
# 責務: [ _drag: ドラッグ中の制御点を動かす ]
# 処理: [ 1: ドラッグ対象がなければ何もしない, 2: 座標を0〜1へ制限する, 3: 両端のx固定と隣接点を越えない制限を掛ける, 4: 制御点を更新して再描画しchangedを呼ぶ ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# }
    def _drag(self, event):
        if self.drag_index is None: return
        i = self.drag_index
        x, y = np.clip((event.x-8)/174, 0, 1), np.clip((142-event.y)/134, 0, 1)
        if i == 0: x = 0
        if i == len(self.points)-1: x = 1
        if 0 < i < len(self.points)-1: x = np.clip(x, self.points[i-1][0]+.005, self.points[i+1][0]-.005)
        self.points[i] = (float(x), float(y)); self._draw(); self.changed()

# {
# 責務: [ _draw: 格子・曲線・制御点・チャンネル名をキャンバスへ描く ]
# 処理: [ 1: キャンバスを消去する, 2: 格子線を描く, 3: 2点以上あれば曲線を描く, 4: 制御点とチャンネル名を描く ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def _draw(self):
        self.delete("all")
        for n in range(0, 6):
            x = 8 + n * 34.8; y = 142 - n * 26.8
            self.create_line(x, 8, x, 142, fill="#353b45"); self.create_line(8, y, 182, y, fill="#353b45")
        if len(self.points) > 1:
            coords = [v for p in self.points for v in self._xy(p)]
            self.create_line(*coords, fill="#76b9ff", width=2)
        for p in self.points:
            x, y = self._xy(p); self.create_oval(x-4, y-4, x+4, y+4, fill="#fff", outline="#76b9ff")
        self.create_text(95, 148, text=self.channel, fill="#cfd6e0")


# {
# 責務: [ App: 画像補正ツールのTkinterウィンドウを管理する ]
# フィールド: [ source: 元画像(RGBA), preview: 表示用の画像, after_id: 予約中のプレビュー更新ID, roi: 選択範囲(0〜1), roi_start: 範囲選択の開始位置, display_size: 表示中の画像の大きさ, object_mask: 物体選択のマスク, curves: チャンネル名ごとのカーブ編集部品, vars: 調整値のTkinter変数, mode: 合成モードの変数, status: 状態表示ラベル ]
# 処理: [ 1: ウィンドウの大きさを設定する, 2: 画面部品を組み立てる, 3: 初期状態を表示する ]
# }
class App(tk.Tk):
# {
# 責務: [ __init__: 補正ツールのウィンドウと状態を初期化する ]
# 処理: [ 1: タイトルと大きさを設定する, 2: 作業状態を初期値にする, 3: 画面部品を組み立てて初期メッセージを表示する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def __init__(self):
        super().__init__(); self.title("Image Enhancer"); self.geometry("1240x720"); self.minsize(1020, 600)
        self.source: Image.Image | None = None; self.preview: ImageTk.PhotoImage | None = None; self.after_id = None; self.roi = None; self.roi_start = None; self.display_size = (1,1); self.object_mask = None
        self._build(); self._set_status("Open an image to begin.")

# {
# 責務: [ _build: ツールバー・カーブ編集・調整値・合成モードの画面部品を作る ]
# 処理: [ 1: ツールバーのボタンと表示切替を作る, 2: プレビュー領域に範囲選択と物体選択のイベントを登録する, 3: 右側パネルにカーブ・調整値・回数・合成モードを並べる, 4: 説明文を表示する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def _build(self):
        toolbar = ttk.Frame(self, padding=8); toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Open…", command=self.open_image).pack(side="left")
        ttk.Button(toolbar, text="Save export…", command=self.save_image).pack(side="left", padx=6)
        ttk.Button(toolbar, text="Reset all", command=self.reset_all).pack(side="left")
        ttk.Button(toolbar, text="Auto object", command=self.auto_object).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Clear selection", command=self.clear_selection).pack(side="left")
        self.show_original = tk.BooleanVar(value=False)
        ttk.Checkbutton(toolbar, text="Show original", variable=self.show_original, command=self.update_preview).pack(side="left", padx=12)
        self.status = ttk.Label(toolbar); self.status.pack(side="right")
        body = ttk.Frame(self, padding=(8, 0)); body.pack(fill="both", expand=True)
        self.preview_label = tk.Canvas(body, background="#20242b", highlightthickness=0); self.preview_label.pack(side="left", fill="both", expand=True)
        self.preview_label.bind("<ButtonPress-1>", self._roi_press); self.preview_label.bind("<B1-Motion>", self._roi_drag); self.preview_label.bind("<ButtonRelease-1>", self._roi_release); self.preview_label.bind("<Button-3>", self._click_object)
        panel = ttk.Frame(body, width=420); panel.pack(side="right", fill="y", padx=(12, 0)); panel.pack_propagate(False)
        curves = ttk.LabelFrame(panel, text="RGB tone curves", padding=5); curves.pack(fill="x")
        self.curves = {}
        for index, name in enumerate(("Master RGB", "Red", "Green", "Blue")):
            editor = CurveEditor(curves, name, self.schedule_preview)
            editor.grid(row=index // 2, column=index % 2, padx=2, pady=2)
            self.curves[name] = editor
        self.vars = {}
        for label, key, lo, hi, default in (("Contrast", "contrast", -100, 100, 0), ("Highlights", "highlights", -100, 100, 0), ("Shadows", "shadows", -100, 100, 0), ("Detail / sharpen", "detail", 0, 100, 0), ("Opacity", "opacity", 0, 100, 50)):
            row = ttk.Frame(panel); row.pack(fill="x", pady=3); ttk.Label(row, text=label, width=17).pack(side="left")
            var = tk.DoubleVar(value=default); self.vars[key] = var
            scale = ttk.Scale(row, from_=lo, to=hi, variable=var, command=lambda _v: self.schedule_preview()); scale.pack(side="left", fill="x", expand=True)
            ttk.Label(row, textvariable=var, width=5).pack(side="right")
        row = ttk.Frame(panel); row.pack(fill="x", pady=3); ttk.Label(row, text="Repeated passes (1–5)", width=17).pack(side="left")
        self.vars["passes"] = tk.IntVar(value=1)
        spin = tk.Spinbox(row, from_=1, to=5, width=5, textvariable=self.vars["passes"], command=self.schedule_preview)
        spin.pack(side="left"); spin.bind("<KeyRelease>", lambda _e: self.schedule_preview())
        row = ttk.Frame(panel); row.pack(fill="x", pady=3); ttk.Label(row, text="Blend mode", width=17).pack(side="left")
        self.mode = tk.StringVar(value="Normal"); ttk.Combobox(row, textvariable=self.mode, values=("Normal", "Darken", "Lighten", "Multiply", "Screen", "Overlay"), state="readonly", width=12).pack(side="left"); self.mode.trace_add("write", lambda *_: self.schedule_preview())
        ttk.Label(panel, text="General-purpose tool for non-person imagery. It can enhance visible differences, but cannot recover information absent from the source.", wraplength=400).pack(anchor="w", pady=8)
        ttk.Label(panel, text="Click to add curve points; drag points to shape the response.", wraplength=400).pack(anchor="w", pady=3)

# {
# 責務: [ _settings: 画面の入力値からEnhanceSettingsを作る ]
# 処理: [ 1: 繰り返し回数を整数で読み1〜5へ丸める, 2: 各カーブの制御点と調整値を読む, 3: EnhanceSettingsへまとめる ]
# 引数: [ ]
# 戻り値: [ settings: 現在の調整値 ]
# エラー: [ tk.TclError: 回数の変数を読めない場合は1回として扱う, ValueError: 回数が整数でない場合は1回として扱う ]
# }
    def _settings(self):
        try:
            passes = int(self.vars["passes"].get())
        except (tk.TclError, ValueError):
            passes = 1
        passes = max(1, min(5, passes))
        return EnhanceSettings(master_curve=self.curves["Master RGB"].get_points(), red_curve=self.curves["Red"].get_points(), green_curve=self.curves["Green"].get_points(), blue_curve=self.curves["Blue"].get_points(), contrast=self.vars["contrast"].get(), highlights=self.vars["highlights"].get(), shadows=self.vars["shadows"].get(), detail=self.vars["detail"].get(), blend_mode=self.mode.get(), opacity=self.vars["opacity"].get(), passes=passes)

# {
# 責務: [ _set_status: 状態表示ラベルの文言を変える ]
# 処理: [ 1: ラベルの表示文字列を更新する ]
# 引数: [ text: 表示する文言 ]
# 戻り値: [ ]
# }
    def _set_status(self, text): self.status.configure(text=text)
# {
# 責務: [ reset_all: 全カーブと調整値を初期値に戻す ]
# 処理: [ 1: 各カーブを初期化する, 2: 調整値・回数を初期値にする, 3: 合成モードと元画像表示を戻し、プレビューを予約する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def reset_all(self):
        for editor in self.curves.values(): editor.reset()
        for key, value in (("contrast", 0), ("highlights", 0), ("shadows", 0), ("detail", 0), ("opacity", 50), ("passes", 1)):
            self.vars[key].set(value)
        self.mode.set("Normal"); self.show_original.set(False); self.schedule_preview()
# {
# 責務: [ schedule_preview: プレビュー更新を120ミリ秒後に予約する ]
# 処理: [ 1: 予約済みの更新があれば取り消す, 2: 120ミリ秒後のupdate_previewを予約しIDを保存する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def schedule_preview(self):
        if self.after_id: self.after_cancel(self.after_id)
        self.after_id = self.after(120, self.update_preview)
# {
# 責務: [ open_image: ファイル選択で画像を開き、プレビューを更新する ]
# 処理: [ 1: ファイル選択ダイアログを開く, 2: 選択がなければ終了する, 3: EXIFの向きを補正してRGBAの元画像にする, 4: 状態表示とプレビューを更新する ]
# 副作用: [ source: 読み込んだ画像で置き換える, status: ファイル名を表示する ]
# エラー: [ Exception: 画像を読めない場合はエラー表示する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def open_image(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp"), ("All files", "*.*")])
        if not path: return
        try: self.source = ImageOps.exif_transpose(Image.open(path)).convert("RGBA"); self._set_status(os.path.basename(path)); self.update_preview()
        except Exception as exc: messagebox.showerror("Open failed", str(exc))
# {
# 責務: [ _roi_press: 範囲選択の開始位置を記録する ]
# 処理: [ 1: マウス位置をroi_startへ保存する ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# }
    def _roi_press(self, event): self.roi_start=(event.x,event.y)
# {
# 責務: [ _roi_drag: 範囲選択の矩形をドラッグ中の位置まで描く ]
# 処理: [ 1: 開始位置がなければ何もしない, 2: 既存の選択矩形を消す, 3: 開始位置から現在位置までの矩形を描く ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# }
    def _roi_drag(self, event):
        if self.roi_start: self.preview_label.delete("roi"); self.preview_label.create_rectangle(*self.roi_start,event.x,event.y,outline="#55d6ff",width=2,tags="roi")
# {
# 責務: [ _roi_release: 範囲選択を確定し、0〜1の範囲として保存する ]
# 処理: [ 1: 開始位置がなければ終了する, 2: 開始位置をクリアする, 3: 2点の最小・最大を表示サイズで割って0〜1へ制限する, 4: roiへ保存してプレビューを更新する ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# 副作用: [ roi: 選択範囲を保存する ]
# }
    def _roi_release(self, event):
        if not self.roi_start: return
        x0,y0=self.roi_start; self.roi_start=None; w,h=self.display_size
        self.roi=tuple(max(0,min(1,v)) for v in (min(x0,event.x)/w,min(y0,event.y)/h,max(x0,event.x)/w,max(y0,event.y)/h)); self.update_preview()
# {
# 責務: [ _click_object: 右クリック位置を中心に物体選択を実行する ]
# 処理: [ 1: クリック位置をキャンバス幅・高さで割って0〜1にする, 2: _grabcutへ渡す ]
# 引数: [ event: マウスイベント ]
# 戻り値: [ ]
# }
    def _click_object(self, event): self._grabcut((event.x/event.widget.winfo_width(), event.y/event.widget.winfo_height()))
# {
# 責務: [ auto_object: 画像中央を基準に自動で物体選択を実行する ]
# 処理: [ 1: 点を指定せず_grabcutへ渡す ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def auto_object(self): self._grabcut(None)
# {
# 責務: [ _grabcut: OpenCVのGrabCutで物体のマスクを作る ]
# 処理: [ 1: 元画像がなければ終了する, 2: RGB配列とマスクを用意する, 3: 指定点周辺または画像中央寄りの矩形を初期領域にする, 4: GrabCutで前景を求めて2値マスクにする, 5: プレビューを更新する ]
# 引数: [ point: 0〜1に正規化した中心点（Noneなら画像中央寄りの既定矩形） ]
# 戻り値: [ ]
# 副作用: [ object_mask: 物体マスクを保存する ]
# }
    def _grabcut(self, point):
        if self.source is None: return
        arr=np.array(self.source.convert("RGB")); h,w=arr.shape[:2]; mask=np.zeros((h,w),np.uint8)
        if point: x,y=int(point[0]*w),int(point[1]*h); rect=(max(0,x-w//5),max(0,y-h//5),min(w,w*2//5),min(h,h*2//5))
        else: rect=(w//10,h//10,w*8//10,h*8//10)
        bgd=np.zeros((1,65),np.float64); fgd=np.zeros((1,65),np.float64); cv2.grabCut(arr,mask,rect,bgd,fgd,3,cv2.GC_INIT_WITH_RECT); self.object_mask=Image.fromarray(np.where((mask==1)|(mask==3),255,0).astype("uint8")); self.update_preview()
# {
# 責務: [ clear_selection: 範囲選択と物体マスクを解除する ]
# 処理: [ 1: roiとobject_maskを消す, 2: プレビューを更新する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def clear_selection(self): self.roi=None; self.object_mask=None; self.update_preview()
# {
# 責務: [ update_preview: 現在の調整値で表示用プレビューを作り直す ]
# 処理: [ 1: 予約IDを消す, 2: 元画像がなければ終了する, 3: 縮小コピーに補正または元画像を使う, 4: 物体マスクまたは範囲選択で補正範囲を限定する, 5: 表示用画像とキャンバスを更新し選択矩形を描く ]
# 引数: [ ]
# 戻り値: [ ]
# 副作用: [ preview: 表示用画像を置き換える, preview_label: キャンバスを描き直す, display_size: 表示サイズを更新する ]
# }
    def update_preview(self):
        self.after_id = None
        if self.source is None: return
        im = self.source.copy(); im.thumbnail((780, 650), Image.Resampling.LANCZOS)
        out = im if self.show_original.get() else process_image(im, self._settings())
        if not self.show_original.get() and self.object_mask is not None:
            out = Image.composite(out, im, self.object_mask.resize(im.size))
        elif not self.show_original.get() and self.roi:
            mask=Image.new("L",im.size,0); d=ImageDraw.Draw(mask); d.rectangle(tuple(int(v*s) for v,s in zip(self.roi,(im.width,im.height,im.width,im.height))),fill=255); out=Image.composite(out,im,mask)
        self.preview = ImageTk.PhotoImage(out); self.preview_label.delete("all"); self.preview_label.create_image(0,0,image=self.preview,anchor="nw"); self.display_size=im.size
        if self.roi:
            x0,y0,x1,y1=self.roi; self.preview_label.create_rectangle(x0*im.width,y0*im.height,x1*im.width,y1*im.height,outline="#55d6ff",width=2,tags="roi")
# {
# 責務: [ save_image: 補正結果をファイルへ書き出す ]
# 処理: [ 1: 元画像がなければ終了する, 2: 保存先をダイアログで選ぶ, 3: 補正し、物体マスクがあれば元画像と合成する, 4: JPEGならRGBへ変換する, 5: 保存して状態表示を更新する ]
# 引数: [ ]
# 戻り値: [ ]
# 副作用: [ path: 指定先へ画像ファイルを書く, status: 保存完了を表示する ]
# エラー: [ Exception: 保存できない場合はエラー表示する ]
# }
    def save_image(self):
        if self.source is None: return
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ("WebP", "*.webp")])
        if not path: return
        try:
            out = process_image(self.source, self._settings())
            if self.object_mask is not None:
                out = Image.composite(out, self.source, self.object_mask.resize(self.source.size))
            # JPEG has no alpha channel; flatten only for that export format.
            if os.path.splitext(path)[1].lower() in (".jpg", ".jpeg"):
                out = out.convert("RGB")
            out.save(path)
            self._set_status("Saved " + os.path.basename(path))
        except Exception as exc: messagebox.showerror("Save failed", str(exc))


# {
# 責務: [ smoke_test: 画面を使わず処理パイプラインの動作を確認する ]
# 処理: [ 1: 小さな検査用画像を作る, 2: 補正設定で処理する, 3: 大きさとモードを検査して結果を表示する ]
# 引数: [ ]
# 戻り値: [ ]
# 副作用: [ stdout: 成功メッセージを表示する ]
# エラー: [ AssertionError: 出力の大きさまたはモードが想定と異なる場合 ]
# }
def smoke_test() -> None:
    image = Image.new("RGBA", (64, 48), (120, 130, 140, 255)); image.putpixel((10, 10), (240, 20, 30, 255))
    settings = EnhanceSettings(contrast=25, highlights=-15, shadows=20, detail=20, blend_mode="Screen", opacity=65, passes=2)
    output = process_image(image, settings)
    assert output.size == image.size and output.mode == "RGBA"
    print("smoke test passed: pipeline produced", output.size, output.mode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="General-purpose image enhancement preview tool")
    parser.add_argument("--smoke-test", action="store_true", help="run a headless processing check")
    args = parser.parse_args()
    if args.smoke_test: smoke_test()
    else: App().mainloop()
