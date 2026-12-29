"""Offline 2-D Poisson verification. Exact fields never enter the candidate process."""
from dataclasses import asdict, dataclass
import hashlib
import math
from pathlib import Path

import numpy as np

from .execution import execute_poisson
from .guard import validate_code
from .problem import observed_order
from .poisson_checks import spatial_probe, system
from .workflow import new_run, save_json

SPACES = {"finite-difference": "五点差分", "fem-q1": "Q1 矩形有限元", "sine-spectral": "双正弦伪谱法"}
CASES = {"mixed": "双模态 · 非零边界", "sine": "单模态 · 零边界", "smooth": "光滑多模态 · 零边界"}
SOLVERS = {"finite-difference": "poisson_solver.py", "fem-q1": "poisson_q1.py",
           "sine-spectral": "poisson_spectral.py"}


@dataclass(frozen=True)
class PoissonProblem:
    lx: float = 1.5
    ly: float = 1.0
    nx: int = 12
    ny: int = 16
    case: str = "mixed"
    spatial: str = "finite-difference"

    def __post_init__(self):
        for v in (self.lx, self.ly):
            if type(v) not in (float, int) or not .25 <= v <= 4:
                raise ValueError("矩形两边长度须在 0.25 至 4 之间。")
        for n in (self.nx, self.ny):
            if type(n) is not int or not 8 <= n <= 32:
                raise ValueError("初始网格每个方向须为 8 至 32 个区间，加密后最多 128。")
        if self.case not in CASES:
            raise ValueError("未知 Poisson 算例。")
        if self.spatial not in SPACES:
            raise ValueError("未知 Poisson 空间方法。")


def reference_code(spatial="finite-difference"):
    return Path(__file__).with_name(SOLVERS[spatial]).read_text(encoding="utf-8")


def prompt(problem, feedback=None):
    method = {
        "finite-difference": "二阶五点中心差分，rhs 只取内部。",
        "fem-q1": "Q1 矩形有限元。对全部节点的 rhs 做 Q1 插值，用一致质量矩阵计算载荷。"
                  "内部行满足 My U Kxᵀ + Ky U Mxᵀ = My rhs Mxᵀ，保留边界列并移项，禁止质量集总。",
        "sine-spectral": "双正弦伪谱法。各边数据沿边线性，先用四角双线性调和提升。"
                         "对内部 rhs 作正交正弦变换，除以连续特征值 (iπ/lx)²+(jπ/ly)² 后逆变换并加回提升，不得替换为差分特征值。"
    }[problem.spatial]
    text = f"""实现矩形上的 -Δu=f，四边为给定 Dirichlet 数据。使用{method}
当前演示 Lx={problem.lx:g}，Ly={problem.ly:g}，初始区间数 nx={problem.nx}，ny={problem.ny}。
请写通用函数 solve(problem, nx, ny)，不得假设正方形、零边界或特定右端项。
problem 是字典，lx 和 ly 为边长，rhs 和 boundary 为完整网格的二维列表。
数组 U[j,i] 的行对应 y，列对应 x。hx=lx/nx，hy=ly/ny。boundary 只取四边。
返回形状 (ny+1,nx+1) 的有限实数 NumPy 数组。可能独立测试任意小网格或加密到 128 个区间。
只用 import numpy as np，优先采用两个一维离散正弦基或对称特征分解，避免构造整个稠密系统。
可用 np.array、np.arange、np.zeros、np.diag、np.sin、np.pi、np.sqrt、np.linalg.eigh、.T 和 @。
不要使用 meshgrid、文件、网络、类、装饰器、下划线开头名称或 .format。只输出完整 Python 源码。"""
    if feedback:
        text += "\n上次验证未通过，请保留指定格式并检查以下问题。\n" + feedback
    return text


