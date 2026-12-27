from __future__ import annotations

from dataclasses import dataclass

from .pixel_art_core import validate_grid_size

# 許容する方向数（4方向または8方向）
ALLOWED_DIRECTION_COUNTS: tuple[int, ...] = (4, 8)
# 4方向の正規の並び順（下・左・右・上）
_DIRECTIONS_4: tuple[str, ...] = ("down", "left", "right", "up")
# 8方向の正規の並び順（時計回りを基準に下から左回り）
_DIRECTIONS_8: tuple[str, ...] = (
    "down",
    "down_left",
    "left",
    "up_left",
    "up",
    "up_right",
    "right",
    "down_right",
)
# 許容する動作種別（この順序を動作の行順として使う）
SPRITE_ACTIONS: tuple[str, ...] = ("idle", "walk", "run", "attack", "hurt", "death")
# 1動作あたりの許容フレーム数の最大値
MAX_FRAME_COUNT = 32


# {
# 責務: [ SpriteCell: スプライトシート上の1セルの位置と対応する方向・動作・フレームを保持する不変の値 ]
# フィールド: [ direction: 方向名, action: 動作種別, frame_index: 動作内のフレーム番号（0始まり）, x: セルの左端座標, y: セルの上端座標, width: セルの幅, height: セルの高さ ]
# 処理: [ 1: 保持する値をそのまま提供する ]
# 補足: [ 座標はシート左上を原点とする画素単位。半開区間ではなく左上起点と幅・高さで表す ]
# }
@dataclass(frozen=True)
class SpriteCell:
    direction: str
    action: str
    frame_index: int
    x: int
    y: int
    width: int
    height: int


# {
# 責務: [ SpriteSheetSpec: スプライトシートの方向数・動作・フレーム数・セルサイズを保持する不変の仕様 ]
# フィールド: [ direction_count: 方向数（4または8）, actions: 動作種別の列（SPRITE_ACTIONSの部分集合で重複なし）, frame_count: 1動作あたりのフレーム数（1〜MAX_FRAME_COUNT）, cell_width: セルの幅, cell_height: セルの高さ（各8〜256） ]
# 処理: [ 1: 方向数を検証する, 2: 動作種別を検証する, 3: フレーム数を検証する, 4: セルサイズを既存の検証関数で検証する, 5: 動作種別をtupleへ変換する ]
# 補足: [ 生成時に検証を完了させ、以後は不正な仕様を扱わない ]
# }
@dataclass(frozen=True)
class SpriteSheetSpec:
    direction_count: int
    actions: tuple[str, ...]
    frame_count: int
    cell_width: int
    cell_height: int

    # {
    # 責務: [ __post_init__: 生成直後の仕様を検証し、動作種別を不変のtupleにする ]
    # 処理: [ 1: 動作種別をtupleへ変換する（反復不可の値はValueErrorにする）, 2: 方向数・動作種別・フレーム数・セルサイズを検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: いずれかの値が不正な場合、動作種別が反復可能な列でない場合 ]
    # }
    def __post_init__(self) -> None:
        # 検証より前に変換し、反復不可の値（None・整数など）をTypeErrorではなくValueErrorにする
        try:
            actions = tuple(self.actions)
        except TypeError as exc:
            raise ValueError("動作種別は文字列の列で指定してください") from exc
        object.__setattr__(self, "actions", actions)
        validate_direction_count(self.direction_count)
        validate_action_names(self.actions)
        validate_frame_count(self.frame_count)
        validate_grid_size(self.cell_width, self.cell_height)


# {
# 責務: [ SpriteSheetLayout: スプライトシートの全体サイズと、行優先で並んだセル座標の列を保持する不変の結果 ]
# フィールド: [ sheet_width: シートの横幅, sheet_height: シートの縦幅, cells: 行優先（動作・方向の行順、行内はフレーム順）のSpriteCellの列 ]
# 処理: [ 1: 保持する値をそのまま提供する ]
# 補足: [ cellsの長さは 動作数 × 方向数 × フレーム数 に一致する ]
# }
@dataclass(frozen=True)
class SpriteSheetLayout:
    sheet_width: int
    sheet_height: int
    cells: tuple[SpriteCell, ...]


