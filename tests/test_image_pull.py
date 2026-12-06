import importlib.util
from pathlib import Path
import subprocess
import unittest

spec = importlib.util.spec_from_file_location("pull_images", Path(__file__).resolve().parents[1] / "scripts/pull-images.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PullTests(unittest.TestCase):
    def fake(self, results):
        calls = []
        def runner(args):
            calls.append(args)
            code, message = results.pop(0)
            return subprocess.CompletedProcess(args, code, "", message)
        return runner, calls

    def test_exact_pin_uses_local_cache(self):
        runner, calls = self.fake([(0, "")])
        module.pull("test/image:latest@sha256:" + "a" * 64, runner=runner)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:3], ["docker", "image", "inspect"])

    def test_registry_retry_after_is_retried(self):
        runner, calls = self.fake([(1, "error from registry: retry-after: 210µs, allowed: 44000/minute"), (0, "")])
        waits = []
        module.pull("test/image:latest", runner=runner, sleep=waits.append)
        self.assertEqual(waits, [10])
        self.assertEqual(len(calls), 2)

    def test_pin_missing_locally_is_pulled(self):
        runner, calls = self.fake([(1, ""), (0, "")])
        module.pull("test/image@sha256:" + "b" * 64, runner=runner)
        self.assertEqual(calls[1][:2], ["docker", "pull"])

    def test_permanent_failure_is_not_retried(self):
        runner, calls = self.fake([(1, "manifest unknown")])
        waits = []
        with self.assertRaises(RuntimeError):
            module.pull("test/image:latest", runner=runner, sleep=waits.append)
        self.assertEqual(waits, [])
        self.assertEqual(len(calls), 1)

    def test_retries_are_bounded(self):
        runner, calls = self.fake([(1, "429 Too Many Requests")] * 3)
        waits = []
        with self.assertRaises(RuntimeError):
            module.pull("test/image:latest", runner=runner, sleep=waits.append, attempts=3)
        self.assertEqual(waits, [10, 20])


if __name__ == "__main__":
    unittest.main()
