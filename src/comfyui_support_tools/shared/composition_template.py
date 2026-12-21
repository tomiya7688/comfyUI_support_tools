"""構図テンプレート（CompositionTemplate）の正規化・保存形式・再利用時の適用を行う純粋ロジック。

画像解析は行わず、入力された数値データ（正規化座標）だけを扱う。
内容・絵柄・色・キャラクター固有情報はテンプレートに含めず、保存・読込の両方で拒否する。
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, replace

# テンプレートの保存形式のバージョン
SCHEMA_VERSION = 1
# 主題・領域の役割（構図上の役割だけを表す）
SUBJECT_ROLES: tuple[str, ...] = (
    "main_subject",
    "supporting_subject",
    "foreground_element",
    "background_element",
    "text_area",
    "empty_space",
)
# 奥行きの層
DEPTH_LAYERS: tuple[str, ...] = ("foreground", "midground", "background")
# 向いている方向
FACING_DIRECTIONS: tuple[str, ...] = ("left", "right", "front", "back")
# 構図上の寄り（ショットサイズ）
SHOT_TYPES: tuple[str, ...] = (
    "extreme_close_up",
    "close_up",
    "bust",
    "waist",
    "full_body",
    "wide",
    "extreme_wide",
)
# カメラの角度
CAMERA_ANGLES: tuple[str, ...] = ("eye_level", "low", "high", "birds_eye", "worms_eye")
# テンプレートの抽出元の種類
PROVENANCE_KINDS: tuple[str, ...] = ("manual_trace", "numeric_input", "auto_extract", "assisted")
# 別のアスペクト比へ適用する方式（stretchは禁止のため含めない）
ADAPTATION_POLICIES: tuple[str, ...] = ("crop", "fit")
# テンプレート直下で許可するキー（保存形式の正本）
TEMPLATE_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "aspect_ratio",
        "shot_type",
        "camera_angle",
        "horizon",
        "vanishing_points",
        "regions",
        "confidence",
        "extraction_provenance",
    }
)
# 領域内で許可するキー
REGION_KEYS: frozenset[str] = frozenset(
    {
        "role",
        "bbox",
        "depth_layer",
        "depth_order",
        "facing_direction",
        "attention_weight",
        "relative_scale",
        "pose_keypoints",
    }
)
# 構図以外の情報を表すキー（保存・読込の両方で拒否する）
FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "identity",
        "character_id",
        "character_name",
        "style",
        "artist",
        "color",
        "colors",
        "palette",
        "clothing",
        "texture",
        "object_appearance",
        "source_object",
    }
)
# 浮動小数点の比較に使う許容誤差
_EPSILON = 1e-9


# {
# 責務: [ _is_finite_number: 値がbool以外の有限な数値かを判定する ]
# 処理: [ 1: boolを除外する, 2: intまたはfloatかを確認する, 3: 有限値かを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 有限な数値ならTrue ]
# }
def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
# 責務: [ _check_unit: 値が有限な数値で0〜1の範囲かを検証する ]
# 処理: [ 1: 有限な数値かを確認する, 2: 0〜1の範囲かを確認する ]
# 引数: [ name: エラー表示用の項目名, value: 検証する値 ]
# 戻り値: [ float: 検証済みの値 ]
# エラー: [ ValueError: 数値でない、または範囲外の場合 ]
# }
def _check_unit(name: str, value: object) -> float:
    if not _is_finite_number(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name}は0〜1の数値で指定してください: {value}")
    return float(value)


# {
# 責務: [ _check_positive: 値が有限な正の数値かを検証する ]
# 処理: [ 1: 有限な数値かを確認する, 2: 0より大きいかを確認する ]
# 引数: [ name: エラー表示用の項目名, value: 検証する値 ]
# 戻り値: [ float: 検証済みの値 ]
# エラー: [ ValueError: 数値でない、または0以下の場合 ]
# }
def _check_positive(name: str, value: object) -> float:
    if not _is_finite_number(value) or value <= 0:
        raise ValueError(f"{name}は0より大きい数値で指定してください: {value}")
    return float(value)


# {
# 責務: [ _check_choice: 値が許可された選択肢のいずれかかを検証する ]
# 処理: [ 1: Noneを許可する場合は通す, 2: 選択肢に含まれるかを確認する ]
# 引数: [ name: エラー表示用の項目名, value: 検証する値, choices: 許可する値の一覧, allow_none: Noneを許可するか ]
# 戻り値: [ object: 検証済みの値 ]
# エラー: [ ValueError: 選択肢に無い場合 ]
# }
def _check_choice(name: str, value: object, choices: tuple[str, ...], allow_none: bool) -> object:
    if value is None and allow_none:
        return None
    if value not in choices:
        raise ValueError(f"{name}は{choices}のいずれかで指定してください: {value}")
    return value


# {
# 責務: [ _check_bbox: 正規化された軸平行の範囲（x0, y0, x1, y1）を検証する ]
# 処理: [ 1: 4要素の列かを確認する, 2: 各値が0〜1の数値かを確認する, 3: x0<x1かつy0<y1かを確認する ]
# 引数: [ bbox: 正規化された範囲 ]
# 戻り値: [ tuple[float, float, float, float]: 検証済みの範囲 ]
# エラー: [ ValueError: 形式が不正、範囲外、または面積が0以下の場合 ]
# }
def _check_bbox(bbox: object) -> tuple[float, float, float, float]:
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError("bboxは [x0, y0, x1, y1] の4要素で指定してください")
    x0, y0, x1, y1 = (_check_unit("bbox", v) for v in bbox)
    if not (x0 < x1 and y0 < y1):
        raise ValueError(f"bboxは x0<x1 かつ y0<y1 で指定してください: {bbox}")
    return (x0, y0, x1, y1)


# {
# 責務: [ _check_pose: 任意の姿勢キーポイントの列を検証して不変のtupleにする ]
# 処理: [ 1: 列かを確認する, 2: 各要素が [名前, x, y] かを確認する, 3: 座標が0〜1かを確認する ]
# 引数: [ keypoints: [名前, x, y] の列 ]
# 戻り値: [ tuple[tuple[str, float, float], ...]: 検証済みのキーポイント ]
# エラー: [ ValueError: 形式・名前・座標が不正な場合 ]
# }
def _check_pose(keypoints: object) -> tuple[tuple[str, float, float], ...]:
    if not isinstance(keypoints, (list, tuple)):
        raise ValueError("pose_keypointsは列で指定してください")
    checked: list[tuple[str, float, float]] = []
    for item in keypoints:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise ValueError("pose_keypointsの各要素は [名前, x, y] で指定してください")
        name, x, y = item
        if not isinstance(name, str) or not name:
            raise ValueError("キーポイント名は空でない文字列で指定してください")
        checked.append((name, _check_unit("pose x", x), _check_unit("pose y", y)))
    return tuple(checked)


# {
# 責務: [ _reject_unknown_keys: 許可されていないキーを拒否し、構図以外の情報を明示的に弾く ]
# 処理: [ 1: 各キーが許可一覧にあるかを確認する, 2: 禁止キーなら構図以外の情報として拒否する, 3: それ以外の未知キーは未知として拒否する ]
# 引数: [ data: 検査するdict, allowed: 許可するキーの集合, label: エラー表示用の名称 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 未知または禁止されたキーがある場合 ]
# }
def _reject_unknown_keys(data: Mapping, allowed: frozenset[str], label: str) -> None:
    for key in sorted(str(k) for k in data):
        if key in allowed:
            continue
        if key in FORBIDDEN_KEYS:
            raise ValueError(f"{label}に構図以外の情報は含められません: {key}")
        raise ValueError(f"{label}に未知のキーがあります: {key}")


# {
# 責務: [ SubjectRegion: 構図上の役割を持つ領域を正規化座標で保持する不変の値 ]
# フィールド: [ role: 役割（SUBJECT_ROLES）, bbox: 正規化された範囲 [x0, y0, x1, y1], depth_layer: 奥行きの層（任意）, depth_order: 奥行きの順（0が最前面、任意）, facing_direction: 向き（任意）, attention_weight: 注目度 0〜1（任意）, relative_scale: 画面に対する相対的な大きさ（任意）, pose_keypoints: 姿勢キーポイント [名前, x, y] の列（任意） ]
# 処理: [ 1: 役割と範囲を検証する, 2: 任意項目の範囲を検証する, 3: 列を不変のtupleにする ]
# 補足: [ 座標は0〜1の正規化座標で、左上が原点。解像度に依存しない ]
# }
@dataclass(frozen=True)
class SubjectRegion:
    role: str
    bbox: tuple[float, float, float, float]
    depth_layer: str | None = None
    depth_order: int | None = None
    facing_direction: str | None = None
    attention_weight: float | None = None
    relative_scale: float | None = None
    pose_keypoints: tuple[tuple[str, float, float], ...] = ()

    # {
    # 責務: [ __post_init__: 生成直後の領域の整合性を検証し、列を不変のtupleにする ]
    # 処理: [ 1: 役割を確認する, 2: 範囲を確認する, 3: 任意項目を確認する, 4: キーポイントを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかの項目が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        _check_choice("role", self.role, SUBJECT_ROLES, allow_none=False)
        object.__setattr__(self, "bbox", _check_bbox(self.bbox))
        _check_choice("depth_layer", self.depth_layer, DEPTH_LAYERS, allow_none=True)
        _check_choice("facing_direction", self.facing_direction, FACING_DIRECTIONS, allow_none=True)
        if self.depth_order is not None and (
            isinstance(self.depth_order, bool)
            or not isinstance(self.depth_order, int)
            or self.depth_order < 0
        ):
            raise ValueError("depth_orderは0以上の整数またはNoneで指定してください")
        if self.attention_weight is not None:
            _check_unit("attention_weight", self.attention_weight)
        if self.relative_scale is not None:
            _check_positive("relative_scale", self.relative_scale)
        object.__setattr__(self, "pose_keypoints", _check_pose(self.pose_keypoints))


# {
# 責務: [ CompositionTemplate: 内容や絵柄を含まず、画面設計だけを正規化座標で保持する不変のテンプレート ]
# フィールド: [ aspect_ratio: 幅÷高さ（正の数）, confidence: 抽出の信頼度 0〜1, extraction_provenance: 抽出元の種類, shot_type: 寄り（任意）, camera_angle: カメラ角度（任意）, horizon: 地平線のy座標（0〜1が画面内、範囲外も可、任意）, vanishing_points: 消失点 (x, y) の列（範囲外も可）, regions: SubjectRegion の列 ]
# 処理: [ 1: 各項目の範囲と選択肢を検証する, 2: 主題が1つ以下かを確認する, 3: 列を不変のtupleにする ]
# 補足: [ 主題はmain_subjectの役割で最大1つ。foreground/background等の一覧は役割と奥行きの層から導く ]
# }
@dataclass(frozen=True)
class CompositionTemplate:
    aspect_ratio: float
    confidence: float
    extraction_provenance: str
    shot_type: str | None = None
    camera_angle: str | None = None
    horizon: float | None = None
    vanishing_points: tuple[tuple[float, float], ...] = ()
    regions: tuple[SubjectRegion, ...] = ()

    # {
    # 責務: [ __post_init__: 生成直後のテンプレートの整合性を検証し、列を不変のtupleにする ]
    # 処理: [ 1: アスペクト比と信頼度を確認する, 2: 抽出元と選択肢を確認する, 3: 地平線と消失点を確認する, 4: 領域の型と主題の数を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかの項目が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "aspect_ratio", _check_positive("aspect_ratio", self.aspect_ratio))
        object.__setattr__(self, "confidence", _check_unit("confidence", self.confidence))
        _check_choice(
            "extraction_provenance",
            self.extraction_provenance,
            PROVENANCE_KINDS,
            allow_none=False,
        )
        _check_choice("shot_type", self.shot_type, SHOT_TYPES, allow_none=True)
        _check_choice("camera_angle", self.camera_angle, CAMERA_ANGLES, allow_none=True)
        if self.horizon is not None and not _is_finite_number(self.horizon):
            raise ValueError(f"horizonは有限な数値またはNoneで指定してください: {self.horizon}")
        object.__setattr__(
            self,
            "vanishing_points",
            tuple(_check_point("vanishing_points", vp) for vp in self.vanishing_points),
        )
        regions = tuple(self.regions)
        if not all(isinstance(region, SubjectRegion) for region in regions):
            raise ValueError("regionsはSubjectRegionの列で指定してください")
        if sum(region.role == "main_subject" for region in regions) > 1:
            raise ValueError("main_subjectは1つまでです")
        object.__setattr__(self, "regions", regions)


# {
# 責務: [ _check_point: 消失点の (x, y) が有限な数値の組かを検証する ]
# 処理: [ 1: 2要素の列かを確認する, 2: 各値が有限な数値かを確認する ]
# 引数: [ name: エラー表示用の項目名, point: 検証する (x, y) ]
# 戻り値: [ tuple[float, float]: 検証済みの点 ]
# エラー: [ ValueError: 形式が不正、または有限でない場合 ]
# }
def _check_point(name: str, point: object) -> tuple[float, float]:
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name}の各要素は [x, y] で指定してください")
    x, y = point
    if not _is_finite_number(x) or not _is_finite_number(y):
        raise ValueError(f"{name}の座標は有限な数値で指定してください: {point}")
    return (float(x), float(y))


# {
# 責務: [ normalize_box: ピクセル単位の範囲を元画像の大きさで割り、0〜1の正規化座標へ変換する ]
# 処理: [ 1: 元画像の大きさが1以上の整数かを確認する, 2: 範囲が元画像の内側で面積が正かを確認する, 3: 各値を元画像の大きさで割る ]
# 引数: [ x0: 左端のpx, y0: 上端のpx, x1: 右端のpx, y1: 下端のpx, source_width: 元画像の横幅px, source_height: 元画像の縦幅px ]
# 戻り値: [ tuple[float, float, float, float]: 正規化された範囲 [x0, y0, x1, y1] ]
# エラー: [ ValueError: 元画像の大きさが不正、または範囲が元画像の外・面積0の場合 ]
# 補足: [ 同じ構図を別解像度の画像から取り出しても、同じ正規化座標になる ]
# }
def normalize_box(
    x0: float, y0: float, x1: float, y1: float, source_width: int, source_height: int
) -> tuple[float, float, float, float]:
    for name, value in (("source_width", source_width), ("source_height", source_height)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name}は1以上の整数で指定してください")
    if not all(_is_finite_number(v) for v in (x0, y0, x1, y1)):
        raise ValueError("範囲の座標は有限な数値で指定してください")
    if not (0 <= x0 < x1 <= source_width and 0 <= y0 < y1 <= source_height):
        raise ValueError("範囲は元画像の内側で、面積が正になるように指定してください")
    return (x0 / source_width, y0 / source_height, x1 / source_width, y1 / source_height)


# {
# 責務: [ aspect_ratio_of: 画像の大きさから幅÷高さのアスペクト比を求める ]
# 処理: [ 1: 幅と高さが1以上の整数かを確認する, 2: 幅÷高さを返す ]
# 引数: [ width: 横幅px, height: 縦幅px ]
# 戻り値: [ float: 幅÷高さ ]
# エラー: [ ValueError: 幅または高さが1未満の場合 ]
# }
def aspect_ratio_of(width: int, height: int) -> float:
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name}は1以上の整数で指定してください")
    return width / height


# {
# 責務: [ main_subject_region: テンプレート内の主題領域を返す ]
# 処理: [ 1: 役割がmain_subjectの領域を探す, 2: 見つかった領域を返す（無ければNone） ]
# 引数: [ template: 対象のテンプレート ]
# 戻り値: [ SubjectRegion | None: 主題領域、無ければNone ]
# }
def main_subject_region(template: CompositionTemplate) -> SubjectRegion | None:
    for region in template.regions:
        if region.role == "main_subject":
            return region
    return None


# {
# 責務: [ _region_to_dict: 領域を保存形式のdictへ変換する ]
# 処理: [ 1: 範囲を列へ変換する, 2: キーポイントを列へ変換する, 3: 固定のキーで並べたdictを返す ]
# 引数: [ region: 変換する領域 ]
# 戻り値: [ dict: 保存形式の領域 ]
# }
def _region_to_dict(region: SubjectRegion) -> dict:
    return {
        "role": region.role,
        "bbox": list(region.bbox),
        "depth_layer": region.depth_layer,
        "depth_order": region.depth_order,
        "facing_direction": region.facing_direction,
        "attention_weight": region.attention_weight,
        "relative_scale": region.relative_scale,
        "pose_keypoints": [[name, x, y] for name, x, y in region.pose_keypoints],
    }


# {
# 責務: [ template_to_dict: テンプレートを保存形式のdictへ変換する ]
# 処理: [ 1: 領域を保存形式へ変換する, 2: 構図の項目だけを固定のキーで並べたdictを返す ]
# 引数: [ template: 変換するテンプレート ]
# 戻り値: [ dict: 保存形式のテンプレート（構図以外の情報は含まない） ]
# }
def template_to_dict(template: CompositionTemplate) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "aspect_ratio": template.aspect_ratio,
        "shot_type": template.shot_type,
        "camera_angle": template.camera_angle,
        "horizon": template.horizon,
        "vanishing_points": [[x, y] for x, y in template.vanishing_points],
        "regions": [_region_to_dict(region) for region in template.regions],
        "confidence": template.confidence,
        "extraction_provenance": template.extraction_provenance,
    }


# {
# 責務: [ _region_from_dict: 保存形式の領域dictからSubjectRegionを作る ]
# 処理: [ 1: dictかと許可キーを確認する, 2: 必須の役割と範囲を取り出す, 3: 任意項目を取り出して検証付きで生成する ]
# 引数: [ data: 保存形式の領域dict ]
# 戻り値: [ SubjectRegion: 生成した領域 ]
# エラー: [ ValueError: 形式が不正、禁止キー・未知キーがある、または必須項目が無い場合 ]
# }
def _region_from_dict(data: object) -> SubjectRegion:
    if not isinstance(data, Mapping):
        raise ValueError("regionsの各要素はdictで指定してください")
    _reject_unknown_keys(data, REGION_KEYS, "領域")
    for key in ("role", "bbox"):
        if key not in data:
            raise ValueError(f"領域の{key}は必須です")
    return SubjectRegion(
        role=data["role"],
        bbox=data["bbox"],
        depth_layer=data.get("depth_layer"),
        depth_order=data.get("depth_order"),
        facing_direction=data.get("facing_direction"),
        attention_weight=data.get("attention_weight"),
        relative_scale=data.get("relative_scale"),
        pose_keypoints=data.get("pose_keypoints", []),
    )


# {
# 責務: [ template_from_dict: 保存形式のdictからCompositionTemplateを作る ]
# 処理: [ 1: dictとschema_versionを確認する, 2: 許可キーと禁止キーを確認する, 3: 必須項目を確認する, 4: 領域を生成して検証付きでテンプレートを作る ]
# 引数: [ data: 保存形式のdict ]
# 戻り値: [ CompositionTemplate: 生成したテンプレート ]
# エラー: [ ValueError: 形式が不正、schema_versionが未対応、禁止キー・未知キーがある、または必須項目が無い場合 ]
# 補足: [ 構図以外の情報（style・identity・colorなど）を含むdictは読み込まない ]
# }
def template_from_dict(data: object) -> CompositionTemplate:
    if not isinstance(data, Mapping):
        raise ValueError("テンプレートはdictで指定してください")
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(f"未対応のschema_versionです: {version}")
    _reject_unknown_keys(data, TEMPLATE_KEYS, "テンプレート")
    for key in ("aspect_ratio", "confidence", "extraction_provenance"):
        if key not in data:
            raise ValueError(f"{key}は必須です")
    raw_regions = data.get("regions", [])
    if not isinstance(raw_regions, (list, tuple)):
        raise ValueError("regionsは列で指定してください")
    return CompositionTemplate(
        aspect_ratio=data["aspect_ratio"],
        confidence=data["confidence"],
        extraction_provenance=data["extraction_provenance"],
        shot_type=data.get("shot_type"),
        camera_angle=data.get("camera_angle"),
        horizon=data.get("horizon"),
        vanishing_points=tuple(data.get("vanishing_points", [])),
        regions=tuple(_region_from_dict(item) for item in raw_regions),
    )


# {
# 責務: [ dumps_template: テンプレートを決定的な順序のJSON文字列へ変換する ]
# 処理: [ 1: 保存形式のdictへ変換する, 2: キーを並べてJSON文字列にする ]
# 引数: [ template: 変換するテンプレート ]
# 戻り値: [ str: JSON文字列 ]
# }
def dumps_template(template: CompositionTemplate) -> str:
    return json.dumps(template_to_dict(template), ensure_ascii=False, indent=2, sort_keys=True)


# {
# 責務: [ loads_template: JSON文字列からCompositionTemplateを読み込む ]
# 処理: [ 1: 文字列かを確認する, 2: JSONを解析する, 3: dictからテンプレートを作る ]
# 引数: [ text: JSON文字列 ]
# 戻り値: [ CompositionTemplate: 読み込んだテンプレート ]
# エラー: [ ValueError: 文字列でない、JSONとして不正、または内容が不正な場合 ]
# }
def loads_template(text: str) -> CompositionTemplate:
    if not isinstance(text, str):
        raise ValueError("JSON文字列を指定してください")
    return template_from_dict(json.loads(text))


# {
# 責務: [ PixelRegion: 目標サイズ上のピクセル範囲（半開区間）を保持する不変の値 ]
# フィールド: [ role: 領域の役割, depth_layer: 奥行きの層（任意）, x0: 左端px, y0: 上端px, x1: 右端px（含まない）, y1: 下端px（含まない） ]
# }
@dataclass(frozen=True)
class PixelRegion:
    role: str
    depth_layer: str | None
    x0: int
    y0: int
    x1: int
    y1: int


# {
# 責務: [ to_pixel_regions: 正規化座標の領域を、指定した目標サイズのピクセル範囲へ投影する ]
# 処理: [ 1: 目標サイズを検証する, 2: 各領域の範囲へ大きさを掛けて床・天井で整数化する, 3: 画面内に収まる範囲の列を返す ]
# 引数: [ template: 投影するテンプレート, width: 目標の横幅px, height: 目標の縦幅px ]
# 戻り値: [ tuple[PixelRegion, ...]: 目標サイズ上の領域の列（テンプレートの領域順） ]
# エラー: [ ValueError: 目標サイズが1未満の整数の場合 ]
# 補足: [ テンプレートのアスペクト比と目標のアスペクト比が違う場合は、先に adapt_template で適用する ]
# }
def to_pixel_regions(
    template: CompositionTemplate, width: int, height: int
) -> tuple[PixelRegion, ...]:
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name}は1以上の整数で指定してください")
    result: list[PixelRegion] = []
    for region in template.regions:
        bx0, by0, bx1, by1 = region.bbox
        # 床・天井で整数化すると、範囲は必ず1px以上の幅になる
        result.append(
            PixelRegion(
                role=region.role,
                depth_layer=region.depth_layer,
                x0=math.floor(bx0 * width),
                y0=math.floor(by0 * height),
                x1=math.ceil(bx1 * width),
                y1=math.ceil(by1 * height),
            )
        )
    return tuple(result)


# {
# 責務: [ _window_origin: 切り出し窓の開始位置を、中心を合わせつつ画像内に収まる値にする ]
# 処理: [ 1: 中心から窓の半分を引く, 2: 0より小さければ0にする, 3: 1−窓の大きさより大きければ上限にする ]
# 引数: [ center: 合わせたい中心（0〜1）, keep: 窓の大きさ（0〜1）]
# 戻り値: [ float: 窓の開始位置 ]
# }
def _window_origin(center: float, keep: float) -> float:
    return min(max(center - keep / 2, 0.0), 1.0 - keep)


# {
# 責務: [ _crop_window: 目標のアスペクト比へ切り出す窓（開始位置と大きさ）を求める ]
# 処理: [ 1: 目標が細いか太いかで切り出す軸を決める, 2: 主題の中心に合わせて窓の開始位置を求める, 3: 主題が窓に収まるかを確認する ]
# 引数: [ template: 元のテンプレート, target: 目標のアスペクト比 ]
# 戻り値: [ tuple[float, float, float, float]: (窓の開始x, 窓の開始y, 窓の幅, 窓の高さ)、いずれも正規化座標 ]
# エラー: [ ValueError: 主題が切り出し窓に収まらない場合 ]
# }
def _crop_window(template: CompositionTemplate, target: float) -> tuple[float, float, float, float]:
    source = template.aspect_ratio
    if target < source:
        keep_w, keep_h = target / source, 1.0
    else:
        keep_w, keep_h = 1.0, source / target
    main = main_subject_region(template)
    if main is None:
        center_x, center_y = 0.5, 0.5
    else:
        center_x = (main.bbox[0] + main.bbox[2]) / 2
        center_y = (main.bbox[1] + main.bbox[3]) / 2
    origin_x = _window_origin(center_x, keep_w)
    origin_y = _window_origin(center_y, keep_h)
    if main is not None:
        x0, y0, x1, y1 = main.bbox
        inside = (
            origin_x - _EPSILON <= x0
            and x1 <= origin_x + keep_w + _EPSILON
            and origin_y - _EPSILON <= y0
            and y1 <= origin_y + keep_h + _EPSILON
        )
        if not inside:
            raise ValueError("main_subjectが切り出し範囲に収まりません")
    return (origin_x, origin_y, keep_w, keep_h)


# {
# 責務: [ _fit_axes: 元の全体を目標のアスペクト比の中へ余白付きで収める軸の変換を求める ]
# 処理: [ 1: 目標が細いかを確認する, 2: 細い場合は横幅いっぱいにして縦の中央へ寄せる, 3: 太い場合は縦いっぱいにして横の中央へ寄せる ]
# 引数: [ source: 元のアスペクト比, target: 目標のアスペクト比 ]
# 戻り値: [ tuple[tuple[float, float], tuple[float, float]]: x軸とy軸の (倍率, 加算値) ]
# }
def _fit_axes(source: float, target: float) -> tuple[tuple[float, float], tuple[float, float]]:
    if target < source:
        scale_y = target / source
        return ((1.0, 0.0), (scale_y, (1.0 - scale_y) / 2))
    scale_x = source / target
    return ((scale_x, (1.0 - scale_x) / 2), (1.0, 0.0))


# {
# 責務: [ _affine: 1軸の値へ倍率と加算値を適用する ]
# 処理: [ 1: 値に倍率を掛ける, 2: 加算値を足す ]
# 引数: [ value: 元の値, axis: (倍率, 加算値) ]
# 戻り値: [ float: 変換後の値 ]
# }
def _affine(value: float, axis: tuple[float, float]) -> float:
    return value * axis[0] + axis[1]


# {
# 責務: [ _clamp01: 値を0〜1の範囲へ収める ]
# 処理: [ 1: 0未満は0にする, 2: 1より大きければ1にする ]
# 引数: [ value: 対象の値 ]
# 戻り値: [ float: 0〜1に収めた値 ]
# }
def _clamp01(value: float) -> float:
    return min(max(value, 0.0), 1.0)


# {
# 責務: [ _map_region: 領域を変換後の座標へ写し、面積が無くなった領域は除く ]
# 処理: [ 1: 範囲を変換して0〜1に収める, 2: 面積が0以下なら除外する, 3: キーポイントを変換し、切り出し時は範囲外を除く ]
# 引数: [ region: 元の領域, x_axis: x軸の変換, y_axis: y軸の変換, clip: 切り出しとして範囲外を除くか ]
# 戻り値: [ SubjectRegion | None: 変換後の領域、面積が無くなった場合はNone ]
# }
def _map_region(
    region: SubjectRegion,
    x_axis: tuple[float, float],
    y_axis: tuple[float, float],
    clip: bool,
) -> SubjectRegion | None:
    x0, y0, x1, y1 = (
        _clamp01(_affine(region.bbox[0], x_axis)),
        _clamp01(_affine(region.bbox[1], y_axis)),
        _clamp01(_affine(region.bbox[2], x_axis)),
        _clamp01(_affine(region.bbox[3], y_axis)),
    )
    if x1 <= x0 or y1 <= y0:
        return None
    keypoints: list[tuple[str, float, float]] = []
    for name, x, y in region.pose_keypoints:
        nx, ny = _affine(x, x_axis), _affine(y, y_axis)
        if clip and not (0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0):
            continue
        keypoints.append((name, _clamp01(nx), _clamp01(ny)))
    return replace(region, bbox=(x0, y0, x1, y1), pose_keypoints=tuple(keypoints))


# {
# 責務: [ adapt_template: 構図テンプレートを別のアスペクト比へ、歪ませずに再配置して適用する ]
# 処理: [ 1: 目標のアスペクト比と方式を検証する, 2: cropなら主題を中心に切り出し窓を求め、fitなら全体を余白付きで収める変換を求める, 3: 領域・消失点・地平線を変換し、切り出しで範囲外になったものを除く, 4: 目標のアスペクト比を持つテンプレートを返す ]
# 引数: [ template: 元のテンプレート, target_aspect_ratio: 目標の幅÷高さ, policy: 適用方式（crop または fit） ]
# 戻り値: [ CompositionTemplate: 目標のアスペクト比へ適用したテンプレート ]
# エラー: [ ValueError: 方式が未対応（stretchを含む）、目標が不正、または主題が切り出し窓に収まらない場合 ]
# 副作用: [ なし（入力のテンプレートは変更しない） ]
# 補足: [ 単純な座標の拡大縮小だけでは行わない。stretch（歪ませる変換）は禁止する ]
# }
def adapt_template(
    template: CompositionTemplate, target_aspect_ratio: float, policy: str
) -> CompositionTemplate:
    target = _check_positive("target_aspect_ratio", target_aspect_ratio)
    if policy == "stretch":
        raise ValueError("stretch（歪ませる変換）は禁止です。crop か fit を指定してください")
    if policy not in ADAPTATION_POLICIES:
        raise ValueError(f"未対応の適用方式です（crop または fit）: {policy}")
    clip = policy == "crop"
    if clip:
        origin_x, origin_y, keep_w, keep_h = _crop_window(template, target)
        x_axis = (1.0 / keep_w, -origin_x / keep_w)
        y_axis = (1.0 / keep_h, -origin_y / keep_h)
    else:
        x_axis, y_axis = _fit_axes(template.aspect_ratio, target)

    regions: list[SubjectRegion] = []
    for region in template.regions:
        mapped = _map_region(region, x_axis, y_axis, clip)
        if mapped is not None:
            regions.append(mapped)
    vanishing_points = tuple(
        (_affine(x, x_axis), _affine(y, y_axis)) for x, y in template.vanishing_points
    )
    horizon = None if template.horizon is None else _affine(template.horizon, y_axis)
    # 切り出しで画面外になった地平線は、無い扱いにする
    if clip and horizon is not None and not 0.0 <= horizon <= 1.0:
        horizon = None
    return replace(
        template,
        aspect_ratio=target,
        horizon=horizon,
        vanishing_points=vanishing_points,
        regions=tuple(regions),
    )