# {
# 責務: [ validate_direction_count: 方向数が4または8の整数かを検証する ]
# 処理: [ 1: boolでない整数かを確認する, 2: ALLOWED_DIRECTION_COUNTSに含まれるかを確認する ]
# 引数: [ direction_count: 方向数 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または4・8以外の場合 ]
# }
def validate_direction_count(direction_count: int) -> None:
    if isinstance(direction_count, bool) or not isinstance(direction_count, int):
        raise ValueError("方向数は整数で指定してください")
    if direction_count not in ALLOWED_DIRECTION_COUNTS:
        raise ValueError(f"方向数は4または8で指定してください: {direction_count}")


# {
# 責務: [ validate_action_names: 動作種別の列が許容集合の重複なしの並びかを検証する ]
# 処理: [ 1: 空でないかを確認する, 2: 各名前が文字列でSPRITE_ACTIONSに含まれるかを確認する, 3: 重複がないかを確認する ]
# 引数: [ actions: 動作種別の列 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 空、型不正、未知の動作、重複のいずれかの場合 ]
# }
def validate_action_names(actions: tuple[str, ...]) -> None:
    if len(actions) == 0:
        raise ValueError("動作種別は1つ以上指定してください")
    for action in actions:
        if not isinstance(action, str) or action not in SPRITE_ACTIONS:
            raise ValueError(f"未知の動作種別です: {action!r}")
    if len(set(actions)) != len(actions):
        raise ValueError("動作種別に重複があります")


# {
# 責務: [ validate_frame_count: フレーム数が1からMAX_FRAME_COUNTの整数かを検証する ]
# 処理: [ 1: boolでない整数かを確認する, 2: 1からMAX_FRAME_COUNTの範囲かを確認する ]
# 引数: [ frame_count: 1動作あたりのフレーム数 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def validate_frame_count(frame_count: int) -> None:
    if isinstance(frame_count, bool) or not isinstance(frame_count, int):
        raise ValueError("フレーム数は整数で指定してください")
    if not 1 <= frame_count <= MAX_FRAME_COUNT:
        raise ValueError(f"フレーム数は1〜{MAX_FRAME_COUNT}の範囲で指定してください: {frame_count}")


# {
# 責務: [ direction_names: 方向数に応じた正規の方向名の並びを返す ]
# 処理: [ 1: 方向数を検証する, 2: 4方向または8方向の並びを選んで返す ]
# 引数: [ direction_count: 方向数（4または8） ]
# 戻り値: [ tuple[str, ...]: 正規の順序で並んだ方向名 ]
# エラー: [ ValueError: 方向数が4・8以外の場合 ]
# }
def direction_names(direction_count: int) -> tuple[str, ...]:
    validate_direction_count(direction_count)
    return _DIRECTIONS_4 if direction_count == 4 else _DIRECTIONS_8


# {
# 責務: [ compute_sprite_sheet_layout: 仕様から行優先のセル座標列とシート全体サイズを決定的に求める ]
# 処理: [ 1: 方向名の正規の並びを取得する, 2: 動作を先頭から順に、方向を正規の順に行として並べる, 3: 行内のフレームごとに左上座標を x=frame×幅、y=row×高さで求める, 4: シート全体の幅を フレーム数×幅、高さを 行数×高さ として求める ]
# 引数: [ spec: 検証済みのスプライトシート仕様 ]
# 戻り値: [ SpriteSheetLayout: シート全体サイズと行優先のセル座標列 ]
# エラー: [ ValueError: specが不正な場合（SpriteSheetSpecの生成時に検証済みのため通常は発生しない） ]
# 補足: [ 画像の生成・読込・書き出しは行わず、同じ入力には常に同じ結果を返す ]
# }
def compute_sprite_sheet_layout(spec: SpriteSheetSpec) -> SpriteSheetLayout:
    directions = direction_names(spec.direction_count)
    cells: list[SpriteCell] = []
    # 行番号は「動作の順序 × 方向の順序」で決まる
    row = 0
    for action in spec.actions:
        for direction in directions:
            for frame_index in range(spec.frame_count):
                cells.append(
                    SpriteCell(
                        direction=direction,
                        action=action,
                        frame_index=frame_index,
                        x=frame_index * spec.cell_width,
                        y=row * spec.cell_height,
                        width=spec.cell_width,
                        height=spec.cell_height,
                    )
                )
            row += 1
    return SpriteSheetLayout(
        sheet_width=spec.frame_count * spec.cell_width,
        sheet_height=row * spec.cell_height,
        cells=tuple(cells),
    )
