import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from pde_agent.baseline import theta_source
from pde_agent.benchmark import metrics_for, run_benchmark
from pde_agent.fidelity import ThetaSpec, check_fidelity, dense_theta_reference
from pde_agent.problem import HeatProblem
from pde_agent.validation import evaluate
from pde_agent.workflow import agent_run


class FidelityTests(unittest.TestCase):
    def test_correct_theta_passes_and_same_order_substitute_fails(self):
        spec = ThetaSpec(0.65)
        self.assertTrue(all(c["passed"] for c in check_fidelity(theta_source(0.65), spec)))
        self.assertTrue(any(not c["passed"] for c in check_fidelity(theta_source(0.8), spec)))

    def test_missing_source_detected_in_manufactured_case(self):
        code = theta_source(0.65).replace('if problem["source_kind"] == "manufactured":', 'if False:')
        checks = check_fidelity(code, ThetaSpec(0.65))
        self.assertTrue(checks[0]["passed"])
        self.assertTrue(checks[1]["passed"])
        self.assertFalse(checks[2]["passed"])

    def test_dense_reference_ftcs_matches_hand_calculated_step(self):
        p = HeatProblem(final_time=0.001)
        nx = 6
        h = p.length/nx
        u = np.sin(np.pi*np.linspace(0, 1, nx+1))
        expected = u.copy()
        expected[1:-1] = u[1:-1]+p.final_time/h**2*(u[:-2]-2*u[1:-1]+u[2:])
        expected[[0, -1]] = 0
        np.testing.assert_allclose(dense_theta_reference(p, nx, 1, 0.0), expected, atol=1e-15)

    def test_exact_pde_answer_is_not_accepted_as_discrete_method(self):
        code = '''import numpy as np
def solve(problem,nx,nt):
 x=np.linspace(0,problem['length'],nx+1)
 k=problem['mode']*np.pi/problem['length']
 return np.exp(-problem['alpha']*k*k*problem['final_time'])*np.sin(k*x)
'''
        self.assertFalse(all(c["passed"] for c in check_fidelity(code, ThetaSpec(0.65))))

    def test_user_spec_overrides_model_claimed_orders(self):
        # Quick path still exercises method checks; no convergence run is claimed.
        result = evaluate(theta_source(0.65), HeatProblem(), expected_time_order=2,
                          method_spec=ThetaSpec(0.65), convergence=False)
        self.assertEqual(result["method_spec"]["expected_time_order"], 1)
        self.assertTrue(result["passed"])

    def test_invalid_spec(self):
        for theta in (float("nan"), -0.1, 1.1, True):
            with self.assertRaises(ValueError):
                ThetaSpec(theta)

    def test_offline_benchmark_never_initializes_model(self):
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.benchmark.DeepSeekClient") as client:
            path, result = run_benchmark(offline=True, output=Path(tmp)/"run", log=lambda _: None)
            client.assert_not_called()
            self.assertTrue(result["passed"])
            self.assertEqual(result["metrics"]["repair_tasks_attempted"], 0)
            self.assertEqual(result["metrics"]["seeded_faults_detected"], 2)
            self.assertTrue((path/"report.md").exists())

    def test_absent_repair_results_are_not_counted_as_failures(self):
        values = metrics_for([{"kind": "controlled_repair", "fault_detected": True, "repair_status": None}])
        self.assertEqual(values["repair_tasks_attempted"], 0)
        self.assertEqual(values["repair_tasks_passed"], 0)


if __name__ == "__main__":
    unittest.main()
