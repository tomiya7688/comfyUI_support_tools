import unittest

# 実行時の import 先は PYTHONPATH=src で与える（テストファイル内で sys.path を書き換えない）
from comfyui_support_tools.shared.target_frame_sampling import (
    COUNT_MODE_CANDIDATE,
    COUNT_MODE_TARGET_KEPT,
    EXHAUSTED_MAX_ATTEMPTS,
    EXHAUSTED_RESERVE,
    FILTER_DROPPED,
    FILTER_KEPT,
    GENERATION_INITIAL,
    GENERATION_REPLACEMENT,
    STATUS_COMPLETE,
    STATUS_INSUFFICIENT,
    FrameCandidate,
    sample_candidate_count_frames,
    sample_target_kept_frames,
)


# {
#   責務: [
#     make_candidates: 連番の候補列をテスト用に作る
#   ]
#   処理: [
#     1: start から count 件の FrameCandidate を作る
#     2: 時刻は candidate_id 秒、bin は bin_of で決める
#   ]
#   引数: [
#     start: 最初の candidate_id
#     count: 作る件数
#     bin_of: candidate_id を受け取り time_bin を返す関数
#   ]
#   戻り値: [
#     candidates: 作った候補のlist
#   ]
# }
def make_candidates(start, count, bin_of):
    return [
        FrameCandidate(candidate_id=i, requested_time=float(i), time_bin=bin_of(i))
        for i in range(start, start + count)
    ]


# {
#   責務: [
#     ids_of: 候補ID の一覧を取り出す
#   ]
#   処理: [
#     1: 各 SampledFrame / DroppedFrame の candidate_id を集める
#   ]
#   引数: [
#     frames: SampledFrame または DroppedFrame の列
#   ]
#   戻り値: [
#     ids: candidate_id のlist
#   ]
# }
def ids_of(frames):
    return [frame.candidate.candidate_id for frame in frames]


# {
#   責務: [
#     SamplingCandidateCountTest: 候補枚数モードの振る舞いを確認する
#   ]
#   処理: [
#     1: drop された分は補充せず、keep 分だけを返すことを確認する
#     2: keep が 0 件でも例外にならないことを確認する
#   ]
#   フィールド: [
#     なし（unittest.TestCase の既定フィールドのみ）
#   ]
# }
class SamplingCandidateCountTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_drop_分は減ったまま返る: 100候補から30件drop でも70件のまま complete になる
    #   ]
    #   処理: [
    #     1: 偶数IDだけ keep するフィルタで100候補を評価する
    #     2: 補充が無く、keep 件数が 50 件（偶数）であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_drop_分は減ったまま返る(self):
        candidates = make_candidates(0, 100, lambda i: i % 10)
        result = sample_candidate_count_frames(candidates, 100, lambda c: c.candidate_id % 2 == 0)
        self.assertEqual(result.count_mode, COUNT_MODE_CANDIDATE)
        self.assertEqual(result.status, STATUS_COMPLETE)
        self.assertEqual(result.exhausted_reason, "")
        self.assertEqual(len(result.kept), 50)
        self.assertEqual(len(result.dropped), 50)
        self.assertEqual(result.replacement_attempts, 0)
        self.assertTrue(all(f.generation == GENERATION_INITIAL for f in result.kept))
        self.assertTrue(all(f.filter_result == FILTER_KEPT for f in result.kept))
        self.assertTrue(all(f.filter_result == FILTER_DROPPED for f in result.dropped))

    # {
    #   責務: [
    #     test_100候補で70枚keep: 30件dropした場合も正常に70件を返す
    #   ]
    #   処理: [
    #     1: 先頭30件だけ drop するフィルタで100候補を評価する
    #     2: keep が 70 件、状態が complete であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_100候補で70枚keep(self):
        candidates = make_candidates(0, 100, lambda i: 0)
        result = sample_candidate_count_frames(candidates, 100, lambda c: c.candidate_id >= 30)
        self.assertEqual(len(result.kept), 70)
        self.assertEqual(result.status, STATUS_COMPLETE)

    # {
    #   責務: [
    #     test_全件drop_でも例外にならない: keep が 0 件でも complete の空結果を返す
    #   ]
    #   処理: [
    #     1: 全候補を drop するフィルタで評価する
    #     2: kept が空、状態が complete であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_全件drop_でも例外にならない(self):
        candidates = make_candidates(0, 5, lambda i: 0)
        result = sample_candidate_count_frames(candidates, 5, lambda c: False)
        self.assertEqual(result.kept, ())
        self.assertEqual(result.status, STATUS_COMPLETE)

    # {
    #   責務: [
    #     test_件数不一致は拒否する: requested_count と候補件数が違う場合に ValueError を送出する
    #   ]
    #   処理: [
    #     1: 候補3件に対して requested_count=4 を渡す
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_件数不一致は拒否する(self):
        candidates = make_candidates(0, 3, lambda i: 0)
        with self.assertRaises(ValueError):
            sample_candidate_count_frames(candidates, 4, lambda c: True)


