"""Revalidate an existing model response without making another API call."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pde_agent.fidelity import ThetaSpec
from pde_agent.methods import make_spec, spec_from_dict
from pde_agent.model import parse_response
from pde_agent.problem import HeatProblem
from pde_agent.reporting import write_report
from pde_agent.validation import evaluate
from pde_agent.workflow import new_run, save_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--theta", type=float)
    group.add_argument("--bdf-order", type=int, choices=range(1,7))
    group.add_argument("--gbdf-order", type=int, choices=range(1,7))
    parser.add_argument("--startup", choices=("backward-euler","extrapolated-euler"))
    parser.add_argument("--spatial", choices=("finite-difference","fem-p1","sine-galerkin"),default="finite-difference")
    parser.add_argument("--output")
    args = parser.parse_args()
    raw = args.response.read_text(encoding="utf-8")
    answer = parse_response(raw)
    folder = new_run("replay", args.output)
    (folder / "response.original.json").write_text(raw, encoding="utf-8")
    save_json(folder / "response.normalized.json", answer)
    if answer["missing_information"]:
        save_json(folder / "summary.json", {"status": "needs_clarification", "questions": answer["missing_information"], "new_api_calls": 0})
        return 2
    request_path = args.response.parent.parent / "request.json"
    if not request_path.is_file():
        raise ValueError("找不到原始request.json，无法确认对应问题参数。")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    problem = HeatProblem(**request["problem"])
    spec = make_spec(args.theta,args.bdf_order,args.startup,args.spatial,gbdf_order=args.gbdf_order)
    if spec is None:
        if not request.get("method_spec"):
            raise ValueError("请提供独立方法规格，或选择具有method_spec的原实验。")
        spec = spec_from_dict(request["method_spec"])
    code = answer["python_code"]
    (folder / "solver.py").write_text(code, encoding="utf-8")
    result = evaluate(code, problem, request["nx"], request["requested_dt"], method_spec=spec)
    result.update({"provenance": "已有API输出的本地重放 / 未重新调用模型",
                   "original_response": str(args.response.resolve()), "new_api_calls": 0,
                   "expected_space_order": spec.to_dict()["expected_space_order"], "expected_time_order": spec.time_order})
    write_report(result, folder)
    save_json(folder / "summary.json", {"passed": result["passed"], "new_api_calls": 0,
              "normalizations": answer.get("response_normalizations", [])})
    print(json.dumps({"output": str(folder), "passed": result["passed"], "new_api_calls": 0}, ensure_ascii=False))
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
