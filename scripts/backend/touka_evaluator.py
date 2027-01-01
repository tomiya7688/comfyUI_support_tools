from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image


# {
# 責務: [ ToukaEvaluator: Touka変換前後の画像差分と候補スコアを評価し履歴へ保存する ]
# フィールド: [ IMAGE_SUFFIXES: 評価対象の画像拡張子一覧 ]
# 処理: [ 1: 元画像と出力画像の変化量を求める, 2: 候補ランキングを読み込む, 3: 評価結果の辞書を作る, 4: 履歴ファイルへ保存する ]
# }
class ToukaEvaluator:
    """Evaluate Touka image changes and persist evaluation history."""

    IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

    # {
    # 責務: [ _metrics: 元画像と出力画像の変化量を数値化する ]
    # 処理: [ 1: 出力画像を元画像のサイズへ合わせる, 2: 両方をRGB配列にする, 3: 輝度と輪郭の差を求める, 4: 指標の辞書を返す ]
    # 引数: [ source: 元画像のパス, output: 出力画像のパス ]
    # 戻り値: [ metrics: 平均変化量・輝度の標準偏差・輪郭変化量の辞書 ]
    # }
    @staticmethod
    def _metrics(source: Path, output: Path) -> dict[str, float]:
        with Image.open(source).convert("RGB") as source_image, Image.open(output).convert("RGB") as output_image:
            output_image = output_image.resize(source_image.size)
            first = np.asarray(source_image, dtype=np.float32)
            second = np.asarray(output_image, dtype=np.float32)
        first_gray = first.mean(axis=2); second_gray = second.mean(axis=2)
        first_edge = np.abs(np.diff(first_gray, axis=0)).mean() + np.abs(np.diff(first_gray, axis=1)).mean()
        second_edge = np.abs(np.diff(second_gray, axis=0)).mean() + np.abs(np.diff(second_gray, axis=1)).mean()
        return {"mean_absolute_change": float(np.abs(second - first).mean()), "source_luminance_std": float(first_gray.std()), "output_luminance_std": float(second_gray.std()), "edge_change": float(second_edge - first_edge)}

    # {
    # 責務: [ evaluate_images: 元画像と出力画像の対応ペアを評価し、平均指標を返す ]
    # 処理: [ 1: 単一ファイルかフォルダかで対応ペアを集める, 2: 出力側の_enhanced付き同名ファイルを探す, 3: 各ペアの指標を求める, 4: 平均を返す（ペアが無ければ0）]
    # 引数: [ source: 元画像のファイルまたはフォルダ, output: 出力画像のファイルまたはフォルダ ]
    # 戻り値: [ metrics: image_countを含む平均指標の辞書 ]
    # }
    def evaluate_images(self, source: Path, output: Path) -> dict:
        pairs = []
        if source.is_file() and output.is_file(): pairs = [(source, output)]
        elif source.is_dir() and output.is_dir():
            for path in source.rglob("*"):
                if path.is_file() and path.suffix.lower() in self.IMAGE_SUFFIXES:
                    relative = path.relative_to(source); candidate = output / relative.with_name(relative.stem + "_enhanced" + relative.suffix)
                    if candidate.is_file(): pairs.append((path, candidate))
        values = [self._metrics(first, second) for first, second in pairs]
        if not values: return {"image_count": 0, "mean_absolute_change": 0.0, "source_luminance_std": 0.0, "output_luminance_std": 0.0, "edge_change": 0.0}
        return {"image_count": len(values), **{key: float(np.mean([item[key] for item in values])) for key in values[0]}}

    # {
    # 責務: [ evaluate_candidates: 候補ランキングの結果を集計する ]
    # 処理: [ 1: 候補ランキングまたはスコアのJSONを探す, 2: 最初に見つかったファイルを読む, 3: スコアと時間的安定性を集計する, 4: 件数・平均・最高値を返す ]
    # 引数: [ output: 出力フォルダ ]
    # 戻り値: [ summary: 候補数・平均スコア・最高スコア・平均時間安定性の辞書 ]
    # }
    def evaluate_candidates(self, output: Path) -> dict:
        paths = list(output.rglob("candidate_ranking.json")) + list(output.rglob("candidate_scores.json")) if output.is_dir() else []
        if not paths: return {"candidate_count": 0}
        entries = json.loads(paths[0].read_text(encoding="utf-8")); entries = entries if isinstance(entries, list) else []
        scores = [float(item.get("score", 0.0)) for item in entries if isinstance(item, dict)]
        stability = [float(item.get("temporal_shape_consistency", 0.0)) for item in entries if isinstance(item, dict)]
        return {"candidate_count": len(scores), "mean_score": float(np.mean(scores)) if scores else 0.0, "best_score": max(scores, default=0.0), "mean_temporal_stability": float(np.mean(stability)) if stability else 0.0}

    # {
    # 責務: [ evaluate: 画像と候補の評価結果を1件の記録にまとめる ]
    # 処理: [ 1: 時刻と設定値を含む基本情報を作る, 2: 画像の指標を加える, 3: 候補の指標を加える, 4: 記録を返す ]
    # 引数: [ source: 元画像のパス, output: 出力のパス, profile: 使用したプロファイル名, object_preset: 対象物のpreset名 ]
    # 戻り値: [ record: 評価記録の辞書 ]
    # }
    def evaluate(self, source: str, output: str, profile: str, object_preset: str) -> dict:
        source_path, output_path = Path(source), Path(output)
        result = {"timestamp": datetime.now().isoformat(timespec="seconds"), "profile": profile, "object_preset": object_preset, "source": str(source_path), "output": str(output_path)}
        result.update(self.evaluate_images(source_path, output_path)); result.update(self.evaluate_candidates(output_path)); return result

    # {
    # 責務: [ write_history: 評価記録を履歴ファイルへ追記し、最新の記録を書き換える ]
    # 処理: [ 1: 履歴フォルダを作る, 2: jsonlへ1行追記する, 3: latest.jsonを上書きする, 4: jsonlのパスを返す ]
    # 引数: [ history_dir: 履歴フォルダ, record: 評価記録 ]
    # 戻り値: [ path: 追記したjsonlのパス ]
    # 副作用: [ ファイル: 履歴のjsonlに追記し、latest.jsonを上書きする ]
    # }
    def write_history(self, history_dir: str, record: dict) -> Path:
        destination = Path(history_dir); destination.mkdir(parents=True, exist_ok=True); path = destination / "touka_evaluation.jsonl"
        with path.open("a", encoding="utf-8") as target: target.write(json.dumps(record, ensure_ascii=False) + "\n")
        (destination / "latest.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); return path
