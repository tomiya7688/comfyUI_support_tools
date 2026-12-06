from __future__ import annotations


# {
#   責務: [build_remux_command: 入力を再多重化して修復するffmpegコマンドを組み立てる純粋関数]
#   処理: [1: 全ストリームをcopyで対象にする, 2: +genptsでタイムスタンプを作り直す, 3: 組み立てたlistを返す]
#   引数: [input_file: 入力動画のパス, output_file: 出力先のパス]
#   戻り値: [list[str]: ffmpegへ渡すコマンドのlist]
#   補足: [ファイル入出力や実行を行わないため、テストやGUI以外からも使える]
# }
def build_remux_command(input_file: str, output_file: str) -> list[str]:
    return [
        "ffmpeg",
        "-y",
        "-err_detect",
        "ignore_err",
        "-i",
        input_file,
        "-map",
        "0",
        "-c",
        "copy",
        "-fflags",
        "+genpts",
        output_file,
    ]


# {
#   責務: [build_genpts_command: 破損フレームを捨てながらタイムスタンプを作り直すffmpegコマンドを組み立てる純粋関数]
#   処理: [1: 全ストリームをcopyで対象にする, 2: +genpts+discardcorruptを指定する, 3: 組み立てたlistを返す]
#   引数: [input_file: 入力動画のパス, output_file: 出力先のパス]
#   戻り値: [list[str]: ffmpegへ渡すコマンドのlist]
#   補足: [ファイル入出力や実行を行わないため、テストやGUI以外からも使える]
# }
def build_genpts_command(input_file: str, output_file: str) -> list[str]:
    return [
        "ffmpeg",
        "-y",
        "-err_detect",
        "ignore_err",
        "-i",
        input_file,
        "-map",
        "0",
        "-c",
        "copy",
        "-fflags",
        "+genpts+discardcorrupt",
        output_file,
    ]


# {
#   責務: [build_reencode_command: H.264/AACへ再エンコードして修復するffmpegコマンドを組み立てる純粋関数]
#   処理: [1: 映像をlibx264 fast crf23で変換する, 2: 音声をaac 128kで変換する, 3: 組み立てたlistを返す]
#   引数: [input_file: 入力動画のパス, output_file: 出力先のパス]
#   戻り値: [list[str]: ffmpegへ渡すコマンドのlist]
#   補足: [ファイル入出力や実行を行わないため、テストやGUI以外からも使える]
# }
def build_reencode_command(input_file: str, output_file: str) -> list[str]:
    return [
        "ffmpeg",
        "-y",
        "-err_detect",
        "ignore_err",
        "-i",
        input_file,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        output_file,
    ]
