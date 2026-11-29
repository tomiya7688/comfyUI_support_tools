"""動画からフレームを取り出し、タグ付けして服装ワイルドカードを作る一連の流れをTkinter非依存で行う。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from scripts.backend.outfit_video_frames import (
    collect_outfit_wildcard,
    frame_extract_command,
    sample_frame_times,
)


# {
#   責務: [probe_duration_command: 動画の長さを秒で出力するffprobeのコマンドを組み立てる]
#   処理: [format=durationだけを値として出力させる引数列を返す]
#   引数: [ffprobe: ffprobeの実行ファイル, video: 動画のパス]
#   戻り値: [list[str]: ffprobeの引数列]
# }
def probe_duration_command(ffprobe: str, video: str) -> list[str]:
    return [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        video,
    ]


# {
#   責務: [parse_duration: ffprobeの出力から動画の長さを数値にする]
#   処理: [1: 前後の空白を除いて数値にする, 2: 0より大きいことを確かめる]
#   引数: [text: ffprobeの標準出力]
#   戻り値: [float: 動画の長さ（秒）]
#   エラー: [ValueError: 数値にできない、または0以下の場合]
# }
def parse_duration(text: str) -> float:
    duration = float(text.strip())
    if duration <= 0:
        raise ValueError("duration must be positive")
    return duration


# {
#   責務: [run_outfit_video_pipeline: 動画から服装ワイルドカードを作る一連の処理を順に実行する]
#   処理: [1: 長さを調べる, 2: 等間隔の時刻を決める, 3: 各時刻のフレームを書き出す, 4: 各フレームをタグ付けする, 5: 結果を服装ワイルドカードにまとめる]
#   引数: [video: 動画のパス, count: 抽出する枚数, ffmpeg: ffmpegの実行ファイル, ffprobe: ffprobeの実行ファイル, workdir: フレームを書き出すフォルダ, run: コマンドを実行して標準出力を返す関数, tag_image: 画像のパスからタグ付け結果テキストを返す関数]
#   戻り値: [str: 1行1服装のワイルドカードテキスト]
#   エラー: [ValueError: 長さが不正、または枚数が1未満の場合]
#   補足: [実際のコマンド実行とタグ付けは引数で渡すため、テストでは偽物に置き換えられる]
# }
def run_outfit_video_pipeline(
    video: str,
    count: int,
    *,
    ffmpeg: str,
    ffprobe: str,
    workdir: Path,
    run: Callable[[Sequence[str]], str],
    tag_image: Callable[[Path], str],
) -> str:
    duration = parse_duration(run(probe_duration_command(ffprobe, video)))
    times = sample_frame_times(duration, count)
    workdir.mkdir(parents=True, exist_ok=True)
    tag_texts: list[str] = []
    for index, time_seconds in enumerate(times):
        frame_path = workdir / f"frame_{index:03d}.png"
        run(frame_extract_command(ffmpeg, video, time_seconds, str(frame_path)))
        tag_texts.append(tag_image(frame_path))
    return collect_outfit_wildcard(tag_texts)
