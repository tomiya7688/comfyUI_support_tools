from __future__ import annotations

from dataclasses import dataclass

# 初回（checkpointが無い）時に再開する段階番号。段階番号は0から数える
INITIAL_STAGE_INDEX = 0


# {
#   責務: [
#     CheckpointResumeError: checkpointからの再開を拒否した失敗の共通基底
#   ]
#   フィールド: [
#     なし（ValueErrorのメッセージのみを持つ）
#   ]
#   補足: [
#     呼び出し元は本例外（またはその派生）を捕捉して、再開せず最初からやり直すかを判断する
#   ]
# }
class CheckpointResumeError(ValueError):
    pass


# {
#   責務: [
#     CheckpointFingerprintMismatchError: 保存時と今回の入力の指紋が一致しないため再開を拒否する
#   ]
#   フィールド: [
#     なし（ValueErrorのメッセージのみを持つ）
#   ]
#   補足: [
#     入力が変わった状態で途中段階を再利用すると結果が壊れるため、暗黙の再開は行わない
#   ]
# }
class CheckpointFingerprintMismatchError(CheckpointResumeError):
    pass


# {
#   責務: [
#     CheckpointStageRegressionError: 段階番号が直前に確認した段階より戻っているため再開を拒否する
#   ]
#   フィールド: [
#     なし（ValueErrorのメッセージのみを持つ）
#   ]
#   補足: [
#     段階番号は単調非減少でなければならず、逆行したcheckpointは破損または取り違えとみなす
#   ]
# }
class CheckpointStageRegressionError(CheckpointResumeError):
    pass


# {
#   責務: [
#     _require_non_empty_str: 文字列引数が空でないことを検証する
#   ]
#   処理: [
#     1: 値が str で、前後の空白を除いても空でないことを確認する
#     2: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が文字列でない、または空の場合
#   ]
# }
def _require_non_empty_str(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}は空でない文字列で指定してください")


# {
#   責務: [
#     _require_non_negative_int: 整数引数が0以上の通常の整数であることを検証する
#   ]
#   処理: [
#     1: 値が bool ではない int であることを確認する（bool は整数として扱わない）
#     2: 0未満でないことを確認する
#     3: 条件を満たさない場合は ValueError を送出する
#   ]
#   引数: [
#     name: エラーメッセージに出す引数名
#     value: 検証する値
#   ]
#   戻り値: [
#     None: 検証に成功した場合（値は変更しない）
#   ]
#   エラー: [
#     ValueError: 値が整数でない、bool、または0未満の場合
#   ]
# }
def _require_non_negative_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name}は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name}は0以上で指定してください")


# {
#   責務: [
#     CheckpointState: ジョブの完了した段階を表す不変のcheckpoint値
#   ]
#   フィールド: [
#     job_id: ジョブID（空でない文字列）
#     completed_stage: 完了した段階の番号（0始まり、0以上の整数）
#     logical_sequence: 保存順を表す論理順番号（保存時刻の代わり、0以上の整数）
#     input_fingerprint: 入力の指紋文字列（空でない文字列）
#   ]
#   処理: [
#     1: 生成時に各フィールドの型と値の範囲を検証する
#     2: 生成後は値を変更できないようにする（frozen）
#   ]
#   エラー: [
#     ValueError: フィールドの型が不正、または値が範囲外の場合
#   ]
# }
@dataclass(frozen=True)
class CheckpointState:
    job_id: str
    completed_stage: int
    logical_sequence: int
    input_fingerprint: str

    # {
    #   責務: [
    #     __post_init__: 生成直後のcheckpointの全フィールドを検証する
    #   ]
    #   処理: [
    #     1: job_id と input_fingerprint が空でない文字列であることを確認する
    #     2: completed_stage と logical_sequence が0以上の整数であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: 検証に成功した場合
    #   ]
    #   エラー: [
    #     ValueError: いずれかのフィールドが不正な場合
    #   ]
    # }
    def __post_init__(self) -> None:
        # 不正な値のcheckpointを作らせないため、生成時に全フィールドを検証する
        _require_non_empty_str("job_id", self.job_id)
        _require_non_negative_int("completed_stage", self.completed_stage)
        _require_non_negative_int("logical_sequence", self.logical_sequence)
        _require_non_empty_str("input_fingerprint", self.input_fingerprint)


# {
#   責務: [
#     resolve_resume_position: checkpointから再開すべき段階番号を決定する純粋関数
#   ]
#   処理: [
#     1: 入力指紋の型を検証し、last_known_stage が指定されていればその型と範囲を検証する
#     2: checkpointが無い場合は初回の既定位置（INITIAL_STAGE_INDEX）を返す
#     3: 保存時の指紋と今回の指紋が一致しない場合は再開を拒否する
#     4: 完了段階が last_known_stage より戻っている場合は再開を拒否する
#     5: 完了段階の次の段階番号を再開位置として返す
#   ]
#   引数: [
#     checkpoint: 保存済みのcheckpoint（無い場合はNone）
#     input_fingerprint: 今回の入力の指紋文字列
#     last_known_stage: 呼び出し元が直前に確認した段階番号（未確認の場合はNone）
#   ]
#   戻り値: [
#     int: 再開する段階番号（checkpointが無い場合は INITIAL_STAGE_INDEX）
#   ]
#   副作用: [
#     なし（引数・checkpointを変更せず、同じ入力には常に同じ結果を返す）
#   ]
#   エラー: [
#     CheckpointFingerprintMismatchError: 保存時と今回の入力の指紋が一致しない場合
#     CheckpointStageRegressionError: 完了段階が last_known_stage より小さい場合
#     ValueError: 引数の型や値が不正な場合
#   ]
# }
def resolve_resume_position(
    checkpoint: CheckpointState | None,
    input_fingerprint: str,
    last_known_stage: int | None = None,
) -> int:
    _require_non_empty_str("input_fingerprint", input_fingerprint)
    if last_known_stage is not None:
        _require_non_negative_int("last_known_stage", last_known_stage)

    # checkpointが無ければ初回として最初の段階から始める
    if checkpoint is None:
        return INITIAL_STAGE_INDEX

    # 入力が変わっていれば途中の結果は使えないため、暗黙に再開しない
    if checkpoint.input_fingerprint != input_fingerprint:
        raise CheckpointFingerprintMismatchError(
            f"checkpoint（job_id={checkpoint.job_id}）の入力指紋が一致しません"
        )

    # 段階番号が直前の確認値より戻っていれば、checkpointの破損または取り違えとして拒否する
    if last_known_stage is not None and checkpoint.completed_stage < last_known_stage:
        raise CheckpointStageRegressionError(
            f"checkpoint（job_id={checkpoint.job_id}）の段階番号が逆行しています: "
            f"{checkpoint.completed_stage} < {last_known_stage}"
        )

    # 完了済みの段階の次から再開する
    return checkpoint.completed_stage + 1
