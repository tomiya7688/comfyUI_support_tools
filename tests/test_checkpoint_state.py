import unittest
from dataclasses import FrozenInstanceError

# 実行時の import 先は PYTHONPATH=src で与える（テストファイル内で sys.path を書き換えない）
from comfyui_support_tools.shared.checkpoint_state import (
    INITIAL_STAGE_INDEX,
    CheckpointFingerprintMismatchError,
    CheckpointResumeError,
    CheckpointStageRegressionError,
    CheckpointState,
    resolve_resume_position,
)

# 同じ入力指紋を持つcheckpointを作るための共通の既定値
FINGERPRINT = "input-abc"


# {
#   責務: [
#     make_checkpoint: テスト用のCheckpointStateを組み立てる
#   ]
#   処理: [
#     1: ジョブIDを固定値にする
#     2: 論理順番号を段階番号と同じ値にしてCheckpointStateを生成する
#   ]
#   引数: [
#     completed_stage: 完了した段階の番号
#     fingerprint: 入力の指紋文字列（既定値は FINGERPRINT）
#   ]
#   戻り値: [
#     CheckpointState: 生成したcheckpoint
#   ]
# }
def make_checkpoint(completed_stage: int, fingerprint: str = FINGERPRINT) -> CheckpointState:
    return CheckpointState(
        job_id="job-1",
        completed_stage=completed_stage,
        logical_sequence=completed_stage,
        input_fingerprint=fingerprint,
    )


