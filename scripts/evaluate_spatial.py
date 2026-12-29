"""Offline 2D spatial comparison with negative controls for method substitution."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pde_agent.poisson import CASES, SPACES, PoissonProblem, evaluate_poisson, reference_code
from pde_agent.workflow import new_run, save_json


def main():
    result = {"api_calls": 0, "references": [], "substitutions": []}
    for space in SPACES:
        for case in CASES:
            problem = PoissonProblem(nx=8, ny=10, case=case, spatial=space)
            run, _ = evaluate_poisson(reference_code(space), problem)
            print(space, case, run["passed"], run.get("diagnosis", ""), flush=True)
            result["references"].append(run)
        for other in SPACES:
            if other == space:
                continue
            run, _ = evaluate_poisson(reference_code(other), PoissonProblem(spatial=space))
            result["substitutions"].append(dict(requested=space, actual=other, detected=not run["passed"],
                                                 diagnosis=run.get("diagnosis")))
    folder = new_run("spatial-comparison")
    save_json(folder/"summary.json", result)
    print(folder)
    return all(r["passed"] for r in result["references"]) and all(
        r["detected"] for r in result["substitutions"])


if __name__ == "__main__":
    sys.exit(0 if main() else 2)
