import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

# 3D Asset契約で許可する種別の列挙（第1段階の初期セット）。
ASSET3D_KINDS: tuple[str, ...] = ("character", "prop", "garment")
# 3D Assetの単位の列挙。
ASSET3D_UNITS: tuple[str, ...] = ("m", "cm", "mm")
# 3D Assetの座標系の列挙。
ASSET3D_COORDINATE_SYSTEMS: tuple[str, ...] = ("right_handed_y_up", "right_handed_z_up")
# 出自（provenance）の由来の列挙。
ASSET3D_PROVENANCE_ORIGINS: tuple[str, ...] = ("generated", "imported", "edited")
# 4x4単位行列。変換行列の既定値に使う。
IDENTITY_MATRIX4: tuple[tuple[float, ...], ...] = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)


# {
#   責務: [_require_non_empty_str: 値が空でない文字列であることを検証する]
#   処理: [1: 型がstrか確認する, 2: 前後の空白を除いて空でないか確認する]
#   引数: [value: 検証対象の値, name: エラー表示用の項目名]
#   戻り値: [None]
#   エラー: [ValueError: 空でないstrではない場合]
# }
def _require_non_empty_str(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}は空でない文字列で指定してください")


# {
#   責務: [_require_choice: 値が許可された列挙に含まれることを検証する]
#   処理: [1: 値がstrで列挙に含まれるか確認する]
#   引数: [value: 検証対象の値, choices: 許可された値の列, name: エラー表示用の項目名]
#   戻り値: [None]
#   エラー: [ValueError: 列挙に含まれない場合]
# }
def _require_choice(value: object, choices: tuple[str, ...], name: str) -> None:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"{name}は {', '.join(choices)} のいずれかで指定してください")


# {
#   責務: [_normalize_matrix4: 4x4の有限な数値行列をtuple of tuplesのfloat行列へ正規化する]
#   処理: [1: 外側が4行か確認する, 2: 各行が4要素か確認する, 3: boolを除く数値かつ有限値か確認する, 4: floatへ変換してtupleで返す]
#   引数: [value: 検証対象の4x4行列（list/tupleの入れ子）]
#   戻り値: [tuple[tuple[float, ...], ...]: 正規化された4x4行列]
#   エラー: [ValueError: 形状が4x4でない、数値でない、または有限値でない場合]
# }
def _normalize_matrix4(value: object) -> tuple[tuple[float, ...], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) != 4:
        raise ValueError("transformは4x4の行列で指定してください")
    rows: list[tuple[float, ...]] = []
    for row in value:
        if not isinstance(row, Sequence) or isinstance(row, (str, bytes)) or len(row) != 4:
            raise ValueError("transformは4x4の行列で指定してください")
        normalized_row: list[float] = []
        for item in row:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise ValueError("transformの要素は数値で指定してください")
            number = float(item)
            if not math.isfinite(number):
                raise ValueError("transformの要素は有限値で指定してください")
            normalized_row.append(number)
        rows.append(tuple(normalized_row))
    return tuple(rows)


# {
#   責務: [_matrix_to_lists: 4x4行列をJSON相当のlist of listsへ変換する]
#   処理: [1: 各行をlistへ変換する, 2: 外側もlistで返す]
#   引数: [matrix: 正規化済みの4x4行列]
#   戻り値: [list[list[float]]: JSON相当の4x4行列]
# }
def _matrix_to_lists(matrix: tuple[tuple[float, ...], ...]) -> list[list[float]]:
    return [list(row) for row in matrix]


# {
#   責務: [_require_keys: 辞書のキーが必須項目と任意項目の範囲に収まることを検証する]
#   処理: [1: 必須キーの欠落を確認する, 2: 許可されていないキーの混入を確認する]
#   引数: [data: 検証対象の辞書, required: 必須キーの集合, optional: 任意キーの集合, name: エラー表示用の名称]
#   戻り値: [None]
#   エラー: [ValueError: 必須キーの欠落または未知のキーがある場合]
# }
def _require_keys(
    data: Mapping[str, object], required: set[str], optional: set[str], name: str
) -> None:
    missing = required - set(data)
    if missing:
        raise ValueError(f"{name}に必須項目が不足しています: {sorted(missing)}")
    unknown = set(data) - required - optional
    if unknown:
        raise ValueError(f"{name}に未知の項目があります: {sorted(unknown)}")