# {
#   責務: [
#     SamplingTargetKeptTest: 目標keep枚数モードの補充・系譜・打ち切りを確認する
#   ]
#   処理: [
#     1: drop された分だけ補充し、目標枚数を満たすことを確認する
#     2: 補充が尽きた・評価上限に達した場合に理由を返し、無限ループしないことを確認する
#     3: 同じ入力と seed で同じ結果になり、入力の並び順に依存しないことを確認する
#     4: 補充が同じ時間帯から優先されることを確認する
#   ]
#   フィールド: [
#     なし（unittest.TestCase の既定フィールドのみ）
#   ]
# }
class SamplingTargetKeptTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_drop分を補充して目標枚数を満たす: 100指定で30件dropされても最終100枚を出せる
    #   ]
    #   処理: [
    #     1: 先頭30件を drop する初期候補100件と、十分な補充候補を用意する
    #     2: 採用が100件、状態が complete、補充世代が30件であることを確認する
    #     3: 各補充の replaced_candidate_id が drop された初期候補であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_drop分を補充して目標枚数を満たす(self):
        initial = make_candidates(0, 100, lambda i: i % 10)
        reserve = make_candidates(1000, 300, lambda i: i % 10)
        result = sample_target_kept_frames(
            initial,
            reserve,
            target_count=100,
            seed=7,
            max_attempts=1000,
            is_kept=lambda c: c.candidate_id >= 30 or c.candidate_id >= 1000,
        )
        self.assertEqual(result.count_mode, COUNT_MODE_TARGET_KEPT)
        self.assertEqual(result.status, STATUS_COMPLETE)
        self.assertEqual(result.exhausted_reason, "")
        self.assertEqual(len(result.kept), 100)
        replacements = [f for f in result.kept if f.generation == GENERATION_REPLACEMENT]
        self.assertEqual(len(replacements), 30)
        dropped_initial_ids = set(range(30))
        self.assertTrue(all(f.replaced_candidate_id in dropped_initial_ids for f in replacements))
        self.assertEqual(result.replacement_attempts, 30)

    # {
    #   責務: [
    #     test_補充候補が尽きたら理由を返す: keep 可能な補充がなければ insufficient で止まる
    #   ]
    #   処理: [
    #     1: 初期候補の全件を drop し、補充候補も全件 drop になる入力を用意する
    #     2: 状態が insufficient、理由が reserve_exhausted であることを確認する
    #     3: 補充候補を全件評価して止まり、採用は0件であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_補充候補が尽きたら理由を返す(self):
        initial = make_candidates(0, 10, lambda i: 0)
        reserve = make_candidates(100, 5, lambda i: 0)
        result = sample_target_kept_frames(
            initial, reserve, 10, seed=1, max_attempts=100, is_kept=lambda c: False
        )
        self.assertEqual(result.status, STATUS_INSUFFICIENT)
        self.assertEqual(result.exhausted_reason, EXHAUSTED_RESERVE)
        self.assertEqual(result.kept, ())
        self.assertEqual(result.replacement_attempts, 5)

    # {
    #   責務: [
    #     test_評価上限で打ち切る: max_attempts に達したら無限に補充せず理由を返す
    #   ]
    #   処理: [
    #     1: 補充候補が多数あり、全件 drop になる入力を用意する
    #     2: max_attempts=5 で評価し、評価回数が5、理由が max_attempts_reached であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_評価上限で打ち切る(self):
        initial = make_candidates(0, 3, lambda i: 0)
        reserve = make_candidates(100, 1000, lambda i: 0)
        result = sample_target_kept_frames(
            initial, reserve, 3, seed=2, max_attempts=5, is_kept=lambda c: False
        )
        self.assertEqual(result.status, STATUS_INSUFFICIENT)
        self.assertEqual(result.exhausted_reason, EXHAUSTED_MAX_ATTEMPTS)
        self.assertEqual(result.replacement_attempts, 5)

    # {
    #   責務: [
    #     test_同じseedで同じ結果になる: 同じ入力と seed なら採用IDと系譜が完全に一致する
    #   ]
    #   処理: [
    #     1: 同じ入力で2回サンプリングする
    #     2: 採用IDの並びと補充元IDの並びが一致することを確認する
    #     3: 補充候補の入力順を逆にしても同じ結果になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_同じseedで同じ結果になる(self):
        initial = make_candidates(0, 20, lambda i: i % 4)
        reserve = make_candidates(100, 80, lambda i: i % 4)

        # {
        #   責務: [
        #     is_kept: candidate_id が3の倍数でなければkeepする決定的なフィルタ
        #   ]
        #   処理: [
        #     1: candidate_id を3で割った余りが0でなければ True を返す
        #   ]
        #   引数: [
        #     c: 評価する FrameCandidate
        #   ]
        #   戻り値: [
        #     kept: keepする場合 True
        #   ]
        # }
        def is_kept(c):
            return c.candidate_id % 3 != 0

        first = sample_target_kept_frames(initial, reserve, 20, 42, 500, is_kept)
        second = sample_target_kept_frames(initial, reserve, 20, 42, 500, is_kept)
        reversed_input = sample_target_kept_frames(
            initial, list(reversed(reserve)), 20, 42, 500, is_kept
        )
        self.assertEqual(ids_of(first.kept), ids_of(second.kept))
        self.assertEqual(
            [f.replaced_candidate_id for f in first.kept],
            [f.replaced_candidate_id for f in second.kept],
        )
        self.assertEqual(ids_of(first.kept), ids_of(reversed_input.kept))
        self.assertEqual(first.sampled_timestamps, second.sampled_timestamps)

    # {
    #   責務: [
    #     test_補充は同じ時間帯を優先する: dropされた時間帯と同じbinから優先して補充される
    #   ]
    #   処理: [
    #     1: bin 0 と bin 5 の初期候補からそれぞれ1件ずつ drop する
    #     2: 各 bin に十分な補充候補（すべて keep）を用意する
    #     3: 補充のbinが、補充元の drop 候補の bin と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_補充は同じ時間帯を優先する(self):
        initial = [
            FrameCandidate(0, 0.0, 0),
            FrameCandidate(1, 1.0, 5),
            FrameCandidate(2, 2.0, 0),
            FrameCandidate(3, 3.0, 5),
        ]
        reserve = make_candidates(100, 200, lambda i: 0 if i % 2 == 0 else 5)
        dropped = {0, 1}

        result = sample_target_kept_frames(
            initial,
            reserve,
            4,
            seed=9,
            max_attempts=1000,
            is_kept=lambda c: c.candidate_id not in dropped,
        )
        self.assertEqual(result.status, STATUS_COMPLETE)
        bin_of_origin = {0: 0, 1: 5}
        for frame in result.kept:
            if frame.generation == GENERATION_REPLACEMENT:
                origin_bin = bin_of_origin[frame.replaced_candidate_id]
                self.assertEqual(frame.candidate.time_bin, origin_bin)

    # {
    #   責務: [
    #     test_補充がbinに無ければ近い時間帯から補う: 同じbinが尽きても極端に離れた時間帯を選ばない
    #   ]
    #   処理: [
    #     1: bin 0 の候補だけ drop し、bin 1 の補充候補だけを用意する
    #     2: 補充が bin 1 から選ばれ、補充が完了することを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_補充がbinに無ければ近い時間帯から補う(self):
        initial = [FrameCandidate(0, 0.0, 0), FrameCandidate(1, 1.0, 0)]
        reserve = [FrameCandidate(100, 10.0, 1), FrameCandidate(101, 11.0, 1)]
        result = sample_target_kept_frames(
            initial,
            reserve,
            2,
            seed=3,
            max_attempts=10,
            is_kept=lambda c: c.candidate_id >= 100,
        )
        self.assertEqual(result.status, STATUS_COMPLETE)
        self.assertEqual({f.candidate.time_bin for f in result.kept}, {1})

    # {
    #   責務: [
    #     test_補充がbinごとに偏らない: drop の時間帯分布に比例して補充が選ばれる
    #   ]
    #   処理: [
    #     1: bin 0 と bin 9 の初期候補からそれぞれ5件ずつ drop する（各 bin の末尾側）
    #     2: 補充候補は両 bin に十分な数を用意し、すべて keep 可能にする
    #     3: 補充の bin 別件数が drop の bin 別件数（各5件）と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_補充がbinごとに偏らない(self):
        initial = make_candidates(0, 20, lambda i: 0 if i < 10 else 9)
        reserve = make_candidates(100, 200, lambda i: 0 if i % 2 == 0 else 9)
        result = sample_target_kept_frames(
            initial,
            reserve,
            20,
            seed=11,
            max_attempts=1000,
            is_kept=lambda c: c.candidate_id >= 100 or c.candidate_id % 10 < 5,
        )
        self.assertEqual(result.status, STATUS_COMPLETE)
        replacement_bins = [
            f.candidate.time_bin for f in result.kept if f.generation == GENERATION_REPLACEMENT
        ]
        self.assertEqual(len(replacement_bins), 10)
        self.assertEqual(replacement_bins.count(0), 5)
        self.assertEqual(replacement_bins.count(9), 5)

    # {
    #   責務: [
    #     test_不正な引数は拒否する: 件数不一致・重複ID・負の上限・bool の seed を拒否する
    #   ]
    #   処理: [
    #     1: 初期候補の件数が target_count と違う場合に ValueError になることを確認する
    #     2: 候補IDが重複する場合に ValueError になることを確認する
    #     3: max_attempts が負、seed が bool の場合に ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_不正な引数は拒否する(self):
        initial = make_candidates(0, 3, lambda i: 0)
        reserve = make_candidates(10, 3, lambda i: 0)
        keep_all = lambda c: True  # noqa: E731
        with self.assertRaises(ValueError):
            sample_target_kept_frames(initial, reserve, 4, 1, 10, keep_all)
        with self.assertRaises(ValueError):
            sample_target_kept_frames(initial, initial, 3, 1, 10, keep_all)
        with self.assertRaises(ValueError):
            sample_target_kept_frames(initial, reserve, 3, 1, -1, keep_all)
        with self.assertRaises(ValueError):
            sample_target_kept_frames(initial, reserve, 3, True, 10, keep_all)


