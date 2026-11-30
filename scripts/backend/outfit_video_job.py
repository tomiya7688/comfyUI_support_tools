"""GUIから渡された設定で、複数の動画の服装ワイルドカードを作って1つのファイルに書く。Tkinter非依存。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from scripts.backend.outfit_composition import build_composed_wildcard
from scripts.backend.outfit_video_pipeline import run_outfit_video_pipeline
from scripts.backend.outfit_video_runner import run_command


# {
#   責務: [OutfitVideoJob: 服装ワイルドカードを作る1回分の設定（動画・出力・モデルの場所・抽出の既定値）を保持する]
#   フィールド: [videos: 動画のパスの列, output: 書き出すワイルドカードのパス, workdir: フレームを書き出すフォルダ, ffmpeg・ffprobe: 実行ファイル, fps: 1秒あたりの抽出枚数, maximum: 抽出枚数の上限, threshold: 判定の最低確率, wd_dir・segformer_dir・fashionclip_dir: モデルのフォルダ]
#   副作用: [なし（保持のみ）]
#   エラー: [ValueError: 生成時の検査は validate_job で行う]
# }
@dataclass(frozen=True)
class OutfitVideoJob:
    videos: tuple[str, ...]
    output: Path
    workdir: Path
    wd_dir: Path
    segformer_dir: Path
    fashionclip_dir: str
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    fps: float = 1.0
    maximum: int = 60
    threshold: float = 0.3


# {
#   責務: [validate_job: 実行前に設定の不備（動画なし・フォルダなし・数値の範囲外）を見つける]
#   処理: [1: 動画が1つ以上あるか, 2: 数値（fps・上限・閾値）が範囲内か, 3: モデルのフォルダが存在するか（FashionCLIPは名前またはフォルダ）, 4: 不備を1つのメッセージにまとめて例外にする]
#   引数: [job: 検査する設定]
#   戻り値: [None]
#   エラー: [ValueError: 不備がある場合（理由を列挙する）]
# }
def validate_job(job: OutfitVideoJob) -> None:
    problems: list[str] = []
    if not job.videos:
        problems.append("動画が指定されていません")
    if job.fps <= 0:
        problems.append("1秒あたりの枚数は0より大きくしてください")
    if job.maximum < 1:
        problems.append("枚数の上限は1以上にしてください")
    if not 0 < job.threshold < 1:
        problems.append("閾値は0より大きく1未満にしてください")
    for label, folder in (("WD", job.wd_dir), ("SegFormer", job.segformer_dir)):
        if not folder.is_dir():
            problems.append(f"{label}のフォルダが見つかりません: {folder}")
    if problems:
        raise ValueError("; ".join(problems))


# {
#   責務: [merge_wildcards: 複数のワイルドカード行を、順序を無視した重複なしの1つにまとめる]
#   処理: [1: 行を順に見る, 2: 同じ服装（順不同）は最初の1つだけ残す, 3: 1行1服装で連結する]
#   引数: [texts: 各動画のワイルドカードテキストの列]
#   戻り値: [str: まとめた1行1服装のテキスト]
# }
def merge_wildcards(texts: Sequence[str]) -> str:
    seen: set[frozenset[str]] = set()
    lines: list[str] = []
    for text in texts:
        for raw in text.splitlines():
            if not raw.strip():
                continue
            key = frozenset(tag.strip() for tag in raw.split(",") if tag.strip())
            if key in seen:
                continue
            seen.add(key)
            lines.append(raw)
    return "".join(f"{line}\n" for line in lines)


# {
#   責務: [run_outfit_video_job: 設定の全動画から服装を作り、まとめて出力ファイルに書く]
#   処理: [1: 設定を検査する, 2: 動画ごとに全身の服装を作る（フレーム用のフォルダは動画ごとに分ける）, 3: 結果をまとめて重複を除く, 4: 出力ファイルに書く, 5: 行数を返す]
#   引数: [job: 設定, tag_image: 画像パスからタグ行を返す関数, run: 外部コマンドを実行する関数, log: 進みを知らせる関数]
#   戻り値: [int: 書き出した服装の行数]
#   エラー: [ValueError: 設定が不正な場合, CommandError: ffmpegなどが失敗した場合]
#   補足: [タグ付けと実行は引数で渡すため、テストでは偽物に置き換えられる]
# }
def run_outfit_video_job(
    job: OutfitVideoJob,
    *,
    tag_image: Callable[[Path], str],
    run: Callable[[Sequence[str]], str] = run_command,
    log: Callable[[str], None] = print,
) -> int:
    validate_job(job)
    texts: list[str] = []
    for index, video in enumerate(job.videos):
        log(f"[{index + 1}/{len(job.videos)}] {video}")
        video_workdir = job.workdir / f"video_{index:03d}"
        texts.append(
            run_outfit_video_pipeline(
                video,
                None,
                ffmpeg=job.ffmpeg,
                ffprobe=job.ffprobe,
                workdir=video_workdir,
                run=run,
                tag_image=tag_image,
                fps=job.fps,
                maximum=job.maximum,
            )
        )
    merged = merge_wildcards(texts)
    job.output.parent.mkdir(parents=True, exist_ok=True)
    job.output.write_text(merged, encoding="utf-8")
    count = len([line for line in merged.splitlines() if line.strip()])
    log(f"書き出し: {job.output}（{count}行）")
    return count


# {
#   責務: [build_default_tag_image: 設定のモデルを読み込み、フレームのタグ行を作る関数を返す]
#   処理: [1: WDで識別タグを読む関数を作る, 2: SegFormerの部位と、FashionCLIPの領域判定を組み立てる, 3: 2つを1フレームのタグ行にまとめる]
#   引数: [job: モデルの場所を含む設定]
#   戻り値: [Callable[[Path], str]: 画像パスからタグ行を返す関数]
#   副作用: [モデルを読み込む（初回に数百MBを読むことがある）]
#   補足: [GUIからは、この関数で作った tag_image を run_outfit_video_job に渡す]
# }
def build_default_tag_image(job: OutfitVideoJob) -> Callable[[Path], str]:
    from scripts.backend.fashionclip_scorer import FashionClipScorer
    from scripts.backend.outfit_frame_tags import make_frame_tag_image
    from scripts.backend.outfit_part_regions import make_parts_tag_image
    from scripts.backend.segformer_parsing import SegformerPartSegmenter
    from scripts.backend.wd_tagger import WdTagger

    wd = WdTagger(job.wd_dir, threshold=job.threshold)
    segmenter = SegformerPartSegmenter(job.segformer_dir)
    scorer = FashionClipScorer(job.fashionclip_dir)
    parts = make_parts_tag_image(
        lambda path: segmenter.segment(path),
        lambda path, box: scorer.region_tag_line(path, box, threshold=job.threshold),
    )
    return make_frame_tag_image(lambda path: wd.general_tags(path), parts)
