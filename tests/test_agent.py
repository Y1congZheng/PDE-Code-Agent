import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pde_agent.baseline import source
from pde_agent.guard import validate_code
from pde_agent.execution import execute
from pde_agent.model import DeepSeekClient, ModelResponseError, parse_response
from pde_agent.problem import HeatProblem
from pde_agent.workflow import agent_run


def answer(code=None):
    return {"interpretation": "一维热方程", "method_summary": "CN",
            "assumptions": ["光滑解"], "missing_information": [],
            "expected_space_order": 2, "expected_time_order": 2,
            "spatial_operator": "centered-second", "python_code": code or source("crank-nicolson"),
            "requested_model": "test-model", "returned_model": "test-returned", "usage": {}}


class GuardAndAgentTests(unittest.TestCase):
    def test_real_question_does_not_require_a_fabricated_method_summary(self):
        data = {"missing_information": ["请提供gamma和校正项定义"]}
        parsed = parse_response(json.dumps(data))
        self.assertEqual(parsed["missing_information"], data["missing_information"])
        self.assertIn("response_warnings", parsed)
        with self.assertRaises(ValueError):
            parse_response('{"missing_information": []}')

    def test_malformed_model_response_preserves_raw_output_without_key(self):
        raw = {"model": "fake", "choices": [{"message": {"content": "not json"}}], "usage": {"total_tokens": 7}}
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(raw).encode())):
            with self.assertRaises(ModelResponseError) as caught:
                DeepSeekClient(api_key="test-only-key").generate("需求", "方法", HeatProblem().to_dict())
        self.assertEqual(caught.exception.raw_response["content"], "not json")
        self.assertEqual(caught.exception.raw_response["usage"]["total_tokens"], 7)
        self.assertNotIn("test-only-key", repr(caught.exception.raw_response))

    def test_invalid_grid_does_not_call_model_or_create_run(self):
        class FakeClient:
            model = "fake"
            def generate(self, *args):
                raise AssertionError("Invalid input must not reach the API")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"run"
            with self.assertRaises(ValueError):
                agent_run(FakeClient(), HeatProblem(), "需求", "方法", nx=1, output=folder)
            self.assertFalse(folder.exists())
    def test_no_missing_sentinel_is_normalized_but_real_questions_remain(self):
        data = answer()
        data["missing_information"] = ["无"]
        parsed = parse_response(json.dumps(data))
        self.assertEqual(parsed["missing_information"], [])
        self.assertEqual(parsed["raw_missing_information"], ["无"])
        data["missing_information"] = ["无边界条件说明"]
        self.assertEqual(parse_response(json.dumps(data))["missing_information"], ["无边界条件说明"])
        data["missing_information"] = ["无", "请说明gamma"]
        self.assertEqual(len(parse_response(json.dumps(data))["missing_information"]), 2)
        data.pop("python_code")
        data["missing_information"] = ["无"]
        self.assertEqual(parse_response(json.dumps(data))["missing_information"], ["无"])

    def test_worker_supports_string_cast_for_problem_fields(self):
        code = source("crank-nicolson").replace('if problem["source_kind"] == "manufactured":',
                                               'if str(problem["source_kind"]) == "manufactured":')
        self.assertEqual(len(execute(code, HeatProblem().to_dict(), 8, 16)), 9)

    def test_policy_rejects_io_reflection_and_unknown_imports(self):
        for body in ("import os", "open('secret')", "eval('1')", "getattr(np,'load')", "np.load('a')", "x.__class__"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                validate_code("import numpy as np\n" + body + "\ndef solve(problem,nx,nt):\n return np.zeros(nx+1)")

    def test_timeout_kills_infinite_loop(self):
        code = "def solve(problem,nx,nt):\n while True:\n  pass"
        with self.assertRaisesRegex(ValueError, "执行已终止"):
            execute(code, HeatProblem().to_dict(), 8, 1, timeout=1)

    def test_structured_response_and_clarification(self):
        data = answer()
        self.assertEqual(parse_response(json.dumps(data))["expected_time_order"], 2)
        data["missing_information"] = ["请提供首步启动格式"]
        data.pop("python_code")
        self.assertEqual(parse_response(json.dumps(data))["missing_information"], ["请提供首步启动格式"])
        with self.assertRaises(ValueError):
            parse_response('[]')

    def test_http_adapter_contract_and_no_key_in_results(self):
        fake_response = {"model": "returned-model", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer())}}], "usage": {"total_tokens": 12}}
        seen = {}
        def fake_open(request, timeout):
            seen.update({"url": request.full_url, "body": json.loads(request.data), "timeout": timeout})
            return io.BytesIO(json.dumps(fake_response).encode())
        with patch("urllib.request.urlopen", side_effect=fake_open):
            client = DeepSeekClient(model="deepseek-v4-pro", api_key="test-only-key")
            result = client.generate("需求", "方法", HeatProblem().to_dict())
        self.assertEqual(seen["url"], "https://api.deepseek.com/chat/completions")
        self.assertEqual(seen["body"]["model"], "deepseek-v4-pro")
        self.assertEqual(seen["body"]["thinking"], {"type": "disabled"})
        self.assertNotIn("test-only-key", json.dumps(result))
        self.assertEqual(result["returned_model"], "returned-model")

    def test_repair_preserves_failed_attempt_and_passed_attempt(self):
        class FakeClient:
            model = "test-only-model"
            def __init__(self):
                self.feedbacks = []
            def generate(self, description, method, problem, feedback):
                self.feedbacks.append(feedback.copy())
                return answer()
        client = FakeClient()
        failed = {"passed": False, "checks": [{"name": "时间经验阶", "passed": False}], "notes": ["阶数不符"]}
        passed = {"passed": True, "checks": [{"name": "时间经验阶", "passed": True}], "notes": []}
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.evaluate", side_effect=[failed, passed]), patch("pde_agent.workflow.write_report"):
            folder, summary = agent_run(client, HeatProblem(), "需求", "方法", repairs=1, verify=True, output=Path(tmp)/"run")
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(len(summary["attempts"]), 2)
            self.assertTrue((folder/"attempt-01"/"solver.py").exists())
            self.assertTrue((folder/"attempt-02"/"solver.py").exists())
            self.assertTrue(client.feedbacks[1])

    def test_missing_information_never_executes(self):
        class FakeClient:
            model = "test-only"
            def generate(self, *args):
                return {"missing_information": ["缺少边界格式"]}
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.evaluate") as evaluate_mock:
            _, summary = agent_run(FakeClient(), HeatProblem(), "需求", "不完整格式", verify=True, output=Path(tmp)/"run")
            self.assertEqual(summary["status"], "needs_clarification")
            evaluate_mock.assert_not_called()

    def test_generation_only_never_executes(self):
        class FakeClient:
            model = "test-only"
            def generate(self, *args):
                return answer()
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.evaluate") as evaluate_mock:
            folder, summary = agent_run(FakeClient(), HeatProblem(), "需求", "方法", output=Path(tmp)/"run")
            self.assertEqual(summary["status"], "generated_not_executed")
            self.assertTrue((folder/"attempt-01"/"solver.py").exists())
            evaluate_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
