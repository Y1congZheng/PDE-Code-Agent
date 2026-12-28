import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from pde_agent.baseline import source
from pde_agent.cli import main
from pde_agent.execution import execute
from pde_agent.fidelity import ThetaSpec
from pde_agent.generated_tests import coverage_supplements, run_suite
from pde_agent.method_sources import source_for_spec
from pde_agent.methods import BDFSpec, GBDFSpec, spec_from_dict
from pde_agent.model import ModelResponseError, ROOT
from pde_agent.problem import HeatProblem
from pde_agent.reflection import reflect
from pde_agent.validation import evaluate
from pde_agent.workflow import agent_run


class IterationTests(unittest.TestCase):
    def test_candidate_exception_has_line_but_no_worker_path(self):
        with self.assertRaises(ValueError) as caught:
            execute("def solve(problem,nx,nt):\n return [0][7]", HeatProblem().to_dict(), 8, 1)
        self.assertIn("solve 第 2 行", str(caught.exception))
        self.assertNotIn("worker.py", str(caught.exception))

    def test_reflect_distinguishes_startup_and_recurrence(self):
        cases = json.loads((ROOT/"datasets/repair_cases.json").read_text(encoding="utf-8"))
        categories = {"Flash-fem_bdf2": "recurrence", "Pro-bdf3": "startup"}
        for case in cases:
            if case["id"] in categories:
                report = reflect(case["original"], spec_from_dict(case["method_spec"]),
                                 [{"name": "方法忠实性 1", "passed": False}])
                self.assertEqual(report["category"], categories[case["id"]])
                self.assertEqual(len(report["probes"]), 3)

    def test_failure_feedback_and_code_diff(self):
        correct = source("crank-nicolson")
        wrong = correct.replace("manufactured", "ignored")
        client = Mock(model="fake")
        client.generate.side_effect = [dict(missing_information=[], python_code=c, spatial_operator="centered-second")
                                       for c in (wrong, correct)]
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.write_report"):
            folder, result = agent_run(client, HeatProblem(), "test", "CN", verify=True, convergence=False,
                                       output=Path(tmp)/"run", method_spec=ThetaSpec(.5))
            self.assertEqual(result["status"], "passed")
            feedback = client.generate.call_args.args[-1][0]
            self.assertEqual(feedback["reflection"]["category"], "source")
            self.assertEqual(feedback["previous_code"], wrong)
            self.assertTrue((folder/"attempt-01/diagnosis.txt").is_file())
            self.assertIn("+", (folder/"attempt-02/changes.diff").read_text(encoding="utf-8"))

    def test_rejected_response_preserved_for_repair_without_execution(self):
        code = 'def solve(problem,nx,nt):\n raise ValueError("{}".format(nt))'
        client = Mock(model="fake")
        client.generate.side_effect = [ModelResponseError("候选代码不允许属性: format",
                                        json.dumps({"python_code": code}), {}), {"missing_information": ["需补充"]}]
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.evaluate") as evaluate_mock:
            agent_run(client, HeatProblem(), "test", "CN", verify=True, output=Path(tmp)/"run")
            feedback = client.generate.call_args.args[-1][0]
            self.assertEqual(feedback["reflection"]["category"], "policy")
            self.assertEqual(feedback["previous_code"], code)
            evaluate_mock.assert_not_called()

    def test_api_error_does_not_trigger_code_retry(self):
        client = Mock(model="fake")
        client.generate.side_effect = ValueError("模型 API 返回 HTTP 401")
        with tempfile.TemporaryDirectory() as tmp:
            agent_run(client, HeatProblem(), "test", "CN", verify=True, repairs=3, output=Path(tmp)/"run")
        self.assertEqual(client.generate.call_count, 1)

    def test_verify_cli_saves_failed_run_without_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as network:
            file = Path(tmp)/"bad.py"
            folder = Path(tmp)/"run"
            file.write_text("import os\ndef solve(problem,nx,nt):\n return []", encoding="utf-8")
            exit_code = main(["verify", "--theta", ".5", "--code", str(file), "--output", str(folder)])
            self.assertEqual(exit_code, 2)
            self.assertTrue((folder/"failure.json").is_file())
            self.assertFalse((folder/"results.json").exists())
            self.assertEqual(json.loads((folder/"reflection.json").read_text(encoding="utf-8"))["category"], "policy")
            network.assert_not_called()

    def test_missing_forcing_detected_in_previous_blind_spot(self):
        items = json.loads((ROOT/"datasets/coverage_suites.json").read_text(encoding="utf-8"))
        original = next(i["cases"] for i in items if "fa6976/bdf3/" in i["origin"])
        spec = BDFSpec(3)
        code = source_for_spec(spec).replace("manufactured", "ignored")
        extra = coverage_supplements(original, spec)
        self.assertEqual([c["coverage"] for c in extra], ["initial", "manufactured", "startup"])
        checks = run_suite(code, {"cases": original, "supplements": extra})["checks"]
        self.assertTrue(all(c["passed"] for c in checks if c["origin"] == "model"))
        self.assertEqual([c["name"] for c in checks if not c["passed"]], ["规则补充 · 有源演化"])

    def test_no_fake_forcing_coverage_or_gbdf_startup(self):
        spec = GBDFSpec(4)
        case = {"problem": HeatProblem(alpha=1/3.141592653589793**2, source_kind="manufactured").to_dict(),
                "nx": 9, "nt": 5}
        extra = coverage_supplements([case], spec)
        self.assertEqual([c["coverage"] for c in extra], ["initial", "decay", "manufactured"])
        self.assertTrue(run_suite(source_for_spec(spec), {"cases": [], "supplements": extra})["passed"])

    def test_low_order_gbdf_refinement_never_exceeds_cap(self):
        spec = GBDFSpec(2)
        result = evaluate(source_for_spec(spec), HeatProblem(), method_spec=spec)
        self.assertEqual([r["nt"] for r in result["time"]], [32, 64, 128, 256])
        self.assertAlmostEqual(result["time"][-1]["observed_order"], 2, delta=.4)
