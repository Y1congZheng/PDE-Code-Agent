import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pde_agent.evaluation import CountedClient, run_evaluation, summarize


class FakeClient:
    model = "fake-evaluation-model"
    def __init__(self):
        self.requests = []
    def generate(self, *args, **kwargs):
        self.requests.append((args, kwargs))
        return {}


def write_dataset(folder):
    path = folder/"tasks.json"
    path.write_text(json.dumps({"tasks": [
        {"id": "solve1", "expected": "solve", "theta": 0.5},
        {"id": "solve2", "expected": "solve", "theta": 0.7},
        {"id": "clarify", "expected": "clarify", "method_text": "缺少校正项"}],
        "heldout_probes": [{"problem": {"length": 1.987654321}, "nx": 11, "nt": 2}]}), encoding="utf-8")
    return path


class EvaluationTests(unittest.TestCase):
    def test_call_budget_is_enforced_before_an_extra_request(self):
        base = FakeClient()
        client = CountedClient(base, 1)
        client.generate("a")
        with self.assertRaises(ValueError):
            client.generate("b")
        self.assertEqual(len(base.requests), 1)

    def test_skipped_cases_do_not_enter_success_denominators(self):
        rows = [{"expected": "solve", "first_joint_passed": False, "final_joint_passed": True},
                {"expected": "solve", "skipped": True}, {"expected": "clarify", "skipped": True}]
        result = summarize(rows, 2, 2)
        self.assertEqual(result["solve_tasks_attempted"], 1)
        self.assertEqual(result["final_joint_passed"], 1)
        self.assertEqual(result["tasks_skipped"], 2)

    def test_budget_skips_remaining_tasks_and_heldout_not_sent_to_model(self):
        base = FakeClient()
        def fake_agent(client, problem, description, method, **kwargs):
            client.generate(description, method, problem.to_dict())
            path = kwargs["output"]
            path.mkdir()
            return path, {"status": "passed", "attempts": [{"attempt": 1, "status": "passed"}]}
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.evaluation.agent_run", side_effect=fake_agent), patch("pde_agent.evaluation.heldout_result", return_value={"passed": True, "checks": []}):
            root = Path(tmp)
            _, result = run_evaluation(client=base, max_calls=1, output=root/"run", dataset_path=write_dataset(root), log=lambda _: None)
            self.assertEqual(result["metrics"]["tasks_skipped"], 2)
            self.assertEqual(result["metrics"]["api_calls"], 1)
            self.assertNotIn("1.987654321", repr(base.requests))
            self.assertTrue((root/"run/evaluation_report.md").is_file())

    def test_first_and_final_scores_use_paired_attempts(self):
        base = FakeClient()
        def fake_agent(client, problem, description, method, **kwargs):
            client.generate(description, method, problem.to_dict())
            path = kwargs["output"]
            path.mkdir()
            if kwargs["repairs"]:
                client.generate(description, method, problem.to_dict(), [{"visible_failure": True}])
                return path, {"status": "passed", "attempts": [
                    {"attempt": 1, "status": "checks_failed"}, {"attempt": 2, "status": "passed"}]}
            return path, {"status": "needs_clarification", "attempts": [{"attempt": 1, "status": "needs_clarification"}]}
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.evaluation.agent_run", side_effect=fake_agent), patch("pde_agent.evaluation.heldout_result", return_value={"passed": True, "checks": []}):
            root = Path(tmp)
            data = write_dataset(root)
            dataset = json.loads(data.read_text())
            dataset["tasks"] = [dataset["tasks"][0]]
            data.write_text(json.dumps(dataset))
            _, result = run_evaluation(client=base, max_calls=2, output=root/"run", dataset_path=data, log=lambda _: None)
            self.assertEqual(result["metrics"]["first_joint_passed"], 0)
            self.assertEqual(result["metrics"]["final_joint_passed"], 1)
            self.assertEqual(result["metrics"]["api_calls"], 2)
