import json
from pathlib import Path
import unittest
from pde_agent.code_benchmark import execute_code_test
from pde_agent.guard import validate_code

ROOT = Path(__file__).resolve().parents[1]


class StandardCodeTests(unittest.TestCase):
    def test_official_canonical_solutions_pass_bundled_tests(self):
        tasks = json.loads((ROOT/"datasets/humaneval/samples.json").read_text(encoding="utf-8"))
        for task in tasks:
            with self.subTest(task=task["task_id"]):
                result = execute_code_test(task["prompt"]+task["canonical_solution"], task)
                self.assertTrue(result["passed"], result)

    def test_incorrect_candidate_fails_official_assertions(self):
        task = json.loads((ROOT/"datasets/humaneval/samples.json").read_text(encoding="utf-8"))[0]
        result = execute_code_test("def has_close_elements(numbers, threshold):\n return False", task)
        self.assertFalse(result["passed"])

    def test_code_task_policy_does_not_weaken_pde_import_policy(self):
        validate_code("from typing import List\ndef f(x: List[float]):\n return x", entry_point="f")
        validate_code("from typing import Union\nimport math\ndef f(x):\n return math.floor(x)", entry_point="f")
        with self.assertRaises(ValueError):
            validate_code("from typing import List\ndef solve(problem,nx,nt):\n return []")
        with self.assertRaises(ValueError):
            validate_code("import os\ndef f(x):\n return x", entry_point="f")

    def test_code_worker_timeout(self):
        task = {"entry_point": "f", "test": "def check(candidate):\n candidate(0)"}
        result = execute_code_test("def f(x):\n while True:\n  pass", task, timeout=1)
        self.assertFalse(result["passed"])
        self.assertEqual(result["error"], "执行超时")