# {
#   責務: [
#     CheckpointStateTest: checkpoint値と再開位置決定の振る舞いを検証する
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: 初回の既定位置、再開位置、指紋不一致、段階番号の逆行を検証する
#     2: 決定性と不変性、checkpoint生成時の検証を検証する
#   ]
# }
class CheckpointStateTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_initial_position_without_checkpoint_is_zero: checkpointが無い初回は段階0から始まることを検証する
    #   ]
    #   処理: [
    #     1: checkpointにNoneを渡して再開位置を求める
    #     2: 既定位置が0であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_initial_position_without_checkpoint_is_zero(self):
        self.assertEqual(resolve_resume_position(None, FINGERPRINT), INITIAL_STAGE_INDEX)
        self.assertEqual(INITIAL_STAGE_INDEX, 0)

    # {
    #   責務: [
    #     test_initial_position_ignores_last_known_stage_when_no_checkpoint: checkpointが無い場合は確認済み段階があっても既定位置になることを検証する
    #   ]
    #   処理: [
    #     1: checkpointがNoneで last_known_stage を3にして再開位置を求める
    #     2: 既定位置の0が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_initial_position_ignores_last_known_stage_when_no_checkpoint(self):
        self.assertEqual(resolve_resume_position(None, FINGERPRINT, 3), 0)

    # {
    #   責務: [
    #     test_resume_position_is_next_stage_after_completed: 完了済み段階の次が再開位置になることを検証する
    #   ]
    #   処理: [
    #     1: 完了段階2のcheckpointから再開位置を求める
    #     2: 再開位置が3であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resume_position_is_next_stage_after_completed(self):
        self.assertEqual(resolve_resume_position(make_checkpoint(2), FINGERPRINT), 3)

    # {
    #   責務: [
    #     test_resume_position_accepts_same_stage_as_last_known: 直前の確認段階と同じなら逆行扱いせず再開することを検証する
    #   ]
    #   処理: [
    #     1: 完了段階2のcheckpointと last_known_stage 2 で再開位置を求める
    #     2: 再開位置が3であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resume_position_accepts_same_stage_as_last_known(self):
        self.assertEqual(resolve_resume_position(make_checkpoint(2), FINGERPRINT, 2), 3)

    # {
    #   責務: [
    #     test_resume_position_accepts_advanced_stage: 直前の確認段階より進んだcheckpointから再開できることを検証する
    #   ]
    #   処理: [
    #     1: 完了段階5のcheckpointと last_known_stage 2 で再開位置を求める
    #     2: 再開位置が6であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resume_position_accepts_advanced_stage(self):
        self.assertEqual(resolve_resume_position(make_checkpoint(5), FINGERPRINT, 2), 6)

    # {
    #   責務: [
    #     test_fingerprint_mismatch_is_rejected: 入力指紋が一致しない場合に再開を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 別の指紋を持つcheckpointから再開位置を求める
    #     2: CheckpointFingerprintMismatchError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fingerprint_mismatch_is_rejected(self):
        with self.assertRaises(CheckpointFingerprintMismatchError):
            resolve_resume_position(make_checkpoint(1, "other-input"), FINGERPRINT)

    # {
    #   責務: [
    #     test_fingerprint_mismatch_is_a_resume_error: 再開拒否の例外が共通基底で捕捉できることを検証する
    #   ]
    #   処理: [
    #     1: 指紋不一致と段階逆行の例外クラスが CheckpointResumeError の派生であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fingerprint_mismatch_is_a_resume_error(self):
        self.assertTrue(issubclass(CheckpointFingerprintMismatchError, CheckpointResumeError))
        self.assertTrue(issubclass(CheckpointStageRegressionError, CheckpointResumeError))

    # {
    #   責務: [
    #     test_stage_regression_is_rejected: 完了段階が直前の確認段階より戻っている場合に拒否することを検証する
    #   ]
    #   処理: [
    #     1: 完了段階1のcheckpointと last_known_stage 2 で再開位置を求める
    #     2: CheckpointStageRegressionError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stage_regression_is_rejected(self):
        with self.assertRaises(CheckpointStageRegressionError):
            resolve_resume_position(make_checkpoint(1), FINGERPRINT, 2)

    # {
    #   責務: [
    #     test_fingerprint_is_checked_before_stage_regression: 指紋不一致と段階逆行が同時の場合は指紋不一致を優先することを検証する
    #   ]
    #   処理: [
    #     1: 指紋が違い段階も逆行するcheckpointで再開位置を求める
    #     2: CheckpointFingerprintMismatchError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fingerprint_is_checked_before_stage_regression(self):
        with self.assertRaises(CheckpointFingerprintMismatchError):
            resolve_resume_position(make_checkpoint(0, "other-input"), FINGERPRINT, 5)

    # {
    #   責務: [
    #     test_resolve_is_deterministic: 同じ入力では同じ再開位置を返し、checkpointを変えないことを検証する
    #   ]
    #   処理: [
    #     1: 同じ入力で5回再開位置を求める
    #     2: 全ての結果が同じ値であることを確認する
    #     3: checkpointが呼び出し前と同じ値のままであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolve_is_deterministic(self):
        checkpoint = make_checkpoint(4)
        results = {resolve_resume_position(checkpoint, FINGERPRINT, 1) for _ in range(5)}
        self.assertEqual(results, {5})
        self.assertEqual(checkpoint, make_checkpoint(4))

    # {
    #   責務: [
    #     test_checkpoint_is_immutable: checkpointが生成後に書き換えられないことを検証する
    #   ]
    #   処理: [
    #     1: checkpointの完了段階へ代入を試みる
    #     2: FrozenInstanceError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_is_immutable(self):
        checkpoint = make_checkpoint(1)
        with self.assertRaises(FrozenInstanceError):
            checkpoint.completed_stage = 2

    # {
    #   責務: [
    #     test_checkpoint_rejects_empty_job_id: 空白のみのジョブIDのcheckpointを生成させないことを検証する
    #   ]
    #   処理: [
    #     1: 空白のみのジョブIDで CheckpointState を生成する
    #     2: ValueError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_rejects_empty_job_id(self):
        with self.assertRaises(ValueError):
            CheckpointState("  ", 0, 0, FINGERPRINT)

    # {
    #   責務: [
    #     test_checkpoint_rejects_negative_stage: 負の段階番号のcheckpointを生成させないことを検証する
    #   ]
    #   処理: [
    #     1: 完了段階-1で CheckpointState を生成する
    #     2: ValueError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_rejects_negative_stage(self):
        with self.assertRaises(ValueError):
            CheckpointState("job-1", -1, 0, FINGERPRINT)

    # {
    #   責務: [
    #     test_checkpoint_rejects_bool_stage: bool を段階番号として受け付けないことを検証する
    #   ]
    #   処理: [
    #     1: 完了段階に True を指定して CheckpointState を生成する
    #     2: ValueError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_rejects_bool_stage(self):
        with self.assertRaises(ValueError):
            CheckpointState("job-1", True, 0, FINGERPRINT)

    # {
    #   責務: [
    #     test_checkpoint_rejects_empty_fingerprint: 空の指紋のcheckpointを生成させないことを検証する
    #   ]
    #   処理: [
    #     1: 空文字の指紋で CheckpointState を生成する
    #     2: ValueError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_checkpoint_rejects_empty_fingerprint(self):
        with self.assertRaises(ValueError):
            CheckpointState("job-1", 0, 0, "")

    # {
    #   責務: [
    #     test_resolve_rejects_invalid_last_known_stage: 不正な確認済み段階番号を再開判定の前に拒否することを検証する
    #   ]
    #   処理: [
    #     1: last_known_stage に -1 を指定して再開位置を求める
    #     2: ValueError が送出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolve_rejects_invalid_last_known_stage(self):
        with self.assertRaises(ValueError):
            resolve_resume_position(make_checkpoint(1), FINGERPRINT, -1)


if __name__ == "__main__":
    unittest.main()