# {
#   責務: [AssetProvenance: 3D Assetの出自（由来・生成backend・元入力）を表す不変データ]
#   フィールド: [origin: 由来の列挙値（generated/imported/edited）, backend_id: 生成に使ったbackendの識別子, source_refs: 元入力の参照文字列のtuple]
#   処理: [生成時に各項目の値域を検証する, 辞書へ変換する, 辞書から検証付きで復元する]
# }
@dataclass(frozen=True)
class AssetProvenance:
    origin: str
    backend_id: str
    source_refs: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 出自の各項目を値域と型に従って検証し、source_refsをtupleへ正規化する]
    #   処理: [1: originを列挙で検証する, 2: backend_idを非空文字列で検証する, 3: source_refsを非空文字列のtupleへ正規化する]
    #   引数: [self: 出自データ]
    #   戻り値: [None]
    #   エラー: [ValueError: 項目が値域外の場合]
    # }
    def __post_init__(self) -> None:
        _require_choice(self.origin, ASSET3D_PROVENANCE_ORIGINS, "provenance.origin")
        _require_non_empty_str(self.backend_id, "provenance.backend_id")
        if not isinstance(self.source_refs, (tuple, list)):
            raise ValueError("provenance.source_refsは文字列のtupleで指定してください")
        for ref in self.source_refs:
            _require_non_empty_str(ref, "provenance.source_refs要素")
        object.__setattr__(self, "source_refs", tuple(self.source_refs))

    # {
    #   責務: [to_dict: 出自をJSON相当の辞書へ変換する]
    #   処理: [1: 各項目をJSON相当の型へ変換する, 2: 辞書を返す]
    #   引数: [self: 出自データ]
    #   戻り値: [dict[str, object]: origin・backend_id・source_refsを持つ辞書]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "origin": self.origin,
            "backend_id": self.backend_id,
            "source_refs": list(self.source_refs),
        }

    # {
    #   責務: [from_dict: JSON相当の辞書から検証付きで出自を復元する]
    #   処理: [1: 必須キーと未知キーを確認する, 2: source_refsをlistからtupleへ変換する, 3: 生成時の検証に任せて返す]
    #   引数: [cls: AssetProvenance, data: 出自のJSON相当辞書]
    #   戻り値: [AssetProvenance: 復元された出自データ]
    #   エラー: [ValueError: 辞書の形が不正、または値域外の場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "AssetProvenance":
        if not isinstance(data, Mapping):
            raise ValueError("provenanceは辞書で指定してください")
        _require_keys(data, {"origin", "backend_id", "source_refs"}, set(), "provenance")
        refs = data["source_refs"]
        if not isinstance(refs, (list, tuple)):
            raise ValueError("provenance.source_refsはlistで指定してください")
        return cls(origin=data["origin"], backend_id=data["backend_id"], source_refs=tuple(refs))  # type: ignore[arg-type]


# {
#   責務: [Asset3D: 画像から生成・編集する3D Assetの共通契約（id・種別・座標系・単位・変換行列・出自・任意のskeleton参照）を表す不変データ]
#   フィールド: [asset_id: Asset識別子, kind: 種別（character/prop/garment）, coordinate_system: 座標系, unit: 単位（m/cm/mm）, transform: 4x4の有限値変換行列, provenance: 出自, skeleton_ref: 任意のskeleton参照ID]
#   処理: [生成時に全項目の値域を検証する, 行列を正規化する, JSON相当の辞書へ変換する, 辞書から検証付きで復元する]
# }
@dataclass(frozen=True)
class Asset3D:
    asset_id: str
    kind: str
    coordinate_system: str
    unit: str
    provenance: AssetProvenance
    transform: tuple[tuple[float, ...], ...] = field(default=IDENTITY_MATRIX4)
    skeleton_ref: str | None = None

    # {
    #   責務: [__post_init__: Assetの各項目を値域と型に従って検証し、変換行列を正規化する]
    #   処理: [1: asset_idを非空文字列で検証する, 2: kind・coordinate_system・unitを列挙で検証する, 3: provenanceの型を確認する, 4: transformを4x4の有限値行列へ正規化する, 5: skeleton_refがNoneまたは非空文字列か確認する]
    #   引数: [self: Asset3D]
    #   戻り値: [None]
    #   エラー: [ValueError: 項目が値域外または型不正の場合]
    # }
    def __post_init__(self) -> None:
        _require_non_empty_str(self.asset_id, "asset_id")
        _require_choice(self.kind, ASSET3D_KINDS, "kind")
        _require_choice(self.coordinate_system, ASSET3D_COORDINATE_SYSTEMS, "coordinate_system")
        _require_choice(self.unit, ASSET3D_UNITS, "unit")
        if not isinstance(self.provenance, AssetProvenance):
            raise ValueError("provenanceはAssetProvenanceで指定してください")
        object.__setattr__(self, "transform", _normalize_matrix4(self.transform))
        if self.skeleton_ref is not None:
            _require_non_empty_str(self.skeleton_ref, "skeleton_ref")

    # {
    #   責務: [to_dict: Assetをto_dictでJSON相当の辞書へ変換する]
    #   処理: [1: 各項目をJSON相当の型へ変換する, 2: provenanceを辞書へ変換する, 3: 辞書を返す]
    #   引数: [self: Asset3D]
    #   戻り値: [dict[str, object]: 全項目を持つJSON相当の辞書]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "asset_id": self.asset_id,
            "kind": self.kind,
            "coordinate_system": self.coordinate_system,
            "unit": self.unit,
            "transform": _matrix_to_lists(self.transform),
            "provenance": self.provenance.to_dict(),
            "skeleton_ref": self.skeleton_ref,
        }

    # {
    #   責務: [from_dict: JSON相当の辞書から検証付きでAssetを復元する]
    #   処理: [1: 必須キーと未知キーを確認する, 2: provenanceをAssetProvenanceへ復元する, 3: 行列とskeleton_refを渡して生成時検証に任せる]
    #   引数: [cls: Asset3D, data: AssetのJSON相当辞書]
    #   戻り値: [Asset3D: 復元されたAsset]
    #   エラー: [ValueError: 辞書の形が不正、または値域外の場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "Asset3D":
        if not isinstance(data, Mapping):
            raise ValueError("Assetは辞書で指定してください")
        _require_keys(
            data,
            {"asset_id", "kind", "coordinate_system", "unit", "transform", "provenance"},
            {"skeleton_ref"},
            "Asset3D",
        )
        provenance = data["provenance"]
        if not isinstance(provenance, Mapping):
            raise ValueError("provenanceは辞書で指定してください")
        return cls(
            asset_id=data["asset_id"],  # type: ignore[arg-type]
            kind=data["kind"],  # type: ignore[arg-type]
            coordinate_system=data["coordinate_system"],  # type: ignore[arg-type]
            unit=data["unit"],  # type: ignore[arg-type]
            transform=data["transform"],  # type: ignore[arg-type]
            provenance=AssetProvenance.from_dict(provenance),
            skeleton_ref=data.get("skeleton_ref"),  # type: ignore[arg-type]
        )
