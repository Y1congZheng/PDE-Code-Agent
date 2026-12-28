"""Reproducible numerical and fault-detection experiment. No model or network."""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pde_agent.poisson import PoissonProblem, evaluate_poisson, reference_code
from pde_agent.workflow import new_run, save_json


def faults(source):
    replacements = {
        "wrong_sign": ("modes = (sy.T", "modes = -(sy.T"),
        "equal_steps": ("problem[\"ly\"] / ny", "problem[\"lx\"] / nx"),
        "missing_left": ("b[:, 0] +=", "b[:, 0] += 0 *"),
        "transpose": ("return u", "return u.T"),
        "zero_boundary": ("return u", "u[0, :] = 0\n    return u"),
        "fine_grid_bias": ("return u", "u[1, 1] += 0.001 if nx >= 24 else 0.0\n    return u"),
    }
    for name, (old, new) in replacements.items():
        if source.count(old) != 1:
            raise RuntimeError(f"无法精确构造变异 {name}")
        yield name, source.replace(old, new)


def main():
    source = reference_code()
    problems = [PoissonProblem(1., 1., 8, 8, "sine"), PoissonProblem(),
                PoissonProblem(.75, 2., 16, 10, "mixed"), PoissonProblem(2., 1., 16, 12, "sine")]
    report = {"source_sha256": hashlib.sha256(source.encode()).hexdigest(), "api_calls": 0,
              "references": [], "mutations": {}}
    for p in problems:
        result, _ = evaluate_poisson(source, p)
        report["references"].append(result)
        print(p, result["passed"], result.get("diagnosis", ""), flush=True)
    for name, code in faults(source):
        result, _ = evaluate_poisson(code, problems[1])
        report["mutations"][name] = {"detected": not result["passed"], "failure": result["checks"][-1],
                                    "diagnosis": result.get("diagnosis")}
        print(name, result.get("diagnosis", "未检出"), flush=True)
    folder = new_run("poisson-evaluation")
    save_json(folder/"summary.json", report)
    print(folder)
    return all(r["passed"] for r in report["references"]) and all(
        r["detected"] for r in report["mutations"].values())


if __name__ == "__main__":
    sys.exit(0 if main() else 2)
