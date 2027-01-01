"""Final-iteration regression tests. No live model, browser or MATLAB needed."""

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pde_agent.cli import main
from pde_agent.gui import App
from pde_agent.heat_preview import heat_plan
from pde_agent.methods import make_spec, validate_method_grid
from pde_agent.poisson import SPACES, PoissonProblem
from pde_agent.problem import HeatProblem
from pde_agent.spatial_comparison import compare_spatial, read_summary, validate_summary
from pde_agent.ui import create_root
from pde_agent.workflow import agent_run


class SpatialComparisonTests(unittest.TestCase):
    def test_matched_comparison_export_replay_and_no_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as network:
            folder = Path(tmp) / "comparison"
            self.assertEqual(main(["compare-spatial", "--output", str(folder)]), 0)
            result = read_summary(folder)
            self.assertTrue(result["passed"])
            self.assertEqual(result["api_calls"], 0)
            self.assertEqual(set(result["runs"]), set(SPACES))
            for space, run in result["runs"].items():
                self.assertEqual(run["problem"]["spatial"], space)
                self.assertEqual(
                    [(row["nx"], row["ny"]) for row in run["rows"]], [(8, 10), (16, 20), (32, 40)]
                )
                self.assertTrue((folder / space / "report.html").is_file())
            with (folder / "comparison.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 9)
            self.assertTrue(all(not r["order"] for r in rows[-3:]))
            html = (folder / "report.html").read_text(encoding="utf-8")
            self.assertIn("data:image/png;base64,", html)
            for label in SPACES.values():
                self.assertIn(label, html)
            before = (folder / "summary.json").read_bytes()
            self.assertEqual(main(["compare-spatial", "--output", str(folder)]), 2)
            root = create_root()
            root.withdraw()
            try:
                app = App(root)
                with (
                    patch("pde_agent.gui.ROOT", Path(tmp)),
                    patch("pde_agent.spatial_window.compare_spatial") as compute,
                ):
                    outputs = Path(tmp) / "outputs"
                    outputs.mkdir()
                    folder = folder.rename(outputs / "comparison")
                    app.select_page("history")
                    self.assertEqual(app.records.get_children(), ("comparison",))
                    app.view_record()
                    view = next(
                        w for w in root.winfo_children() if hasattr(w, "split") and hasattr(w, "table")
                    )
                    view.withdraw()
                    self.assertEqual(len(view.table.get_children()), 9)
                    view.zoom.invoke()
                    self.assertTrue(view.scaled.get())
                    self.assertIsNot(view.figure, view.full_figure)
                    view.zoom.invoke()
                    self.assertIs(view.figure, view.full_figure)
                    view.table.selection_set(view.table.get_children()[4])
                    with patch("pde_agent.poisson_ui.PoissonWindow") as details:
                        view.inspect()
                        self.assertEqual(details.call_args.args[1], folder / "fem-q1")
                    with patch(
                        "pde_agent.spatial_window.filedialog.asksaveasfilename",
                        return_value=str(Path(tmp) / "test.csv"),
                    ):
                        view.export("comparison.csv")
                    self.assertEqual(
                        (Path(tmp) / "test.csv").read_bytes(), (folder / "comparison.csv").read_bytes()
                    )
                    view.destroy()
                    compute.assert_not_called()
                self.assertEqual(before, (folder / "summary.json").read_bytes())
            finally:
                root.destroy()
            network.assert_not_called()

    def test_wrong_grid_cannot_be_combined(self):
        p = PoissonProblem()
        params = vars(p).copy()
        params.pop("spatial")
        runs = {s: dict(problem={**params, "spatial": s}, passed=False, rows=[]) for s in SPACES}
        data = {"kind": "poisson-comparison", "problem": params, "runs": runs, "passed": False}
        self.assertEqual(validate_summary(data), p)
        runs["fem-q1"]["problem"]["nx"] += 1
        with self.assertRaises(ValueError):
            validate_summary(data)

    def test_rejected_method_is_not_a_success(self):
        def failure(p, output):
            return output, dict(problem=vars(p), passed=False, rows=[], diagnosis="<test>")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("pde_agent.spatial_comparison.poisson_run", side_effect=failure),
        ):
            folder, result = compare_spatial(output=Path(tmp) / "fault")
            self.assertFalse(result["passed"])
            self.assertIn("&lt;test&gt;", (folder / "report.html").read_text(encoding="utf-8"))

    def test_bad_cli_grid_does_not_create_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "invalid"
            self.assertEqual(main(["compare-spatial", "--ny", "5", "--output", str(folder)]), 2)
            self.assertFalse(folder.exists())


class HeatPlanTests(unittest.TestCase):
    def test_preflight_before_model_or_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp, patch("pde_agent.workflow.new_run") as new_run:
            for space in ("finite-difference", "fem-p1", "sine-galerkin"):
                with self.assertRaisesRegex(ValueError, "不稳定"):
                    agent_run(
                        None,
                        HeatProblem(),
                        "heat",
                        "explicit",
                        32,
                        0.001,
                        output=Path(tmp) / space,
                        method_spec=make_spec(theta=0, spatial=space),
                    )
            new_run.assert_not_called()

    def test_stability_uses_spatial_operator_and_actual_step(self):
        p = HeatProblem()
        self.assertEqual(validate_method_grid(p, 32, 0.0004, make_spec(theta=0)), 250)
        for space in ("fem-p1", "sine-galerkin"):
            with self.assertRaisesRegex(ValueError, "不稳定"):
                validate_method_grid(p, 32, 0.0004, make_spec(theta=0, spatial=space))
            self.assertEqual(validate_method_grid(p, 32, 0.003, make_spec(theta=0.5, spatial=space)), 34)

    def test_navigation_input_changes_and_custom_text(self):
        root = create_root()
        root.withdraw()
        try:
            with patch("pde_agent.gui.DeepSeekClient") as client:
                app = App(root)
                with patch("pde_agent.matlab_ui.preview") as show:
                    app.start("matlab")
                    self.assertIn("theta = 0.5", show.call_args.args[1])
                app.fields["dt"].set("0.003")
                self.assertEqual(app.stats[2].get(), "34")
                app.spatial.set("fem-p1")
                app.time_family.set("BDF")
                app.select_page("editor")
                self.assertIn("一致质量矩阵", app.method_text.get("1.0", "end"))
                self.assertIn("BDF", app.method_text.get("1.0", "end"))
                app.set_method_text("手写公式")
                app.select_page("heat")
                app.bdf_order.set("4")
                app.select_page("editor")
                self.assertEqual(app.method_text.get("1.0", "end-1c"), "手写公式")
                app.fill_method()
                self.assertNotEqual(app.method_text.get("1.0", "end-1c"), "手写公式")
                app.fields["nx"].set("")
                self.assertIsNone(app.curve.problem)
                self.assertEqual(app.stats[0].get(), "—")
                with patch("pde_agent.gui.messagebox.showerror") as error:
                    app.start("verify")
                error.assert_called_once()
                client.assert_not_called()
                app.fields["nx"].set("32")
                app.time_family.set("GBDF")
                app.fields["dt"].set("0.00001")
                with self.assertRaisesRegex(ValueError, "GBDF"):
                    heat_plan(app)
                app.fields["dt"].set("0.002")
                self.assertIsNotNone(app.curve.problem)
        finally:
            root.destroy()
