"""動画から服装ワイルドカードを作るための、フレーム時刻・ffmpegコマンド・結果の統合をTkinter非依存で行う。"""

from __future__ import annotations

from collections.abc import Sequence

from scripts.backend.outfit_wildcard import build_outfit_wildcard


# {
#   責務: [sample_frame_times: 動画の長さから、等間隔に抽出する時刻を決める]
#   処理: [1: 長さと枚数を検査する, 2: 各区間の中央の時刻を求める, 3: 先頭と末尾のずれを避けるため区間の中央を使う]
#   引数: [duration: 動画の長さ（秒）, count: 抽出する枚数]
#   戻り値: [tuple[float, ...]: 昇順の抽出時刻（秒）]
#   エラー: [ValueError: durationが0以下、またはcountが1未満の場合]
#   補足: [乱数を使わないので、同じ入力なら常に同じ時刻になる]
# }
def sample_frame_times(duration: float, count: int) -> tuple[float, ...]:
    if duration <= 0:
        raise ValueError("duration must be positive")
    if count < 1:
        raise ValueError("count must be at least 1")
    step = duration / count
    return tuple((index + 0.5) * step for index in range(count))


# {
#   責務: [frame_extract_command: 指定時刻の1フレームをPNGとして書き出すffmpegコマンドを組み立てる]
#   処理: [-ss で時刻を指定し、-frames:v 1 で1枚だけ書き出す引数列を返す]
#   引数: [ffmpeg: ffmpegの実行ファイル, video: 動画のパス, time_seconds: 抽出時刻（秒）, output_path: 出力PNGのパス]
#   戻り値: [list[str]: ffmpegの引数列]
#   エラー: [ValueError: 時刻が負の場合]
# }
def frame_extract_command(
    ffmpeg: str, video: str, time_seconds: float, output_path: str
) -> list[str]:
    if time_seconds < 0:
        raise ValueError("time_seconds must not be negative")
    return [
        ffmpeg,
        "-y",
        "-ss",
        f"{time_seconds:.3f}",
        "-i",
        video,
        "-frames:v",
        "1",
        output_path,
    ]


# {
#   責務: [collect_outfit_wildcard: 複数フレームのタグ付け結果をまとめて服装ワイルドカードにする]
#   処理: [1: フレームごとのタグ行を改行で連結する, 2: build_outfit_wildcardへ渡して服装の一覧を得る]
#   引数: [tag_texts: フレームごとのタグ付け結果（1行1画像のテキスト）]
#   戻り値: [str: 1行1服装のワイルドカードテキスト。該当が無ければ空文字]
#   補足: [同じ服装はフレームをまたいでも1つにまとめる。タグ付け自体は呼び出し側が行う]
# }
def collect_outfit_wildcard(tag_texts: Sequence[str]) -> str:
    return build_outfit_wildcard("\n".join(text.rstrip("\n") for text in tag_texts))


# {
#   責務: [dense_frame_count: 動画の長さと1秒あたりの枚数から、抽出する枚数を決める]
#   処理: [1: 引数を検査する, 2: 長さに1秒あたりの枚数を掛けて切り捨てる, 3: 1枚以上で上限以下に収める]
#   引数: [duration: 動画の長さ（秒）, fps: 1秒あたりに抽出する枚数, maximum: 抽出する枚数の上限]
#   戻り値: [int: 抽出する枚数（1以上、maximum以下）]
#   エラー: [ValueError: durationが0以下、fpsが0以下、またはmaximumが1未満の場合]
#   補足: [長い動画でも上限で止まるため、タグ付けの回数が無制限に増えない]
# }
def dense_frame_count(duration: float, fps: float = 1.0, maximum: int = 60) -> int:
    if duration <= 0:
        raise ValueError("duration must be positive")
    if fps <= 0:
        raise ValueError("fps must be positive")
    if maximum < 1:
        raise ValueError("maximum must be at least 1")
    return max(1, min(maximum, int(duration * fps)))
