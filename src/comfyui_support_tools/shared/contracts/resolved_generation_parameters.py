from dataclasses import dataclass


# {
#   責務: [ResolvedGenerationParameters: 1枚分に確定した生成パラメータをGUI非依存で表す]
#   フィールド: [cfg: CFG値, steps: 生成step数, width: 画像幅, height: 画像高さ, sampler: sampler名]
#   処理: [バックエンドへ渡す確定済み生成値を保持し, 互換metadata形式へ変換する]
# }
@dataclass(frozen=True)
class ResolvedGenerationParameters:
    cfg: float
    steps: int
    width: int
    height: int
    sampler: str

    # {
    #   責務: [to_dict: 確定済み生成値をmetadata互換のmappingへ変換する]
    #   処理: [既存のcfg, steps, resolution, sampler構造を返す]
    #   引数: [self: parameter snapshot]
    #   戻り値: [dict: generation metadata]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "cfg": self.cfg,
            "steps": self.steps,
            "resolution": {"width": self.width, "height": self.height},
            "sampler": self.sampler,
        }


# {
#   責務: [ResolvedParameterSet: 1枚分に確定した生成パラメータをkey/value と型情報で表す]
#   フィールド: [values: キーから確定値へのmapping, value_types: キーから型名へのmapping]
#   処理: [
#     1: 任意のパラメータを共通の型に依存せず保持する
#     2: 型情報つきのmetadataとして直列化可能な形にする
#   ]
# }
@dataclass(frozen=True)
class ResolvedParameterSet:
    values: dict[str, object]
    value_types: dict[str, str]

    # {
    #   責務: [get: キーに対応する確定値を取り出す]
    #   処理: [1: valuesから指定キーを探す / 2: 無ければ既定値を返す]
    #   引数: [self: parameter set, key: 取り出すキー, default: 無い時の値]
    #   戻り値: [object: 確定値、または既定値]
    # }
    def get(self, key: str, default: object = None) -> object:
        return self.values.get(key, default)

    # {
    #   責務: [to_dict: 確定値と型情報をmetadata向けのmappingへ変換する]
    #   処理: [1: valuesとvalue_typesを新しい辞書として返す]
    #   引数: [self: parameter set]
    #   戻り値: [dict: values と value_types を持つmapping]
    # }
    def to_dict(self) -> dict[str, object]:
        return {"values": dict(self.values), "value_types": dict(self.value_types)}
