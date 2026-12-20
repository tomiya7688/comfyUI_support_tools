"""VMD（MikuMikuDance モーション）形式のエンコード・デコード。

GPUや外部モデルを使わない純粋ロジックで、骨フレーム・モーフフレームの
バイナリ書式だけを扱う。姿勢推定や人物トラッキングは含まない。
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

# VMD v2 の書式定数。値は MMD の公開仕様に基づく。
VMD_MAGIC = b"Vocaloid Motion Data 0002"
VMD_MAGIC_FIELD_SIZE = 30
VMD_MODEL_NAME_SIZE = 20
VMD_BONE_NAME_SIZE = 15
VMD_MORPH_NAME_SIZE = 15
VMD_INTERPOLATION_SIZE = 64
VMD_TEXT_ENCODING = "shift_jis"
VMD_UINT32_MAX = 0xFFFFFFFF

# 線形補間の既定値。16バイトのブロックを4つ並べる。
# 未検証: MMD 実機での補間バイト配置はまだ確認していない。
_LINEAR_BLOCK = bytes([20, 20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107])
LINEAR_INTERPOLATION = _LINEAR_BLOCK * 4

_BONE_FRAME_STRUCT = struct.Struct("<15sI3f4f64s")
_MORPH_FRAME_STRUCT = struct.Struct("<15sIf")
_UINT32_STRUCT = struct.Struct("<I")


# {
#   責務: [VmdBoneFrame: 1つの骨キーフレームを表す]
#   フィールド: [name: 骨名(Shift_JIS 15バイト以内), frame: フレーム番号, position: 移動量(x, y, z), rotation: 回転クォータニオン(x, y, z, w), interpolation: 64バイトの補間パラメータ]
#   補足: [座標系の変換（右手系と左手系）は行わない]
# }
@dataclass(frozen=True)
class VmdBoneFrame:
    name: str
    frame: int
    position: tuple[float, float, float]
    rotation: tuple[float, float, float, float]
    interpolation: bytes = LINEAR_INTERPOLATION


# {
#   責務: [VmdMorphFrame: 1つのモーフキーフレームを表す]
#   フィールド: [name: モーフ名(Shift_JIS 15バイト以内), frame: フレーム番号, weight: モーフの強さ]
# }
@dataclass(frozen=True)
class VmdMorphFrame:
    name: str
    frame: int
    weight: float


# {
#   責務: [VmdMotion: 1人分のVMDに書き出すモーションデータを表す]
#   フィールド: [model_name: 対象モデル名(Shift_JIS 20バイト以内), bone_frames: 骨フレーム列, morph_frames: モーフフレーム列]
#   補足: [カメラ・照明・セルフシャドウ・IK表示のフレームは書き出さない（件数0として書く）]
# }
@dataclass(frozen=True)
class VmdMotion:
    model_name: str
    bone_frames: tuple[VmdBoneFrame, ...] = field(default_factory=tuple)
    morph_frames: tuple[VmdMorphFrame, ...] = field(default_factory=tuple)


# {
#   責務: [_encode_fixed_text: 文字列をNUL終端のShift_JIS固定長バイト列にする]
#   処理: [
#     1: Shift_JISへ変換する
#     2: 固定長を超えないか検証する
#     3: 末尾をNULで埋める
#   ]
#   引数: [text: 変換する文字列, size: 固定長のバイト数, label: エラー表示用の項目名]
#   戻り値: [固定長のbytes]
#   エラー: [ValueError: Shift_JIS化できない文字、または固定長を超える場合]
# }
def _encode_fixed_text(text: str, size: int, label: str) -> bytes:
    try:
        raw = text.encode(VMD_TEXT_ENCODING)
    except UnicodeEncodeError as error:
        raise ValueError(f"{label} is not encodable as Shift_JIS: {text!r}") from error
    if len(raw) > size:
        raise ValueError(f"{label} exceeds {size} bytes: {text!r}")
    return raw.ljust(size, b"\0")


# {
#   責務: [_decode_fixed_text: NUL終端のShift_JIS固定長バイト列を文字列にする]
#   処理: [1: 最初のNUL以降を切り捨てる 2: Shift_JISとして復号する]
#   引数: [raw: 固定長のバイト列]
#   戻り値: [復号した文字列]
#   エラー: [UnicodeDecodeError: Shift_JISとして不正なバイト列の場合]
# }
def _decode_fixed_text(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode(VMD_TEXT_ENCODING)


# {
#   責務: [_validate_frame_index: フレーム番号がVMDのuint32範囲にあるか検証する]
#   処理: [1: 整数か確認する 2: 0からuint32最大値の範囲か確認する]
#   引数: [frame: 検証するフレーム番号, label: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または範囲外の場合]
# }
def _validate_frame_index(frame: int, label: str) -> None:
    if not isinstance(frame, int) or isinstance(frame, bool):
        raise ValueError(f"{label} frame must be int: {frame!r}")
    if not 0 <= frame <= VMD_UINT32_MAX:
        raise ValueError(f"{label} frame out of uint32 range: {frame}")


# {
#   責務: [_validate_finite: 数値列がすべて有限値か検証する]
#   処理: [1: 各要素がNaN・無限大でないか確認する]
#   引数: [values: 検証する数値の列, label: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: NaNまたは無限大を含む場合]
# }
def _validate_finite(values: tuple[float, ...], label: str) -> None:
    for value in values:
        if not math.isfinite(value):
            raise ValueError(f"{label} must contain only finite numbers: {values!r}")


# {
#   責務: [_encode_bone_frame: 骨フレーム1件を111バイトの固定書式にする]
#   処理: [
#     1: 骨名と補間パラメータの長さを検証する
#     2: フレーム番号と数値を検証する
#     3: 固定長の構造体へ詰める
#   ]
#   引数: [frame: 書き出す骨フレーム]
#   戻り値: [111バイトのbytes]
#   エラー: [ValueError: 値の長さ・範囲・文字列長が書式に合わない場合]
# }
def _encode_bone_frame(frame: VmdBoneFrame) -> bytes:
    if len(frame.position) != 3:
        raise ValueError(f"bone position must have 3 values: {frame.name!r}")
    if len(frame.rotation) != 4:
        raise ValueError(f"bone rotation must have 4 values: {frame.name!r}")
    if len(frame.interpolation) != VMD_INTERPOLATION_SIZE:
        raise ValueError(f"bone interpolation must be {VMD_INTERPOLATION_SIZE} bytes")
    _validate_frame_index(frame.frame, f"bone {frame.name!r}")
    _validate_finite(tuple(frame.position) + tuple(frame.rotation), f"bone {frame.name!r}")
    return _BONE_FRAME_STRUCT.pack(
        _encode_fixed_text(frame.name, VMD_BONE_NAME_SIZE, "bone name"),
        frame.frame,
        *frame.position,
        *frame.rotation,
        bytes(frame.interpolation),
    )


# {
#   責務: [_encode_morph_frame: モーフフレーム1件を23バイトの固定書式にする]
#   処理: [
#     1: モーフ名を固定長にする
#     2: フレーム番号と重みを検証する
#     3: 固定長の構造体へ詰める
#   ]
#   引数: [frame: 書き出すモーフフレーム]
#   戻り値: [23バイトのbytes]
#   エラー: [ValueError: 値の範囲・文字列長が書式に合わない場合]
# }
def _encode_morph_frame(frame: VmdMorphFrame) -> bytes:
    _validate_frame_index(frame.frame, f"morph {frame.name!r}")
    _validate_finite((frame.weight,), f"morph {frame.name!r}")
    return _MORPH_FRAME_STRUCT.pack(
        _encode_fixed_text(frame.name, VMD_MORPH_NAME_SIZE, "morph name"),
        frame.frame,
        frame.weight,
    )


# {
#   責務: [encode_vmd: VmdMotionをVMD v2のバイト列に変換する]
#   処理: [
#     1: マジック文字列とモデル名のヘッダーを作る
#     2: 骨フレーム数と骨フレームを並べる
#     3: モーフフレーム数とモーフフレームを並べる
#     4: カメラ・照明・セルフシャドウ・IK表示の件数0を並べる
#   ]
#   引数: [motion: 書き出すモーションデータ]
#   戻り値: [VMD v2のバイト列]
#   エラー: [ValueError: 値が書式に合わない場合]
#   補足: [件数がuint32を超える場合もValueErrorにする]
# }
def encode_vmd(motion: VmdMotion) -> bytes:
    header = _encode_fixed_text(
        VMD_MAGIC.decode("ascii"), VMD_MAGIC_FIELD_SIZE, "magic"
    ) + _encode_fixed_text(motion.model_name, VMD_MODEL_NAME_SIZE, "model name")
    bone_count = len(motion.bone_frames)
    morph_count = len(motion.morph_frames)
    if bone_count > VMD_UINT32_MAX or morph_count > VMD_UINT32_MAX:
        raise ValueError("frame count exceeds uint32 range")

    chunks = [header, _UINT32_STRUCT.pack(bone_count)]
    chunks.extend(_encode_bone_frame(frame) for frame in motion.bone_frames)
    chunks.append(_UINT32_STRUCT.pack(morph_count))
    chunks.extend(_encode_morph_frame(frame) for frame in motion.morph_frames)
    # カメラ・照明・セルフシャドウ・IK表示は件数0として書く。
    for _ in range(4):
        chunks.append(_UINT32_STRUCT.pack(0))
    return b"".join(chunks)


# {
#   責務: [write_vmd: VmdMotionをVMDファイルへ書き出す]
#   処理: [1: encode_vmdでバイト列を作る 2: 指定パスへ書き込む]
#   引数: [path: 書き出し先のファイルパス, motion: 書き出すモーションデータ]
#   戻り値: []
#   副作用: [指定パスのファイルを上書きする]
#   エラー: [ValueError: 値が書式に合わない場合, OSError: 書き込めない場合]
# }
def write_vmd(path: Path, motion: VmdMotion) -> None:
    path.write_bytes(encode_vmd(motion))


# {
#   責務: [_read_exact: 指定オフセットから指定バイト数を読み、長さ不足を検出する]
#   処理: [1: 残りバイト数を確認する 2: 足りなければ例外にする 3: 切り出したバイト列を返す]
#   引数: [data: VMDのバイト列, offset: 読み始めの位置, size: 読むバイト数]
#   戻り値: [読み出したbytes]
#   エラー: [ValueError: データが途中で切れている場合]
# }
def _read_exact(data: bytes, offset: int, size: int) -> bytes:
    if offset + size > len(data):
        raise ValueError("VMD data is truncated")
    return data[offset : offset + size]


# {
#   責務: [decode_vmd: VMD v2のバイト列から骨・モーフのフレームを読む]
#   処理: [
#     1: マジック文字列を検証する
#     2: モデル名を読む
#     3: 骨フレーム列を読む
#     4: モーフフレーム列を読む
#     5: 後続のカメラ等のセクションは読まずに無視する
#   ]
#   引数: [data: VMDのバイト列]
#   戻り値: [読み出したVmdMotion]
#   エラー: [ValueError: マジック不一致またはデータ切れの場合]
# }
def decode_vmd(data: bytes) -> VmdMotion:
    magic = _read_exact(data, 0, VMD_MAGIC_FIELD_SIZE).split(b"\0", 1)[0]
    if magic != VMD_MAGIC:
        raise ValueError("not a VMD v2 file")
    offset = VMD_MAGIC_FIELD_SIZE
    model_name = _decode_fixed_text(_read_exact(data, offset, VMD_MODEL_NAME_SIZE))
    offset += VMD_MODEL_NAME_SIZE

    bone_count = _UINT32_STRUCT.unpack(_read_exact(data, offset, 4))[0]
    offset += 4
    bone_frames: list[VmdBoneFrame] = []
    for _ in range(bone_count):
        raw_name, frame, px, py, pz, rx, ry, rz, rw, interpolation = _BONE_FRAME_STRUCT.unpack(
            _read_exact(data, offset, _BONE_FRAME_STRUCT.size)
        )
        offset += _BONE_FRAME_STRUCT.size
        bone_frames.append(
            VmdBoneFrame(
                name=_decode_fixed_text(raw_name),
                frame=frame,
                position=(px, py, pz),
                rotation=(rx, ry, rz, rw),
                interpolation=interpolation,
            )
        )

    morph_count = _UINT32_STRUCT.unpack(_read_exact(data, offset, 4))[0]
    offset += 4
    morph_frames: list[VmdMorphFrame] = []
    for _ in range(morph_count):
        raw_name, frame, weight = _MORPH_FRAME_STRUCT.unpack(
            _read_exact(data, offset, _MORPH_FRAME_STRUCT.size)
        )
        offset += _MORPH_FRAME_STRUCT.size
        morph_frames.append(
            VmdMorphFrame(name=_decode_fixed_text(raw_name), frame=frame, weight=weight)
        )

    return VmdMotion(
        model_name=model_name,
        bone_frames=tuple(bone_frames),
        morph_frames=tuple(morph_frames),
    )
