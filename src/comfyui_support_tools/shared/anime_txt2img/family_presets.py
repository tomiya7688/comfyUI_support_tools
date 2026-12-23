"""Anime Txt2Img の model family preset データ（prompt 方針・推奨設定・ライセンス表記）。

family ごとの差分を不変データとして保持し、UI や処理本体へ hard-code しない。
数値・タグ・ライセンスは初期値であり、各モデルカードでの確認は未確認のまま残す。
"""

from __future__ import annotations

from dataclasses import dataclass

# family の安定ID。LoRA 互換判定や明示指定の参照に使う。
FAMILY_ANIMAGINE_XL_4 = "animagine_xl_4"
FAMILY_ILLUSTRIOUS_XL_2 = "illustrious_xl_v2"
FAMILY_NOOBAI_XL = "noobai_xl"
FAMILY_GENERIC_NATURAL_LANGUAGE = "generic_natural_language"

# 品質タグを prompt の先頭（prefix）に置くか末尾（suffix）に置くかの指定。
QUALITY_POSITION_PREFIX = "prefix"
QUALITY_POSITION_SUFFIX = "suffix"
QUALITY_POSITIONS = frozenset({QUALITY_POSITION_PREFIX, QUALITY_POSITION_SUFFIX})

# preset の数値・タグがモデルカードで確認済みでないことを示す状態値。
STATUS_INITIAL_UNVERIFIED = "initial_unverified"


# {
#   責務: [AnimeFamilyPreset: 1つのmodel familyのprompt方針・推奨設定・ライセンス表記を不変データとして保持する]
#   フィールド: [
#     family_id: 安定ID（LoRA互換や明示指定の参照に使う）
#     display_name: 表示名
#     lineage: 系統の説明
#     native_resolution: ネイティブ解像度（幅, 高さ）
#     quality_tags: 品質タグ（quality_positionの側に置く）
#     quality_position: 品質タグの位置（prefix / suffix）
#     negative_base_tags: family既定のnegativeタグ
#     rating_tags: 使えるratingタグ（空ならrating非対応）
#     natural_language_supported: 自然文promptを受け付けるか
#     cfg_range: 推奨CFGの範囲（最小, 最大）
#     steps_range: 推奨ステップ数の範囲（最小, 最大）
#     recommended_sampler: 推奨サンプラー名
#     license_text: ライセンス表記（モデルカードで要確認）
#     data_status: 数値・タグの確認状態
#   ]
#   処理: [
#     1: family_idと表示名が空でないか検証する
#     2: quality_positionがprefixかsuffixか検証する
#     3: 解像度・CFG・ステップ数の範囲が妥当か検証する
#   ]
#   エラー: [ValueError: 空のID、未知の品質タグ位置、不正な範囲の場合]
# }
@dataclass(frozen=True)
class AnimeFamilyPreset:
    family_id: str
    display_name: str
    lineage: str
    native_resolution: tuple[int, int]
    quality_tags: tuple[str, ...]
    quality_position: str
    negative_base_tags: tuple[str, ...]
    rating_tags: tuple[str, ...]
    natural_language_supported: bool
    cfg_range: tuple[float, float]
    steps_range: tuple[int, int]
    recommended_sampler: str
    license_text: str
    data_status: str = STATUS_INITIAL_UNVERIFIED

    # {
    #   責務: [__post_init__: 生成直後にpresetの必須値と範囲を検証する]
    #   処理: [
    #     1: family_idと表示名が空でないか検証する
    #     2: quality_positionが既知の値か検証する
    #     3: ネイティブ解像度が正の値か検証する
    #     4: CFGとステップ数の範囲が最小≤最大か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 検証に失敗した場合]
    # }
    def __post_init__(self) -> None:
        if not self.family_id.strip() or not self.display_name.strip():
            raise ValueError("family_id と display_name は空にできません")
        if self.quality_position not in QUALITY_POSITIONS:
            raise ValueError(f"未知の quality_position です: {self.quality_position}")
        width, height = self.native_resolution
        if width <= 0 or height <= 0:
            raise ValueError("native_resolution は正の値で指定してください")
        cfg_min, cfg_max = self.cfg_range
        if not 0 < cfg_min <= cfg_max:
            raise ValueError("cfg_range は 0 < 最小 <= 最大 で指定してください")
        steps_min, steps_max = self.steps_range
        if not 0 < steps_min <= steps_max:
            raise ValueError("steps_range は 0 < 最小 <= 最大 で指定してください")


