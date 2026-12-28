"""Paired replay on frozen, accepted test cases. No model requests."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pde_agent.comparison import mutation_candidates
from pde_agent.generated_tests import coverage_supplements, run_suite
from pde_agent.methods import spec_from_dict
from pde_agent.workflow import new_run, save_json


def replay():
    data = (ROOT/"datasets/coverage_suites.json").read_bytes()
    folder = new_run("offline-coverage")
    rows = []
    for item in json.loads(data):
        spec = spec_from_dict(item["method_spec"])
        extra = coverage_supplements(item["cases"], spec)
        suite = {"cases": item["cases"], "supplements": extra}
        row = {"origin": item["origin"], "model": item["model"], "original_count": len(item["cases"]),
               "supplements": [case["coverage"] for case in extra], "before": {}, "after": {}}
        detail = {}
        for name, code in mutation_candidates(spec).items():
            result = run_suite(code, suite)
            detail[name] = result
            before = [r for r in result["checks"] if r["origin"] == "model"]
            row["before"][name] = bool(before) and all(r["passed"] for r in before)
            row["after"][name] = result["passed"]
        rows.append(row)
        save_json(folder/f"checks-{len(rows):02d}.json", detail)
        print(len(rows), row["origin"], row["supplements"], flush=True)
    summary = {"dataset_sha256": hashlib.sha256(data).hexdigest(), "api_calls": 0, "rows": rows,
               "suites": len(rows), "mutants": 3*len(rows)}
    for stage in ("before", "after"):
        summary[stage] = {"references_passed": sum(r[stage]["reference"] for r in rows),
                          "detected": sum(not passed for r in rows for name, passed in r[stage].items()
                                          if name != "reference")}
        print(stage, summary[stage])
    save_json(folder/"summary.json", summary)
    print(folder)
    return summary


if __name__ == "__main__":
    replay()
