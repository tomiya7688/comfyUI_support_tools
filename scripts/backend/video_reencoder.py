from __future__ import annotations

import json
import subprocess
import re
from pathlib import Path

from .process_cpu_limiter import ProcessCpuLimiter


# {
# 責務: [ VideoReencoder: ffmpegによる動画の再エンコードコマンドを構築し実行する ]
# フィールド: [ CODECS: 指定名からffmpegのエンコーダ名への対応表 ]
# 処理: [ 1: ffprobeで動画情報を取得する, 2: 解像度から推奨設定を決める, 3: 再エンコードコマンドを組み立てて実行する ]
# }
class VideoReencoder:
    """動画の再エンコード用ffmpegコマンドを構築して実行する。"""

    CODECS = {"h264": "libx264", "h265": "libx265"}

    # {
    # 責務: [ duration_seconds: ffprobeで動画の再生時間を秒で取得する ]
    # 処理: [ 1: ffprobeをJSON出力で実行する, 2: format.durationを読み取る, 3: 秒数を返す ]
    # 引数: [ source: 対象動画のパス ]
    # 戻り値: [ seconds: 再生時間（秒） ]
    # エラー: [ CalledProcessError: ffprobeが失敗した場合 ]
    # }
    @staticmethod
    def duration_seconds(source: Path) -> float:
        result = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-print_format", "json", str(source)], capture_output=True, text=True, encoding="utf-8", check=True)
        return float(json.loads(result.stdout)["format"]["duration"])

    # {
    # 責務: [ probe_video: ffprobeで動画の幅・高さ・再生時間を取得する ]
    # 処理: [ 1: ffprobeでストリームと形式情報をJSON取得する, 2: 最初の映像ストリームを探す, 3: 幅・高さ・再生時間をまとめて返す ]
    # 引数: [ source: 対象動画のパス ]
    # 戻り値: [ metadata: width・height・durationを持つ辞書 ]
    # エラー: [ StopIteration: 映像ストリームがない場合 ]
    # }
    @staticmethod
    def probe_video(source: Path) -> dict[str, float | int]:
        """Read duration and first video-stream dimensions with ffprobe."""
        result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-print_format", "json", str(source)], capture_output=True, text=True, encoding="utf-8", check=True)
        data = json.loads(result.stdout); stream = next(item for item in data.get("streams", []) if item.get("codec_type") == "video")
        return {"width": int(stream.get("width", 0)), "height": int(stream.get("height", 0)), "duration": float(data.get("format", {}).get("duration", 0.0))}

    # {
    # 責務: [ recommend_settings: 元動画の高さから控えめな再エンコード設定を決める ]
    # 処理: [ 1: 高さを整数で取得する, 2: 2160以上・1440以上・1080以上・それ未満の順に判定する, 3: 対応する設定辞書を返す ]
    # 引数: [ metadata: 動画情報（heightを使う） ]
    # 戻り値: [ settings: codec・preset・max_height・crfを持つ辞書 ]
    # }
    @staticmethod
    def recommend_settings(metadata: dict[str, float | int]) -> dict[str, str | int]:
        """Recommend conservative encoder settings from source resolution."""
        height = int(metadata.get("height", 0))
        if height >= 2160: return {"codec": "h265", "preset": "slow", "max_height": 1080, "crf": 27}
        if height >= 1440: return {"codec": "h265", "preset": "medium", "max_height": 1080, "crf": 25}
        if height >= 1080: return {"codec": "h264", "preset": "medium", "max_height": 1080, "crf": 23}
        return {"codec": "h264", "preset": "fast", "max_height": 0, "crf": 22}

    # {
    # 責務: [ target_video_kbps: 目標サイズから映像ビットレートをkbpsで求める ]
    # 処理: [ 1: 目標MBを総ビット数に換算する, 2: 再生時間で割り音声分を引く, 3: 最低250kbpsに丸めて返す ]
    # 引数: [ target_mb: 目標ファイルサイズ（MB）, duration_seconds: 再生時間（秒）, audio_kbps: 音声ビットレート（kbps） ]
    # 戻り値: [ kbps: 映像ビットレート（kbps） ]
    # }
    @staticmethod
    def target_video_kbps(target_mb: float, duration_seconds: float, audio_kbps: int) -> int:
        return max(250, int(target_mb * 8000 / duration_seconds - audio_kbps))

    # {
    # 責務: [ build_command: 1本の動画を再エンコードするffmpegコマンドを組み立てる ]
    # 処理: [ 1: コーデックとプリセットを設定する, 2: 最大高さがあればscaleフィルタを追加する, 3: 目標サイズがあればビットレート指定、無ければCRF指定にする, 4: 音声と出力オプションを付けて返す ]
    # 引数: [ source: 入力動画, target: 出力先, settings: 再エンコード設定, duration_seconds: 再生時間（秒） ]
    # 戻り値: [ command: ffmpegの引数リスト ]
    # }
    def build_command(self, source: Path, target: Path, settings: dict, duration_seconds: float) -> list[str]:
        codec = self.CODECS[settings["codec"]]
        command = ["ffmpeg", "-y", "-i", str(source), "-c:v", codec, "-preset", settings["preset"]]
        if settings["max_height"] > 0:
            command.extend(["-vf", f"scale=-2:min(ih,{settings['max_height']})"])
        if settings["target_mb"] > 0:
            bitrate = self.target_video_kbps(settings["target_mb"], duration_seconds, settings["audio_kbps"])
            command.extend(["-b:v", f"{bitrate}k", "-maxrate", f"{bitrate}k", "-bufsize", f"{bitrate * 2}k"])
        else:
            command.extend(["-crf", str(settings["crf"])])
        return [*command, "-c:a", "aac", "-b:a", f"{settings['audio_kbps']}k", "-movflags", "+faststart", str(target)]

    # {
    # 責務: [ scene_timestamps: ffmpegのshowinfoでシーン切替の時刻を検出する ]
    # 処理: [ 1: 閾値を0.01から0.99の範囲に収める, 2: sceneフィルタ付きでffmpegを実行する, 3: stderrからpts_timeを抽出する, 4: 0.1秒を超える時刻を重複なしで昇順に返す ]
    # 引数: [ source: 対象動画, threshold: シーン検出の閾値 ]
    # 戻り値: [ timestamps: シーン切替時刻（秒）の昇順リスト ]
    # 副作用: [ プロセス: ffmpegを子プロセスとして実行する ]
    # }
    def scene_timestamps(self, source: Path, threshold: float) -> list[float]:
        """Return scene-change timestamps reported by ffmpeg showinfo."""
        threshold = min(0.99, max(0.01, float(threshold)))
        result = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(source), "-vf", f"select=gt(scene\\,{threshold}),showinfo", "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        return sorted(set(float(value) for value in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", result.stderr) if float(value) > 0.1))

    # {
    # 責務: [ build_segment_command: 1つのシーン区間を再エンコードするffmpegコマンドを組み立てる ]
    # 処理: [ 1: 区間長を0.1秒以上にして全体コマンドを作る, 2: 入力位置の前に開始時刻と区間長を挿入する, 3: 区間用コマンドを返す ]
    # 引数: [ source: 入力動画, target: 出力先, settings: 再エンコード設定, start: 区間開始秒, end: 区間終了秒 ]
    # 戻り値: [ command: ffmpegの引数リスト ]
    # }
    def build_segment_command(self, source: Path, target: Path, settings: dict, start: float, end: float) -> list[str]:
        """Build an encode command for one scene interval."""
        full = self.build_command(source, target, settings, max(0.1, end - start)); input_index = full.index("-i")
        return [*full[:1], "-y", "-ss", f"{start:.3f}", "-t", f"{max(0.1, end - start):.3f}", *full[input_index:]]

    # {
    # 責務: [ run: ffmpegコマンドを実行し出力行をログへ渡す ]
    # 処理: [ 1: ffmpegを標準出力付きで起動する, 2: CPUコア数の制限を適用する, 3: 出力行を空でなければログへ渡す, 4: 終了コードが0なら成功を返す ]
    # 引数: [ command: 実行するコマンド, cpu_cores: 使用CPUコア数（Noneなら制限なし）, log: 1行を受け取るログ関数 ]
    # 戻り値: [ success: 終了コードが0ならtrue ]
    # 副作用: [ プロセス: ffmpegを起動する ]
    # }
    def run(self, command: list[str], cpu_cores: int | None, log) -> bool:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        ProcessCpuLimiter.apply(process.pid, cpu_cores)
        for line in process.stdout or ():
            line = line.rstrip()
            if line:
                log(line)
        return process.wait() == 0
