from __future__ import annotations

import json
import unittest

from comfyui_support_tools.shared.candidate_history import CandidateHistory, CandidateRecord


# {
#   責務: [CandidateHistoryTests: 候補の系譜・結果の更新・保存と復元を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CandidateHistoryTests(unittest.TestCase):
    # {
    #   責務: [_sample_history: 根から2世代の候補を持つ履歴を作る]
    #   処理: [
    #     1: 根の候補 a を作る
    #     2: a の子 b を local_repair の結果として追加する
    #     3: b の子 c を parameter_adjust の結果として追加する
    #   ]
    #   引数: []
    #   戻り値: [CandidateHistory: a・b・c を含む履歴]
    # }
    def _sample_history(self) -> CandidateHistory:
        history = CandidateHistory()
        history = history.append(
            CandidateRecord("a", None, "comfyui", seed=1, params={"steps": 20}, score=0.4)
        )
        history = history.append(
            CandidateRecord("b", "a", "comfyui", seed=1, score=0.6, action="local_repair")
        )
        return history.append(
            CandidateRecord(
                "c", "b", "a1111", params={"cfg": 6.5}, score=0.7, action="parameter_adjust"
            )
        )

    # {
    #   責務: [test_lineage_runs_from_root_to_target: 系譜が根から対象までの順で返ることを確認する]
    #   処理: [
    #     1: 3候補の履歴を作る
    #     2: 末端の候補の系譜が a, b, c の順になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_lineage_runs_from_root_to_target(self) -> None:
        history = self._sample_history()
        self.assertEqual(history.lineage("c"), ("a", "b", "c"))
        self.assertEqual(history.lineage("a"), ("a",))

    # {
    #   責務: [test_append_does_not_change_original: 追加しても元の履歴が変わらないことを確認する]
    #   処理: [
    #     1: 元の履歴に候補を1つ足す
    #     2: 元の履歴の件数が変わらず、新しい履歴に候補が増えることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_append_does_not_change_original(self) -> None:
        original = self._sample_history()
        extended = original.append(CandidateRecord("d", "a", "comfyui"))
        self.assertEqual(len(original.records), 3)
        self.assertEqual(len(extended.records), 4)

    # {
    #   責務: [test_mark_updates_outcome_and_reason: 結果と理由が対象の候補だけ更新されることを確認する]
    #   処理: [
    #     1: 候補 c を selected として更新する
    #     2: c の結果と理由が更新され、a の結果は pending のままであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_mark_updates_outcome_and_reason(self) -> None:
        history = self._sample_history().mark("c", "selected", "最高スコアのため採用")
        self.assertEqual(history.get("c").outcome, "selected")
        self.assertEqual(history.get("c").reason, "最高スコアのため採用")
        self.assertEqual(history.get("a").outcome, "pending")

    # {
    #   責務: [test_round_trip_through_json: 保存したdictをJSONにして復元すると同じ系譜になることを確認する]
    #   処理: [
    #     1: 履歴をdictにしてJSON文字列に変換する
    #     2: JSONから dict を読み戻して CandidateHistory を復元する
    #     3: 系譜と記録が元と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_round_trip_through_json(self) -> None:
        history = self._sample_history()
        restored = CandidateHistory.from_dict(json.loads(json.dumps(history.to_dict())))
        self.assertEqual(restored, history)
        self.assertEqual(restored.lineage("c"), ("a", "b", "c"))

    # {
    #   責務: [test_rejects_duplicate_and_missing_parent: 重複IDと未登録の親を拒否することを確認する]
    #   処理: [
    #     1: 同じIDの候補を追加しようとしてValueErrorになることを確認する
    #     2: 登録されていない親を指定して追加しようとしてValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_and_missing_parent(self) -> None:
        history = self._sample_history()
        with self.assertRaises(ValueError):
            history.append(CandidateRecord("a", None, "comfyui"))
        with self.assertRaises(ValueError):
            history.append(CandidateRecord("z", "missing", "comfyui"))

    # {
    #   責務: [test_unknown_candidate_lookup_raises: 未登録の候補の系譜と結果更新が KeyError になることを確認する]
    #   処理: [
    #     1: 未登録IDの系譜を求めてKeyErrorになることを確認する
    #     2: 未登録IDの結果更新でKeyErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_candidate_lookup_raises(self) -> None:
        history = self._sample_history()
        with self.assertRaises(KeyError):
            history.lineage("missing")
        with self.assertRaises(KeyError):
            history.mark("missing", "rejected", "理由")


if __name__ == "__main__":
    unittest.main()
