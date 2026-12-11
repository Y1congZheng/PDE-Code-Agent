import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from pde_agent.exporting import export_solver

ROOT = Path(__file__).resolve().parents[1]


class ExportTests(unittest.TestCase):
    def test_exported_program_runs_without_importing_agent_package(self):
        source = ROOT/"checkpoints/stage-01/experiments/flash-cn/attempt-01"
        with tempfile.TemporaryDirectory() as tmp:
            folder = export_solver(source, Path(tmp)/"standalone")
            proc = subprocess.run([sys.executable, str(folder/"run_solver.py")], cwd=folder,
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            measured = json.loads((folder/"measured_errors.json").read_text())
            original = json.loads((source/"results.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(measured["l2"], original["single"]["l2"], delta=1e-12)
            self.assertTrue((folder/"solution.csv").is_file())
            self.assertFalse((folder/".env").exists())

    def test_export_does_not_overwrite_existing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"important.txt").write_text("keep")
            with self.assertRaises(FileExistsError):
                export_solver(ROOT/"checkpoints/stage-01/experiments/baseline-cn", folder)
            self.assertEqual((folder/"important.txt").read_text(), "keep")
