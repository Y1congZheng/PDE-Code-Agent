import math
import unittest
import numpy as np
from pde_agent.baseline import source
from pde_agent.execution import execute
from pde_agent.problem import HeatProblem, errors, observed_order
from pde_agent.validation import evaluate


class NumericsTests(unittest.TestCase):
    def test_large_finite_error_does_not_overflow_when_squared(self):
        measured=errors([0,1e200,0],[0,0,0],.5)
        self.assertTrue(math.isfinite(measured['l2']))
        self.assertIsNone(observed_order(math.inf,1e-4,.1,.05))
        self.assertTrue(math.isfinite(observed_order(1e-10,1e300,.1,.05)))

    def test_semidiscrete_reference_against_matrix_eigendecomposition(self):
        # Independent dense matrix exponential, without the sine eigenvalue formula.
        for kind in ("decay", "manufactured"):
            p = HeatProblem(alpha=0.7, length=1.3, final_time=0.15, mode=2, source_kind=kind)
            nx = 18
            h = p.length/nx
            matrix = p.alpha/h**2 * (np.diag(np.full(nx-1, -2.0)) +
                     np.diag(np.ones(nx-2), 1) + np.diag(np.ones(nx-2), -1))
            values, vectors = np.linalg.eigh(matrix)
            x = np.linspace(0, p.length, nx+1)
            initial = np.sin(p.mode*np.pi*x[1:-1]/p.length)
            coefficients = vectors.T @ initial
            decay = np.exp(values*p.final_time)
            expected = vectors @ (decay*coefficients)
            if kind == "manufactured":
                c = p.alpha*(p.mode*np.pi/p.length)**2-1
                expected += vectors @ (c*(np.exp(-p.final_time)-decay)/(-values-1)*coefficients)
            np.testing.assert_allclose(p.semidiscrete_exact(nx)[1:-1], expected, atol=2e-14)

    def test_endpoint_quadrature_and_roundoff_order(self):
        self.assertAlmostEqual(errors([1, 1, 1], [0, 0, 0], 0.5)["l2"], 1.0)
        self.assertAlmostEqual(observed_order(0.04, 0.01, 0.2, 0.1), 2.0)
        self.assertIsNone(observed_order(1e-15, 1e-16, 0.2, 0.1))

    def test_cn_one_step_against_independent_dense_system(self):
        p = HeatProblem()
        nx, nt = 8, 10
        params = p.to_dict()
        params["final_time"] = p.final_time/nt
        actual = execute(source("crank-nicolson"), params, nx, 1)
        h = p.length/nx
        r = p.alpha*params["final_time"]/h**2
        initial = p.exact(np.linspace(0, p.length, nx+1), 0)
        matrix = np.diag(np.full(nx-1, 1+r)) + np.diag(np.full(nx-2, -r/2), 1) + np.diag(np.full(nx-2, -r/2), -1)
        rhs = (1-r)*initial[1:-1] + r/2*(initial[:-2]+initial[2:])
        np.testing.assert_allclose(actual[1:-1], np.linalg.solve(matrix, rhs), atol=1e-14)

    def test_three_methods_have_expected_temporal_orders(self):
        p = HeatProblem()
        for method, expected in (("ftcs", 1), ("backward-euler", 1), ("crank-nicolson", 2)):
            with self.subTest(method=method):
                nx = 12
                ref = p.semidiscrete_exact(nx)
                coarse = errors(execute(source(method), p.to_dict(), nx, 128), ref, p.length/nx)["l2"]
                fine = errors(execute(source(method), p.to_dict(), nx, 256), ref, p.length/nx)["l2"]
                order = observed_order(coarse, fine, p.final_time/128, p.final_time/256)
                self.assertAlmostEqual(order, expected, delta=0.03)

    def test_cn_end_to_end_spatial_and_temporal_validation(self):
        result = evaluate(source("crank-nicolson"), HeatProblem(), expected_time_order=2)
        self.assertTrue(result["passed"], result["checks"])
        self.assertAlmostEqual(result["space"][-1]["observed_order"], 2, delta=0.03)
        self.assertAlmostEqual(result["time"][-1]["observed_order"], 2, delta=0.03)

    def test_stability_and_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "Unstable"):
            execute(source("ftcs"), HeatProblem().to_dict(), 32, 10)
        with self.assertRaises(ValueError):
            HeatProblem(alpha=math.nan)
        with self.assertRaises(ValueError):
            execute(source("crank-nicolson"), HeatProblem().to_dict(), 1000, 10)

    def test_candidate_return_shape_and_nonfinite_are_rejected(self):
        for code in ('import numpy as np\ndef solve(problem,nx,nt):\n return np.zeros(nx)',
                     'import numpy as np\ndef solve(problem,nx,nt):\n return np.full(nx+1,np.inf)'):
            with self.assertRaisesRegex(ValueError, "有限实数"):
                execute(code, HeatProblem().to_dict(), 8, 10)

    def test_unsupported_spatial_operator_skips_temporal_reference(self):
        result = evaluate(source("crank-nicolson"), HeatProblem(), spatial_operator="other", convergence=False)
        self.assertEqual(result["time"], [])


if __name__ == "__main__":
    unittest.main()