def fields(p, nx, ny):
    x = np.linspace(0, 1, nx+1)[None, :]
    y = np.linspace(0, 1, ny+1)[:, None]
    wave = np.sin(np.pi*x)*np.sin(2*np.pi*y)
    rhs = np.pi**2 * (1/p.lx**2 + 4/p.ly**2) * wave
    if p.case == "smooth":
        a = 1.8
        wave *= np.exp(a*np.cos(np.pi*x))
        rhs = np.pi**2*((1+3*a*np.cos(np.pi*x)-a**2*np.sin(np.pi*x)**2)/p.lx**2 + 4/p.ly**2)*wave
    exact = wave.copy()
    lift = np.zeros_like(exact)
    if p.case == "mixed":
        wave2 = .35*np.sin(3*np.pi*x)*np.sin(np.pi*y)
        lift = x + 2*y
        exact += wave2 + lift
        rhs += np.pi**2 * (9/p.lx**2 + 1/p.ly**2) * wave2
    boundary = lift.copy()
    boundary[1:-1, 1:-1] = 0
    exact[[0, -1], :] = boundary[[0, -1], :]
    exact[:, [0, -1]] = boundary[:, [0, -1]]
    data = {"lx": p.lx, "ly": p.ly, "rhs": rhs.tolist(), "boundary": boundary.tolist()}
    return data, exact


def dense_probe(code, spatial="finite-difference"):
    """Small, asymmetric problem assembled independently using Kronecker sums."""
    if spatial != "finite-difference":
        return spatial_probe(code, spatial)
    nx, ny = 7, 5
    lx, ly = 1.25, .8
    ax, ay = (nx/lx)**2, (ny/ly)**2
    x = np.linspace(0, lx, nx+1)[None, :]
    y = np.linspace(0, ly, ny+1)[:, None]
    g = (1+x)*np.cos(y) + .2*x*y
    g[1:-1, 1:-1] = 0
    f = np.cos(3*x+y) + x*y**2
    data = {"lx": lx, "ly": ly, "rhs": f.tolist(), "boundary": g.tolist()}
    actual = np.asarray(execute_poisson(code, data, nx, ny))
    def tri(n):
        return 2*np.eye(n) - np.eye(n, k=1) - np.eye(n, k=-1)
    mx = np.kron(np.eye(ny-1), tri(nx-1))
    my = np.kron(tri(ny-1), np.eye(nx-1))
    matrix = ax*mx + ay*my
    sides = {"左": ax*g[1:-1, :-2], "右": ax*g[1:-1, 2:],
             "下": ay*g[:-2, 1:-1], "上": ay*g[2:, 1:-1]}
    b = f[1:-1, 1:-1] + sum(sides.values())
    expected = g.copy()
    expected[1:-1, 1:-1] = np.linalg.solve(matrix, b.ravel()).reshape(ny-1, nx-1)
    border = np.ones_like(g, dtype=bool)
    border[1:-1, 1:-1] = False
    edge = float(np.max(np.abs(actual[border]-g[border])))
    deviation = float(np.max(np.abs(actual-expected)))
    hint = "离散解不匹配，检查负拉普拉斯符号、hx 与 hy 的权重，以及非零边界移项。"
    if edge <= 1e-10 and deviation > 1e-9:
        # Compare incorrect equations only to diagnose an already rejected answer.
        # These hypotheses never participate in the pass criterion.
        v = actual[1:-1, 1:-1].ravel()
        lhs = (matrix @ v).reshape(b.shape)
        same_step = f[1:-1, 1:-1] + sides["左"] + sides["右"] + (ax/ay)*(sides["上"]+sides["下"])
        if np.max(np.abs(lhs+b)) < 1e-8:
            hint = "内部解与参考值符号相反，请核对 −Δ 和右端项的符号。"
        elif np.max(np.abs(ax*((mx+my) @ v) - same_step.ravel())) < 1e-8:
            hint = "结果与两方向都使用 hx 的离散方程吻合，请用 hy = Ly / ny 计算纵向权重。"
        else:
            for side, contribution in sides.items():
                if np.max(np.abs(lhs-b+contribution)) < 1e-8:
                    hint = f"结果与漏加{side}边界贡献的方程吻合，请检查相邻内部节点的右端项。"
                    break
    return edge, deviation, hint


