import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pde_agent.cli import main
from pde_agent.execution import execute_poisson
from pde_agent.guard import validate_code
from pde_agent.poisson import PoissonProblem, dense_probe, evaluate_poisson, fields, poisson_run, reference_code
from pde_agent.poisson_solver import solve


class PoissonTests(unittest.TestCase):
    def test_pasted_python_or_one_markdown_block(self):
        from pde_agent.poisson_ui import pasted_source
        code = "def solve(problem,nx,ny):\n return []\n"
        self.assertEqual(pasted_source(code), code)
        fenced = "说明\n```python\n"+code+"```\n"
        self.assertEqual(pasted_source(fenced), code)
        for invalid in ("", fenced+fenced, "```sh\nls\n```"):
            with self.assertRaises(ValueError):
                pasted_source(invalid)

    def test_continuous_solution_fails_discrete_residual(self):
        code = reference_code().replace("    return u", """    if nx >= 8:
        x = np.arange(nx+1)[None, :] / nx
        y = np.arange(ny+1)[:, None] / ny
        return np.sin(np.pi*x)*np.sin(2*np.pi*y)
    return u""")
        result, _ = evaluate_poisson(code, PoissonProblem(case="sine"))
        self.assertFalse(result["passed"])
        self.assertIn("残差", result["diagnosis"])
        self.assertFalse(result["rows"])

    def test_validate_before_execution(self):
        for opts in ({"nx": 7}, {"ny": 33}, {"lx": 0}, {"ly": float("nan")}, {"case": "other"}, {"nx": True}):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                PoissonProblem(**opts)
        with self.assertRaises(ValueError):
            execute_poisson(reference_code(), {}, 4, 129)

    def test_signature_and_restrictions_are_separate(self):
        code = reference_code()
        validate_code(code, poisson=True)
        with self.assertRaises(ValueError):
            validate_code(code)
        for extra in ("import os", "open('file')", "exec('1')", "np.load('file')"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate_code(extra+"\n"+code, poisson=True)

    def test_dense_non_square_probe(self):
        edge, deviation, _ = dense_probe(reference_code())
        self.assertEqual(edge, 0.)
        self.assertLess(deviation, 1e-12)

    def test_equation_based_hints_for_different_failures(self):
        source = reference_code()
        for old, new, expected in (("modes = (", "modes = -(", "符号相反"),
                                    ('problem["ly"] / ny', 'problem["lx"] / nx', "纵向权重"),
                                    ("b[:, -1] +=", "b[:, -1] += 0 *", "右边界")):
            result, _ = evaluate_poisson(source.replace(old, new), PoissonProblem())
            self.assertFalse(result["passed"])
            self.assertIn(expected, result["diagnosis"])

    def test_discrete_eigenvalue_and_exact_field_separated(self):
        p = PoissonProblem(lx=2., ly=1., nx=12, ny=10, case="sine")
        data, exact = fields(p, p.nx, p.ny)
        self.assertEqual(set(data), {"lx", "ly", "rhs", "boundary"})
        u = solve(data, p.nx, p.ny)
        lam = (np.pi/p.lx)**2 + (2*np.pi/p.ly)**2
        disc = (2*p.nx/p.lx*np.sin(np.pi/(2*p.nx)))**2 + (2*p.ny/p.ly*np.sin(np.pi/p.ny))**2
        np.testing.assert_allclose(u, exact*lam/disc, atol=1e-13)
        self.assertGreater(np.max(np.abs(u-exact)), 1e-3)

    def test_linear_lift_for_nonzero_edges(self):
        p = PoissonProblem()
        data, _ = fields(p, p.nx, p.ny)
        data["rhs"] = np.zeros((p.ny+1, p.nx+1)).tolist()
        target = np.linspace(0, 1, p.nx+1)[None, :] + 2*np.linspace(0, 1, p.ny+1)[:, None]
        np.testing.assert_allclose(solve(data, p.nx, p.ny), target, atol=1e-13)

    def test_wrong_shape_and_nonreal_output_stop_early(self):
        for expr in ("np.zeros((nx+1,ny+1))", "np.full((ny+1,nx+1),np.inf)",
                     "np.zeros((ny+1,nx+1))+1j"):
            code = "import numpy as np\ndef solve(problem,nx,ny):\n return "+expr
            result, image = evaluate_poisson(code, PoissonProblem())
            self.assertFalse(result["passed"])
            self.assertIn("实数", result["diagnosis"])
            self.assertFalse(result["rows"])
            self.assertIsNone(image)

    def test_late_fault_fails_without_exporting_success_plot(self):
        code = reference_code().replace("return u", "u[1,1] += 0.1 if nx > 12 else 0\n    return u")
        with tempfile.TemporaryDirectory() as tmp:
            folder, result = poisson_run(PoissonProblem(), code, Path(tmp)/"fail")
            self.assertFalse(result["passed"])
            self.assertEqual(len(result["rows"]), 1)
            self.assertIn("残差", (folder/"prompt.txt").read_text(encoding="utf-8"))
            self.assertFalse((folder/"poisson.png").exists())
            self.assertFalse((folder/"field.csv").exists())
            self.assertTrue((folder/"report.html").is_file())

    def test_reference_fields_convergence_and_gui(self):
        from pde_agent.gui import App
        from pde_agent.ui import create_root
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as network:
            folder, result = poisson_run(PoissonProblem(), output=Path(tmp)/"run")
            self.assertTrue(result["passed"])
            self.assertEqual(result["api_calls"], 0)
            self.assertEqual(len(result["rows"]), 3)
            fine = result["rows"][-1]
            for key in ("order", "linf_order"):
                self.assertAlmostEqual(fine[key], 2., delta=.05)
            self.assertLess(fine["residual"], 1e-8)
            html = (folder/"report.html").read_text(encoding="utf-8")
            self.assertIn("data:image/png;base64,", html)
            with (folder/"field.csv").open(encoding="utf-8-sig") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 49*65)
            root = create_root()
            root.withdraw()
            try:
                app = App(root)
                view = app.open_poisson(folder)
                view.withdraw()
                self.assertEqual(len(view.table.get_children()), 3)
                self.assertIn("验证通过", view.status.get())
                self.assertIsNotNone(view.figure)
                view.destroy()
            finally:
                root.update_idletasks()
                root.destroy()
            network.assert_not_called()

    def test_cli_invalid_local_solver_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as network:
            folder = Path(tmp)/"run"
            path = Path(tmp)/"wrong.py"
            path.write_text("import os\ndef solve(problem,nx,ny):\n return []", encoding="utf-8")
            args = ["poisson", "--case", "sine", "--code", str(path), "--output", str(folder)]
            self.assertEqual(main(args), 2)
            saved = (folder/"summary.json").read_bytes()
            self.assertFalse(json.loads(saved)["passed"])
            self.assertEqual(main(args), 2)
            self.assertEqual(saved, (folder/"summary.json").read_bytes())
            network.assert_not_called()

    def test_escaped_failure_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, result = poisson_run(PoissonProblem(), 'def solve(problem,nx,ny):\n raise ValueError("<b>test</b>")',
                                         Path(tmp)/"run")
            self.assertFalse(result["passed"])
            self.assertIn("&lt;b&gt;test", (folder/"report.html").read_text(encoding="utf-8"))
