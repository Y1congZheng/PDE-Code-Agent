"""Export a numerical solver and a standalone reproduction script, without keys."""
import hashlib
import json
from pathlib import Path
from .guard import validate_code
from .problem import HeatProblem

DRIVER = '''"""Run: python run_solver.py. Requires only NumPy."""
import csv
import json
from pathlib import Path
import numpy as np
from solver import solve

root = Path(__file__).resolve().parent
config = json.loads((root / "problem.json").read_text(encoding="utf-8"))
problem = config["problem"]
nx, nt = config["nx"], config["nt"]
values = np.asarray(solve(problem, nx, nt), dtype=float)
if values.shape != (nx + 1,) or not np.all(np.isfinite(values)):
    raise ValueError("Solver returned invalid values.")
x = np.linspace(0, problem["length"], nx + 1)
wave = problem["mode"] * np.pi / problem["length"]
rate = problem["alpha"] * wave**2 if problem["source_kind"] == "decay" else 1.0
reference = np.exp(-rate * problem["final_time"]) * np.sin(wave * x)
delta = values - reference
weights = np.ones(nx + 1)
weights[[0, -1]] = 0.5
measured = {"nx": nx, "nt": nt, "dt": problem["final_time"] / nt,
            "l2": float(np.sqrt(problem["length"] / nx * np.dot(weights, delta**2))),
            "linf": float(np.max(np.abs(delta)))}
if config.get("spatial_discretization") == "fem-p1":
    points, quadrature = np.polynomial.legendre.leggauss(6)
    h = problem["length"] / nx
    locations = x[:-1,None] + h*(points[None,:]+1)/2
    approximation = values[:-1,None]*(1-points[None,:])/2 + values[1:,None]*(1+points[None,:])/2
    analytic = np.exp(-rate*problem["final_time"])*np.sin(wave*locations)
    measured["l2"] = float(np.sqrt(h/2*np.sum((approximation-analytic)**2*quadrature[None,:])))
with (root / "solution.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["x", "numerical", "analytic", "error"])
    writer.writerows(zip(x, values, reference, delta))
(root / "measured_errors.json").write_text(json.dumps(measured, indent=2), encoding="utf-8")
print(json.dumps(measured, indent=2))
print("Saved solution.csv and measured_errors.json")
'''


def locate_attempt(folder):
    folder = Path(folder)
    if (folder/"solver.py").is_file():
        return folder
    attempts = sorted(path.parent for path in folder.glob("attempt-*/solver.py"))
    if not attempts:
        raise ValueError("请选择含solver.py的单次实验目录或模型轮次，不能导出批量评测总目录。")
    return attempts[-1]


def export_solver(folder, destination):
    attempt = locate_attempt(folder)
    code = (attempt/"solver.py").read_text(encoding="utf-8-sig")
    validate_code(code)
    result_path = attempt/"results.json"
    if result_path.is_file():
        result = json.loads(result_path.read_text(encoding="utf-8"))
        config = {"problem": result["problem"], "nx": result["single"]["nx"], "nt": result["single"]["nt"],
                  "spatial_discretization": result.get("spatial_discretization","finite-difference")}
    else:
        import math
        request_path = attempt.parent/"request.json"
        if not request_path.is_file():
            raise ValueError("未找到问题参数，无法导出可复现程序。请先完成一次数值验证。")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        config = {"problem": request["problem"], "nx": request["nx"],
                  "nt": max(1, math.ceil(request["problem"]["final_time"]/request["requested_dt"])),
                  "spatial_discretization": (request.get("method_spec") or {}).get("spatial","finite-difference")}
    HeatProblem(**config["problem"])
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    (destination/"solver.py").write_text(code, encoding="utf-8")
    (destination/"run_solver.py").write_text(DRIVER, encoding="utf-8")
    (destination/"problem.json").write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    (destination/"requirements.txt").write_text("numpy>=1.26,<3\n", encoding="utf-8")
    metadata = {"source_code_sha256": hashlib.sha256(code.encode()).hexdigest(),
                "original_provenance": result.get("provenance") if result_path.is_file() else "生成但未验证",
                "original_checks_passed": result.get("passed") if result_path.is_file() else None,
                "scope": "导出脚本复现单次数值计算；不会重新调用API，不包含模型密钥，也不代替原项目的完整验证。"}
    (destination/"provenance.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    (destination/"README.txt").write_text(
        "PDE数值求解程序\n\n1. 安装Python 3.11及NumPy：python -m pip install -r requirements.txt\n"
        "2. 运行：python run_solver.py\n3. 查看solution.csv和measured_errors.json。\n\n"
        "problem.json可修改参数，参数需符合原方法的适用和稳定性条件。\n"
        "该程序仅复现单次一维热方程计算，不包含完整大模型Agent。来源和原验证状态见provenance.json。\n",
        encoding="utf-8")
    return destination