# 登録順は routing の既定の候補順になるため、意味を持たせる。
FAMILY_PRESETS: tuple[AnimeFamilyPreset, ...] = (
    AnimeFamilyPreset(
        family_id=FAMILY_ANIMAGINE_XL_4,
        display_name="Animagine XL 4.0",
        lineage="SDXL系anime専用retrain",
        native_resolution=(1024, 1024),
        quality_tags=("masterpiece", "high score", "great score", "absurdres"),
        quality_position=QUALITY_POSITION_PREFIX,
        negative_base_tags=(
            "lowres",
            "bad anatomy",
            "bad hands",
            "text",
            "error",
            "missing fingers",
            "extra digit",
            "fewer digits",
            "cropped",
            "worst quality",
            "low quality",
            "jpeg artifacts",
            "signature",
            "watermark",
            "username",
            "blurry",
        ),
        rating_tags=("rating:general", "rating:sensitive", "rating:nsfw", "rating:explicit"),
        natural_language_supported=False,
        cfg_range=(4.0, 6.0),
        steps_range=(20, 30),
        recommended_sampler="euler_ancestral",
        license_text="CreativeML Open RAIL++-M（Issue記載。モデルカードで要確認）",
    ),
    AnimeFamilyPreset(
        family_id=FAMILY_ILLUSTRIOUS_XL_2,
        display_name="Illustrious XL v2",
        lineage="SDXL系anime（広いillustration派生エコシステム）",
        native_resolution=(1024, 1024),
        quality_tags=("masterpiece", "best quality", "very aesthetic", "absurdres"),
        quality_position=QUALITY_POSITION_PREFIX,
        negative_base_tags=(
            "lowres",
            "bad anatomy",
            "bad hands",
            "text",
            "error",
            "missing fingers",
            "worst quality",
            "low quality",
            "jpeg artifacts",
            "signature",
            "watermark",
            "blurry",
        ),
        rating_tags=(
            "rating:general",
            "rating:sensitive",
            "rating:questionable",
            "rating:explicit",
        ),
        natural_language_supported=False,
        cfg_range=(4.0, 7.0),
        steps_range=(20, 30),
        recommended_sampler="euler_ancestral",
        license_text="要確認（モデルカードで確認）",
    ),
    AnimeFamilyPreset(
        family_id=FAMILY_NOOBAI_XL,
        display_name="NoobAI XL",
        lineage="Illustrious由来。Danbooru/e621タグ知識を持つ",
        native_resolution=(1024, 1024),
        quality_tags=("masterpiece", "best quality", "newest", "absurdres", "highres"),
        quality_position=QUALITY_POSITION_PREFIX,
        negative_base_tags=(
            "lowres",
            "bad anatomy",
            "bad hands",
            "text",
            "error",
            "missing fingers",
            "worst quality",
            "low quality",
            "jpeg artifacts",
            "signature",
            "watermark",
            "blurry",
        ),
        rating_tags=(
            "rating:general",
            "rating:sensitive",
            "rating:questionable",
            "rating:explicit",
        ),
        natural_language_supported=False,
        cfg_range=(4.0, 6.0),
        steps_range=(20, 30),
        recommended_sampler="euler_ancestral",
        license_text="version / model card 単位で要確認",
    ),
    AnimeFamilyPreset(
        family_id=FAMILY_GENERIC_NATURAL_LANGUAGE,
        display_name="汎用・自然文 prompt",
        lineage="タグ体系に依存しない汎用T2I",
        native_resolution=(1024, 1024),
        quality_tags=(),
        quality_position=QUALITY_POSITION_SUFFIX,
        negative_base_tags=("low quality", "blurry"),
        rating_tags=(),
        natural_language_supported=True,
        cfg_range=(4.0, 8.0),
        steps_range=(20, 30),
        recommended_sampler="euler",
        license_text="使用モデルごとに要確認",
    ),
)


# {
#   責務: [list_family_ids: 登録済みfamilyのIDを登録順に返す]
#   処理: [
#     1: 登録済みpresetからfamily_idを順に取り出す
#     2: 登録順のタプルとして返す
#   ]
#   引数: []
#   戻り値: [タプル: 登録順のfamily_id]
# }
def list_family_ids() -> tuple[str, ...]:
    return tuple(preset.family_id for preset in FAMILY_PRESETS)


# {
#   責務: [get_family_preset: family_idから登録済みのpresetを取得する]
#   処理: [
#     1: 登録済みpresetをfamily_idで探す
#     2: 見つからない場合はValueErrorにする
#   ]
#   引数: [family_id: 取得するfamilyの安定ID]
#   戻り値: [AnimeFamilyPreset: 一致したpreset]
#   エラー: [ValueError: 未登録のfamily_idの場合]
# }
def get_family_preset(family_id: str) -> AnimeFamilyPreset:
    for preset in FAMILY_PRESETS:
        if preset.family_id == family_id:
            return preset
    raise ValueError(f"未登録の family_id です: {family_id}")
