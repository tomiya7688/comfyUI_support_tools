import unittest
from dataclasses import FrozenInstanceError

# 実行時の import 先は PYTHONPATH=src で与える（テストファイル内で sys.path を書き換えない）
from comfyui_support_tools.shared.resource_budget import (
    AdmissionDecision,
    ResourceAmount,
    ResourceBudget,
    decide_admission,
)

# 判定テストで共通に使う予算（CPU 4枠、GPU 1枠、VRAM 8192MB、RAM 16384MB）
BUDGET = ResourceBudget(cpu_slots=4, gpu_slots=1, vram_budget_mb=8192, ram_budget_mb=16384)
# 使用量・要求量が空の値
EMPTY = ResourceAmount()


# {
#   責務: [
#     ResourceBudgetDecisionTest: 資源予算による実行・待機・拒否の判定と値オブジェクトの検証を行う
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: 余裕がある場合の実行、上限到達時の待機、総予算超過時の拒否を検証する
#     2: GPU段階だけ1並列、CPU前処理は複数並列になることを検証する
#     3: VRAM・RAMの上限なし（None）の扱いと、判定の決定性・不変性を検証する
#     4: 不正な引数（負数・bool・型違い）の拒否を検証する
#   ]
# }
class ResourceBudgetDecisionTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_runs_when_usage_plus_demand_fits: 使用量に要求量を足しても予算内なら実行になることを検証する
    #   ]
    #   処理: [
    #     1: CPU 2枠使用中に CPU 2枠の要求を与えて判定する
    #     2: 判定結果が RUN で、超過資源が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_runs_when_usage_plus_demand_fits(self):
        result = decide_admission(BUDGET, ResourceAmount(cpu_slots=2), ResourceAmount(cpu_slots=2))
        self.assertEqual(result.decision, AdmissionDecision.RUN)
        self.assertEqual(result.exceeded_resources, ())

    # {
    #   責務: [
    #     test_waits_when_cpu_slots_are_full: CPU枠が埋まっている時は待機になることを検証する
    #   ]
    #   処理: [
    #     1: CPU 4枠（上限いっぱい）使用中に CPU 1枠の要求を与えて判定する
    #     2: 判定結果が WAIT で、超過資源に CPU が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_waits_when_cpu_slots_are_full(self):
        result = decide_admission(BUDGET, ResourceAmount(cpu_slots=4), ResourceAmount(cpu_slots=1))
        self.assertEqual(result.decision, AdmissionDecision.WAIT)
        self.assertEqual(result.exceeded_resources, ("CPU",))

    # {
    #   責務: [
    #     test_rejects_when_demand_exceeds_total_budget: 要求量だけで総予算を超える時は拒否になることを検証する
    #   ]
    #   処理: [
    #     1: GPU 2枠の要求を、GPU総予算1枠に対して判定する（使用量は空）
    #     2: 判定結果が REJECT で、超過資源に GPU が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_when_demand_exceeds_total_budget(self):
        result = decide_admission(BUDGET, EMPTY, ResourceAmount(gpu_slots=2))
        self.assertEqual(result.decision, AdmissionDecision.REJECT)
        self.assertEqual(result.exceeded_resources, ("GPU",))

    # {
    #   責務: [
    #     test_reject_takes_precedence_over_wait: 総予算超過と現在の混雑が同時の時は拒否が優先されることを検証する
    #   ]
    #   処理: [
    #     1: GPU使用中（1枠）かつ GPU 2枠要求で判定する（総予算を超えるため待っても無理）
    #     2: 判定結果が REJECT になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reject_takes_precedence_over_wait(self):
        result = decide_admission(BUDGET, ResourceAmount(gpu_slots=1), ResourceAmount(gpu_slots=2))
        self.assertEqual(result.decision, AdmissionDecision.REJECT)

    # {
    #   責務: [
    #     test_gpu_stage_is_single_while_cpu_preprocessing_runs_in_parallel: GPU段階は1並列、CPU前処理は複数並列になることを検証する
    #   ]
    #   処理: [
    #     1: GPU 1枠使用中の状態で、2つ目のGPUジョブは待機になることを確認する
    #     2: 同じ状態で、CPU 1枠のジョブは実行になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_gpu_stage_is_single_while_cpu_preprocessing_runs_in_parallel(self):
        usage = ResourceAmount(cpu_slots=1, gpu_slots=1)
        gpu_job = decide_admission(BUDGET, usage, ResourceAmount(gpu_slots=1))
        cpu_job = decide_admission(BUDGET, usage, ResourceAmount(cpu_slots=1))
        self.assertEqual(gpu_job.decision, AdmissionDecision.WAIT)
        self.assertEqual(cpu_job.decision, AdmissionDecision.RUN)

    # {
    #   責務: [
    #     test_vram_limit_waits_and_rejects: VRAM上限の待機と総予算超過の拒否を検証する
    #   ]
    #   処理: [
    #     1: VRAM 8000MB使用中に 1000MB の要求を与えて WAIT になることを確認する
    #     2: VRAM総予算8192MBを超える 9000MB の要求で REJECT になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_vram_limit_waits_and_rejects(self):
        waiting = decide_admission(
            BUDGET, ResourceAmount(vram_mb=8000), ResourceAmount(vram_mb=1000)
        )
        rejected = decide_admission(BUDGET, EMPTY, ResourceAmount(vram_mb=9000))
        self.assertEqual(waiting.decision, AdmissionDecision.WAIT)
        self.assertEqual(waiting.exceeded_resources, ("VRAM",))
        self.assertEqual(rejected.decision, AdmissionDecision.REJECT)
        self.assertEqual(rejected.exceeded_resources, ("VRAM",))

    # {
    #   責務: [
    #     test_ram_limit_waits: RAM上限の超過で待機になることを検証する
    #   ]
    #   処理: [
    #     1: RAM 16000MB使用中に 1000MB の要求を与えて判定する
    #     2: 判定結果が WAIT で、超過資源が RAM であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ram_limit_waits(self):
        result = decide_admission(BUDGET, ResourceAmount(ram_mb=16000), ResourceAmount(ram_mb=1000))
        self.assertEqual(result.decision, AdmissionDecision.WAIT)
        self.assertEqual(result.exceeded_resources, ("RAM",))

    # {
    #   責務: [
    #     test_none_budget_means_unlimited_for_vram_and_ram: VRAM・RAMの上限が None の時は制限しないことを検証する
    #   ]
    #   処理: [
    #     1: VRAM・RAM上限なしの予算を作る
    #     2: 非常に大きいVRAM・RAMの要求でも REJECT にも WAIT にもならないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_none_budget_means_unlimited_for_vram_and_ram(self):
        budget = ResourceBudget(cpu_slots=1, gpu_slots=1)
        result = decide_admission(budget, EMPTY, ResourceAmount(vram_mb=10**9, ram_mb=10**9))
        self.assertEqual(result.decision, AdmissionDecision.RUN)

    # {
    #   責務: [
    #     test_multiple_exceeded_resources_are_listed_in_order: 複数資源が超過した時に全て順序通り列挙されることを検証する
    #   ]
    #   処理: [
    #     1: CPUとRAMが同時に上限を超える使用量・要求量で判定する
    #     2: 超過資源がCPU、RAMの順で返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_multiple_exceeded_resources_are_listed_in_order(self):
        result = decide_admission(
            BUDGET,
            ResourceAmount(cpu_slots=4, ram_mb=16384),
            ResourceAmount(cpu_slots=1, ram_mb=1),
        )
        self.assertEqual(result.decision, AdmissionDecision.WAIT)
        self.assertEqual(result.exceeded_resources, ("CPU", "RAM"))

    # {
    #   責務: [
    #     test_decision_is_deterministic_and_does_not_change_inputs: 同じ入力に同じ結果を返し、入力を変えないことを検証する
    #   ]
    #   処理: [
    #     1: 同じ入力で2回判定し、結果が一致することを確認する
    #     2: 判定後も使用量・要求量の値が変わらないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_decision_is_deterministic_and_does_not_change_inputs(self):
        usage = ResourceAmount(cpu_slots=3)
        demand = ResourceAmount(cpu_slots=2)
        first = decide_admission(BUDGET, usage, demand)
        second = decide_admission(BUDGET, usage, demand)
        self.assertEqual(first, second)
        self.assertEqual(usage, ResourceAmount(cpu_slots=3))
        self.assertEqual(demand, ResourceAmount(cpu_slots=2))

    # {
    #   責務: [
    #     test_value_objects_reject_invalid_amounts: 資源量と予算の不正な値（負数・bool・非整数）を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 負数、bool、小数の資源量と予算の生成が ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_value_objects_reject_invalid_amounts(self):
        with self.assertRaises(ValueError):
            ResourceAmount(cpu_slots=-1)
        with self.assertRaises(ValueError):
            ResourceAmount(gpu_slots=True)
        with self.assertRaises(ValueError):
            ResourceAmount(vram_mb=1.5)
        with self.assertRaises(ValueError):
            ResourceBudget(cpu_slots=-1, gpu_slots=1)
        with self.assertRaises(ValueError):
            ResourceBudget(cpu_slots=1, gpu_slots=1, ram_budget_mb=-1)

    # {
    #   責務: [
    #     test_decide_admission_rejects_wrong_argument_types: 判定関数に型の違う引数を渡した時に拒否することを検証する
    #   ]
    #   処理: [
    #     1: 予算の位置に None、使用量の位置に整数を渡して判定する
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_decide_admission_rejects_wrong_argument_types(self):
        with self.assertRaises(ValueError):
            decide_admission(None, EMPTY, EMPTY)
        with self.assertRaises(ValueError):
            decide_admission(BUDGET, 3, EMPTY)

    # {
    #   責務: [
    #     test_value_objects_are_frozen: 資源量・予算・判定結果の値が生成後に変更できないことを検証する
    #   ]
    #   処理: [
    #     1: ResourceBudget の cpu_slots への代入が FrozenInstanceError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_value_objects_are_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            BUDGET.cpu_slots = 99


if __name__ == "__main__":
    unittest.main()
