import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from examples.replay import run_scripted_model, text_reply, tool_reply

ROOT = Path(__file__).resolve().parents[1]


class ReplayExampleTests(unittest.TestCase):
    def test_demo_recovers_and_exports_nested_artifact(self):
        with tempfile.TemporaryDirectory() as folder:
            # Deliberately set unusable real-service configuration: the replay
            # must send only to its own loopback endpoint, without this key.
            env = dict(os.environ, OPENAI_API_KEY="fixture-only-secret",
                       OPENAI_BASE_URL="https://invalid.example/v1")
            result = subprocess.run(
                [sys.executable, str(ROOT / "examples" / "replay.py")],
                cwd=folder, env=env, text=True, capture_output=True, timeout=40,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("固定", result.stdout)
            self.assertRegex(result.stdout, r"退出码 [1-9]\d*")
            self.assertIn("4950", result.stdout)
            self.assertIn("5050", result.stdout)
            self.assertIn("PASS", result.stdout)
            self.assertNotIn("fixture-only-secret", result.stdout + result.stderr)
            outputs = list(Path(folder).glob("mini-*"))
            self.assertEqual(len(outputs), 1)
            self.assertEqual((outputs[0] / "reports" / "answer.txt").read_text(), "5050\n")
            self.assertEqual((outputs[0] / "reports" / "sum.py").read_text(),
                             "print(sum(range(1, 101)))\n")


    def test_direct_answer_does_not_create_export(self):
        with tempfile.TemporaryDirectory() as folder:
            result, requests = run_scripted_model(
                "Just reply", [lambda _: text_reply("hello")], folder
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "hello")
            self.assertEqual(len(requests), 1)
            self.assertFalse(list(Path(folder).glob("mini-*")))

    def test_multiple_tool_results_keep_request_ids_and_order(self):
        def second(messages):
            self.assertEqual([item["role"] for item in messages],
                             ["system", "user", "assistant", "tool", "tool"])
            self.assertEqual([(item["tool_call_id"], item["content"].strip())
                              for item in messages[-2:]],
                             [("first", "退出码 0\none"), ("second", "退出码 0\ntwo")])
            return text_reply("received both")

        with tempfile.TemporaryDirectory() as folder:
            result, requests = run_scripted_model("Check both", [
                lambda _: tool_reply(("first", "echo one"), ("second", "echo two")),
                second,
            ], folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(requests), 2)
            self.assertIn("received both", result.stdout)

    def test_incomplete_model_response_does_not_export(self):
        with tempfile.TemporaryDirectory() as folder:
            result, requests = run_scripted_model("Write a file", [
                lambda _: tool_reply(("write", "echo saved > answer.txt")),
                lambda _: text_reply("partial", finish_reason="length"),
            ], folder)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("模型未完成回复：length", result.stderr)
            self.assertEqual(requests[1]["messages"][-1]["content"].strip(), "退出码 0")
            self.assertFalse(list(Path(folder).glob("mini-*")))

    def test_round_limit_does_not_report_success_or_export(self):
        with tempfile.TemporaryDirectory() as folder:
            result, requests = run_scripted_model("Keep acting", [
                lambda _, n=n: tool_reply((f"write-{n}", "echo saved > answer.txt"))
                for n in range(10)
            ], folder)
            self.assertEqual(len(requests), 10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("已达到 10 轮上限", result.stderr)
            self.assertFalse(list(Path(folder).glob("mini-*")))


if __name__ == "__main__":
    unittest.main()
