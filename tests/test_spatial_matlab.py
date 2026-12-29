"""Offline spatial-method and code generation checks. No MATLAB required here."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pde_agent.cli import main
from pde_agent.matlab import heat_matlab, poisson_matlab, save_matlab
from pde_agent.methods import make_spec
from pde_agent.poisson import (PoissonProblem, dense_probe, evaluate_poisson, fields,
                               poisson_run, prompt, reference_code)
from pde_agent.poisson_q1 import solve as q1
from pde_agent.poisson_spectral import solve as spectral
from pde_agent.problem import HeatProblem


class SpatialTests(unittest.TestCase):
    def test_nonuniform_rectangle_independent_probes(self):
        for space in ("fem-q1", "sine-spectral"):
            edge, error, _ = dense_probe(reference_code(space), space)
            self.assertLess(max(edge, error), 1e-12)

    def test_methods_cannot_be_substituted(self):
        for expected, wrong in (("fem-q1", "finite-difference"), ("sine-spectral", "fem-q1"),
                                ("finite-difference", "sine-spectral")):
            result, _ = evaluate_poisson(reference_code(wrong), PoissonProblem(spatial=expected))
            self.assertFalse(result["passed"])
            self.assertEqual(result["rows"], [])

    def test_q1_vs_collocation_eigenvalue(self):
        p = PoissonProblem(.85, 1.8, 10, 13, "sine")
        data, exact = fields(p, p.nx, p.ny)
        def eigen(k, length, n):
            z = np.pi*k/n
            return 6*(1-np.cos(z))/(2+np.cos(z))*(n/length)**2
        ratio = np.pi**2*(1/p.lx**2+4/p.ly**2)/(eigen(1,p.lx,p.nx)+eigen(2,p.ly,p.ny))
        np.testing.assert_allclose(q1(data, p.nx, p.ny), ratio*exact, atol=1e-13)
        np.testing.assert_allclose(spectral(data, p.nx, p.ny), exact, atol=1e-13)
        data["boundary"][0][2] = 1.
        with self.assertRaises(ValueError):
            spectral(data, p.nx, p.ny)

    def test_q1_convergence_and_fine_grid_bias(self):
        p = PoissonProblem(spatial="fem-q1")
        code = reference_code(p.spatial)
        result, _ = evaluate_poisson(code, p)
        self.assertTrue(result["passed"], result)
        self.assertAlmostEqual(result["rows"][-1]["order"], 2., delta=.03)
        wrong = code.replace("return u", "u[2,2] += 0.01 if nx>=24 else 0\n    return u")
        result, _ = evaluate_poisson(wrong, p)
        self.assertFalse(result["passed"])
        self.assertIn("残差", result["diagnosis"])
        self.assertIn("一致质量矩阵", prompt(p))

    def test_smooth_spectral_report_does_not_invent_order(self):
        p = PoissonProblem(nx=8, ny=10, spatial="sine-spectral", case="smooth")
        with tempfile.TemporaryDirectory() as tmp:
            folder, result = poisson_run(p, output=Path(tmp)/"run")
            self.assertTrue(result["passed"], result)
            self.assertTrue(all(r["order"] is None and r["linf_order"] is None for r in result["rows"]))
            self.assertGreater(result["rows"][0]["linf"], 1e-7)
            self.assertLess(result["rows"][-1]["linf"], 1e-12)
            html = (folder/"report.html").read_text(encoding="utf-8")
            self.assertIn("双正弦伪谱法", html)
            self.assertNotIn("五点差分", html)
            self.assertIn("连续特征值", (folder/"prompt.txt").read_text(encoding="utf-8"))

    def test_invalid_space(self):
        with self.assertRaises(ValueError):
            PoissonProblem(spatial="fem-p1")


class MatlabTests(unittest.TestCase):
    def test_all_heat_choices_and_time_grid(self):
        for space, marker in (("finite-difference","4*sin"), ("fem-p1","spdiags"),
                              ("sine-galerkin","double(j==mode)")):
            for option in ({"theta":.65},{"bdf_order":4},{"gbdf_order":3}):
                source = heat_matlab(HeatProblem(), 16, .003, make_spec(spatial=space, **option))
                self.assertIn("nt = 34;", source)
                self.assertIn(marker, source)
                self.assertIn("timeL2", source)
                self.assertNotIn("python", source.lower())

    def test_reject_unstable_or_unsupported_grid(self):
        with self.assertRaises(ValueError):
            heat_matlab(HeatProblem(), 32, .001, make_spec(theta=0, spatial="fem-p1"))
        with self.assertRaises(ValueError):
            heat_matlab(HeatProblem(), 32, .0001, make_spec(gbdf_order=3))

    def test_cli_offline_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.cli.DeepSeekClient") as model:
            path = Path(tmp)/"heat.m"
            self.assertEqual(main(["matlab","--output",str(path),"--bdf-order","3","--spatial","fem-p1"]),0)
            source = path.read_text(encoding="utf-8")
            self.assertIn("BDF3",source)
            self.assertIn("spdiags",source)
            with self.assertRaises(FileExistsError):
                save_matlab(path,"wrong")
            self.assertEqual(path.read_text(encoding="utf-8"),source)
            target = Path(tmp)/"poisson.m"
            self.assertEqual(main(["poisson","--spatial","sine-spectral","--matlab",str(target)]),0)
            self.assertIn("Bilinear harmonic lift",target.read_text(encoding="utf-8"))
            self.assertIn("%.6e", target.read_text(encoding="utf-8"))
            self.assertEqual(main(["poisson","--code","other.py","--matlab",str(target)]),2)
            with self.assertRaises(ValueError):
                save_matlab(Path(tmp)/"bad.txt",source)
            model.assert_not_called()

    def test_preview_both_windows_uses_current_selection(self):
        from pde_agent.gui import App
        from pde_agent.ui import create_root
        root = create_root()
        root.withdraw()
        try:
            app = App(root)
            app.spatial.set("fem-p1")
            app.time_family.set("BDF")
            app.bdf_order.set("2")
            with patch("pde_agent.gui.DeepSeekClient") as model, patch("pde_agent.matlab_ui.preview") as show:
                app.start("matlab")
                self.assertIn("BDF2",show.call_args.args[1])
                self.assertIn("spdiags",show.call_args.args[1])
                window = app.open_poisson()
                window.withdraw()
                window.spatial.set("sine-spectral")
                window.case.set("smooth")
                window.matlab()
                self.assertEqual(show.call_args.args[1],poisson_matlab(window.parameters()))
                model.assert_not_called()
            preview = window.matlab()
            preview.withdraw()
            preview.destroy()
            window.destroy()
        finally:
            root.update_idletasks()
            root.destroy()