def solve_level(code, p, factor):
    nx, ny = factor*p.nx, factor*p.ny
    hx, hy = p.lx/nx, p.ly/ny
    data, exact = fields(p, nx, ny)
    u = np.asarray(execute_poisson(code, data, nx, ny))
    rhs = np.asarray(data["rhs"])[1:-1, 1:-1]
    center = u[1:-1, 1:-1]
    if p.spatial == "finite-difference":
        residual = ((2*center-u[1:-1, :-2]-u[1:-1, 2:])/hx**2
                    + (2*center-u[:-2, 1:-1]-u[2:, 1:-1])/hy**2 - rhs)
    else:
        terms, load = system(p.spatial, data)
        residual = sum(a @ center @ b.T for a, b in terms)-load
        if p.spatial == "fem-q1":
            residual /= hx*hy
    delta = np.abs(u-exact)
    edge = max(delta[[0, -1], :].max(), delta[:, [0, -1]].max())
    weights = np.ones_like(delta)
    weights[[0, -1], :] *= .5
    weights[:, [0, -1]] *= .5
    row = {"nx": nx, "ny": ny, "hx": hx, "hy": hy,
           "l2": float(np.sqrt(hx*hy*np.sum(weights*delta**2))),
           "linf": float(delta.max()), "boundary": float(edge),
           "residual": float(np.max(np.abs(residual))/max(1., np.max(np.abs(rhs)))),
           "order": None, "linf_order": None}
    return row, (u, exact)


def evaluate_poisson(code, problem):
    checks, rows = [], []
    result = {"problem": asdict(problem), "passed": False, "checks": checks, "rows": rows}
    def require(name, passed, message, value):
        checks.append({"name": name, "passed": bool(passed), "value": value})
        if not passed:
            raise ValueError(message)
    last = None
    try:
        validate_code(code, poisson=True)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            edge, deviation, hint = dense_probe(code, problem.spatial)
            require("非零边界", edge <= 1e-10, "四边赋值不符，检查 boundary 的行列方向与角点。", edge)
            require("非方形网格独立矩阵对照", deviation <= 1e-9, hint, deviation)
            for factor in (1, 2, 4):
                row, field = solve_level(code, problem, factor)
                tag = f"{row['nx']} × {row['ny']}"
                require(tag+" 边界", row["boundary"] <= 1e-10, "加密实验的边界赋值错误。", row["boundary"])
                require(tag+" "+SPACES[problem.spatial]+"残差", row["residual"] <= 1e-8,
                        SPACES[problem.spatial]+"离散方程残差超限。请核对边界处理、空间算子和网格尺度。", row["residual"])
                if rows and problem.spatial != "sine-spectral":
                    for norm, key in (("l2", "order"), ("linf", "linf_order")):
                        row[key] = observed_order(rows[-1][norm], row[norm], rows[-1]["hx"], row["hx"])
                rows.append(row)
                last = field
            if problem.spatial == "sine-spectral":
                require("谱解细网格最大误差", rows[-1]["linf"] <= 1e-9,
                        "谱解未达到细网格精度要求，请核对模态范围和边界提升。", rows[-1]["linf"])
            else:
                for key, label in (("order", "L²"), ("linf_order", "L∞")):
                    order = rows[-1][key]
                    require(label+" 空间经验阶", order is not None and abs(order-2) <= .25,
                            label+" 末两层未观察到预期二阶，请检查误差尺度及加密方式。", order)
        result["passed"] = True
    except (ValueError, SyntaxError, ArithmeticError, TypeError) as exc:
        result["diagnosis"] = str(exc)[:1200]
        if not checks or checks[-1]["passed"]:
            checks.append({"name": "接口与执行", "passed": False, "value": result["diagnosis"]})
    return result, last


def poisson_run(problem, code=None, output=None):
    from .poisson_report import write_poisson_report
    source = reference_code(problem.spatial) if code is None else code
    folder = new_run("poisson", output)
    result, field = evaluate_poisson(source, problem)
    result.update(kind="poisson2d", api_calls=0, source="内置参考" if code is None else "本地代码",
                  code_sha256=hashlib.sha256(source.encode("utf-8")).hexdigest())
    (folder/"solver.py").write_bytes(source.encode("utf-8"))
    feedback = result.get("diagnosis")
    if feedback and isinstance(result["checks"][-1]["value"], float):
        check = result["checks"][-1]
        feedback += f"\n失败项 {check['name']}，实测值 {check['value']:.6e}。"
    (folder/"prompt.txt").write_text(prompt(problem, feedback), encoding="utf-8")
    save_json(folder/"summary.json", result)
    write_poisson_report(folder, result, field)
    return folder, result
