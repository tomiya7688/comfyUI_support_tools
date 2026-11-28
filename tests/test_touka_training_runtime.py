from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "nuno" / "_touka"))

from touka_training_runtime import (
    MAX_AUTO_WORKERS,
    group_size,
    loader_kwargs,
    resolve_runtime,
    should_step,
)


class ResolveRuntimeTests(unittest.TestCase):
    def test_cuda_enables_amp_pin_memory_and_workers(self):
        config = resolve_runtime(True, "auto", -1, cpu_count=8)
        self.assertEqual(config.device_type, "cuda")
        self.assertTrue(config.use_amp)
        self.assertTrue(config.pin_memory)
        self.assertTrue(config.non_blocking)
        self.assertEqual(config.num_workers, MAX_AUTO_WORKERS)

    def test_cpu_disables_amp_even_when_on(self):
        config = resolve_runtime(False, "on", -1, cpu_count=8)
        self.assertEqual(config.device_type, "cpu")
        self.assertFalse(config.use_amp)
        self.assertFalse(config.pin_memory)
        self.assertFalse(config.non_blocking)
        self.assertEqual(config.num_workers, 0)

    def test_amp_off_on_cuda(self):
        self.assertFalse(resolve_runtime(True, "off").use_amp)

    def test_explicit_workers_and_single_cpu(self):
        self.assertEqual(resolve_runtime(True, "auto", 3).num_workers, 3)
        self.assertEqual(resolve_runtime(True, "auto", -1, cpu_count=1).num_workers, 0)

    def test_invalid_values_rejected(self):
        with self.assertRaises(ValueError):
            resolve_runtime(True, "bf16")
        with self.assertRaises(ValueError):
            resolve_runtime(True, "auto", -2)


class LoaderAndAccumulationTests(unittest.TestCase):
    def test_loader_kwargs_prefetch_only_with_workers(self):
        self.assertNotIn("prefetch_factor", loader_kwargs(resolve_runtime(False)))
        kwargs = loader_kwargs(resolve_runtime(True, "auto", 2))
        self.assertEqual(
            (kwargs["num_workers"], kwargs["pin_memory"], kwargs["prefetch_factor"]), (2, True, 2)
        )

    def test_should_step_accumulates_and_flushes_tail(self):
        steps = [i for i in range(7) if should_step(i, 7, 3)]
        self.assertEqual(steps, [2, 5, 6])
        self.assertEqual([i for i in range(3) if should_step(i, 3, 1)], [0, 1, 2])

    def test_group_size_handles_tail_group(self):
        self.assertEqual([group_size(i, 7, 3) for i in range(7)], [3, 3, 3, 3, 3, 3, 1])
        self.assertEqual(group_size(4, 5, 4), 1)


if __name__ == "__main__":
    unittest.main()