# {
#   責務: [
#     FrameCandidateValidationTest: 候補値オブジェクトの検証と時刻順の出力を確認する
#   ]
#   処理: [
#     1: 不正な requested_time・candidate_id・time_bin を拒否することを確認する
#     2: sampled_timestamps が要求時刻の昇順で返ることを確認する
#   ]
#   フィールド: [
#     なし（unittest.TestCase の既定フィールドのみ）
#   ]
# }
class FrameCandidateValidationTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_不正な候補値は拒否する: 負の時刻・無限大・負のIDを拒否する
    #   ]
    #   処理: [
    #     1: requested_time が負、無限大の場合に ValueError になることを確認する
    #     2: candidate_id と time_bin が負の場合に ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_不正な候補値は拒否する(self):
        with self.assertRaises(ValueError):
            FrameCandidate(0, -1.0, 0)
        with self.assertRaises(ValueError):
            FrameCandidate(0, float("inf"), 0)
        with self.assertRaises(ValueError):
            FrameCandidate(-1, 0.0, 0)
        with self.assertRaises(ValueError):
            FrameCandidate(0, 0.0, -1)

    # {
    #   責務: [
    #     test_sampled_timestampsは昇順: 採用frameの要求時刻が時刻順に並ぶ
    #   ]
    #   処理: [
    #     1: 時刻が逆順の初期候補を用意してサンプリングする
    #     2: sampled_timestamps が昇順であることを確認する
    #   ]
    #   引数: []
    #   戻り値: [
    #     None: アサーションの成否で判定する
    #   ]
    # }
    def test_sampled_timestampsは昇順(self):
        initial = [FrameCandidate(i, float(10 - i), 0) for i in range(5)]
        result = sample_candidate_count_frames(initial, 5, lambda c: True)
        self.assertEqual(result.sampled_timestamps, tuple(sorted(result.sampled_timestamps)))


if __name__ == "__main__":
    unittest.main()
