from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

# プリセットと設定ファイルで共有する保存キーの順序（従来の保存順と同じ）
PRESET_KEYS = (
    "mode",
    "profile",
    "object_preset",
    "surface_preset",
    "cpu_cores",
    "preview_seconds",
    "preview_start_seconds",
    "roi",
    "input_path",
    "output_path",
    "reference_path",
    "surface_reference_path",
    "evaluation_path",
    "dataset_preset_name",
    "denoise_references",
)


# {
#   責務: [ToukaEnhancerSettings: 東華エンハンサータブの保存対象設定をGUI非依存で表す]
#   フィールド: [mode: 処理モード, profile: 処理プロファイル, object_preset: 対象物プリセット名, surface_preset: 透明対象プリセット名, cpu_cores: CPUコア数の入力文字列, preview_seconds: プレビュー長(秒)の入力文字列, preview_start_seconds: プレビュー開始位置(秒)の入力文字列, roi: ROI指定文字列, input_path: 入力パス, output_path: 出力パス, reference_path: 参照画像パス, surface_reference_path: 表面参照画像パス, evaluation_path: 評価用パス, dataset_preset_name: データセットプリセット名, denoise_references: 参照画像のノイズ除去有無]
#   処理: [プリセットと設定ファイルのdictとの相互変換を行い、欠けた項目は現在値を使う]
#   補足: [既定値のうち文字列は従来のTk変数の初期値に合わせる。設定ファイル由来の既定値はないため空文字とする]
# }
@dataclass(frozen=True)
class ToukaEnhancerSettings:
    mode: str = "image"
    profile: str = "balanced"
    object_preset: str = "汎用"
    surface_preset: str = "自動推定"
    cpu_cores: str = ""
    preview_seconds: str = "5"
    preview_start_seconds: str = "0"
    roi: str = ""
    input_path: str = ""
    output_path: str = ""
    reference_path: str = ""
    surface_reference_path: str = ""
    evaluation_path: str = ""
    dataset_preset_name: str = ""
    denoise_references: bool = False

    # {
    #   責務: [from_preset: 保存済みdictから設定値を作る]
    #   処理: [1: 各保存キーの値を読む, 2: 文字列または真偽値だけを採用する, 3: 採用しなかったキーは引数currentの値を使う]
    #   引数: [values: 保存済みのdict, current: 現在の設定値]
    #   戻り値: [ToukaEnhancerSettings: 復元した設定値]
    #   補足: [従来の設定ファイル読込と同じく、str/bool以外の値は無視する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: ToukaEnhancerSettings
    ) -> ToukaEnhancerSettings:
        updates: dict[str, object] = {}
        for key in PRESET_KEYS:
            value = values.get(key)
            if isinstance(value, (str, bool)):
                updates[key] = value
        return replace(current, **updates)

    # {
    #   責務: [to_preset: 設定値を保存用のdictへ変換する]
    #   処理: [従来の保存キー・順序・型のままdictを作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict[str, object]: 保存用のdict]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "profile": self.profile,
            "object_preset": self.object_preset,
            "surface_preset": self.surface_preset,
            "cpu_cores": self.cpu_cores,
            "preview_seconds": self.preview_seconds,
            "preview_start_seconds": self.preview_start_seconds,
            "roi": self.roi,
            "input_path": self.input_path,
            "output_path": self.output_path,
            "reference_path": self.reference_path,
            "surface_reference_path": self.surface_reference_path,
            "evaluation_path": self.evaluation_path,
            "dataset_preset_name": self.dataset_preset_name,
            "denoise_references": self.denoise_references,
        }
