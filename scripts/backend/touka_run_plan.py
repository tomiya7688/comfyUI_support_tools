"""東華エンハンサーの実行条件検証とコマンド組立をTkinter非依存で行う。"""

from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.shared.contracts.touka_enhancer_settings import ToukaEnhancerSettings

OBJECT_PRESET_LABELS = {
    "汎用": "generic",
    "服・衣類": "clothing",
    "布・タオル": "cloth",
    "シャツ・ブラウス": "shirt",
    "ブラジャー": "bra",
    "ショーツ・パンツ": "panties",
    "肌（輪郭優先）": "skin",
    "カーペット・ラグ": "carpet",
    "リボン・紐": "ribbon",
    "規則物体": "regular",
    "塊状物体": "solid",
}
TRANSPARENT_TARGET_PRESET_LABELS = {
    "自動推定": "auto",
    "薄い布": "thin_cloth",
    "Tシャツ": "t_shirt",
    "厚い布・毛布": "thick_cloth",
    "薄紙": "thin_paper",
    "透明フィルム": "clear_film",
}


# {
#   責務: [parse_preview_range: 入力欄の文字列からプレビューの開始秒と長さを数値にする]
#   処理: [1: 空欄を0として数値化する, 2: 数値にできない場合はValueErrorにする]
#   引数: [settings: 東華エンハンサーの設定値]
#   戻り値: [tuple[float, float]: (開始秒, プレビュー秒)]
#   エラー: [ValueError: 数値にできない場合]
# }
def parse_preview_range(settings: ToukaEnhancerSettings) -> tuple[float, float]:
    preview_start = float(settings.preview_start_seconds.strip() or "0")
    preview_seconds = float(settings.preview_seconds.strip() or "0")
    return preview_start, preview_seconds


# {
#   責務: [validate_run_request: 実行前の入力条件を検査し、最初に見つけた問題の説明を返す]
#   処理: [1: 入力の存在、出力先の指定、プレビュー範囲、候補全生成、フォルダ指定、参考画像フォルダの順に検査する, 2: 問題がなければNoneを返す]
#   引数: [settings: 東華エンハンサーの設定値, source_exists: 入力が存在するか, source_is_dir: 入力がフォルダか, reference_is_dir: 参考画像欄のパスがフォルダか, surface_reference_is_dir: 透過対象参考画像欄のパスがフォルダか]
#   戻り値: [str | None: ログへ出す問題の説明。問題がなければNone]
#   補足: [ファイルの有無は呼び出し側が調べて渡すため、この関数はI/Oをしない]
# }
def validate_run_request(
    settings: ToukaEnhancerSettings,
    *,
    source_exists: bool,
    source_is_dir: bool,
    reference_is_dir: bool,
    surface_reference_is_dir: bool,
) -> str | None:
    source = Path(settings.input_path)
    target = Path(settings.output_path)
    if not source_exists:
        return f"入力が見つかりません: {source}"
    if not settings.output_path.strip():
        return "出力先を指定してください"
    try:
        preview_start, preview_seconds = parse_preview_range(settings)
    except ValueError:
        return "開始秒・プレビュー秒には数値を入力してください"
    if preview_start < 0 or preview_seconds < 0:
        return "開始秒・プレビュー秒は0以上で指定してください"
    if settings.profile == "all" and target.suffix:
        return "候補全生成（all）の出力先はフォルダを指定してください"
    if settings.mode == "video" and source_is_dir and target.suffix:
        return "入力がフォルダの場合、出力先もフォルダを指定してください"
    if settings.reference_path.strip() and not reference_is_dir:
        return f"強調対象参考画像フォルダが見つかりません: {settings.reference_path}"
    if settings.surface_reference_path.strip() and not surface_reference_is_dir:
        return f"透過対象参考画像フォルダが見つかりません: {settings.surface_reference_path}"
    return None


# {
#   責務: [build_enhancer_command: 設定値から東華本体の起動コマンドを組み立てる]
#   処理: [1: 必須オプションを並べる, 2: 入力欄が空でないオプションだけ追加する, 3: 参考画像のノイズ除去が有効なら追加する]
#   引数: [settings: 東華エンハンサーの設定値, executable: 東華本体のパス文字列, preview_start: プレビュー開始秒, preview_seconds: プレビュー秒]
#   戻り値: [list[str]: 起動コマンドの引数列]
#   補足: [入力と出力はPathで正規化してから文字列にする。従来の組立と同じ順序を保つ]
# }
def build_enhancer_command(
    settings: ToukaEnhancerSettings,
    executable: str,
    preview_start: float,
    preview_seconds: float,
) -> list[str]:
    preset = OBJECT_PRESET_LABELS.get(settings.object_preset, "generic")
    surface_preset = TRANSPARENT_TARGET_PRESET_LABELS.get(settings.surface_preset, "auto")
    command = [
        executable,
        "--mode",
        settings.mode,
        "--profile",
        settings.profile,
        "--object-preset",
        preset,
        "--surface-preset",
        surface_preset,
        "--preview-start-seconds",
        str(preview_start),
        "--preview-seconds",
        str(preview_seconds),
        "--input",
        str(Path(settings.input_path)),
        "--output",
        str(Path(settings.output_path)),
    ]
    if settings.roi.strip():
        command.extend(["--roi", settings.roi.strip()])
    if settings.reference_path.strip():
        command.extend(["--reference-dir", settings.reference_path.strip()])
    if settings.surface_reference_path.strip():
        command.extend(["--surface-reference-dir", settings.surface_reference_path.strip()])
    if settings.denoise_references:
        command.append("--denoise-reference")
    return command


# {
#   責務: [resolve_history_dir: 評価履歴の保存先フォルダを決める]
#   処理: [評価用パスが空でなければそれを使い、空なら出力先配下のevaluation_historyを使う]
#   引数: [settings: 東華エンハンサーの設定値]
#   戻り値: [str: 評価履歴の保存先フォルダ]
# }
def resolve_history_dir(settings: ToukaEnhancerSettings) -> str:
    return settings.evaluation_path.strip() or str(
        Path(settings.output_path) / "evaluation_history"
    )
