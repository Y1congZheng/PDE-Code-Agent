"""Independent numerical checks; empirical evidence, never a convergence proof."""
from dataclasses import replace
import math
import time
import numpy as np
from .execution import execute
from .problem import HeatProblem, errors, observed_order, validate_discretization, weighted_l2
from .fidelity import check_fidelity, MethodFidelityError
from .methods import BDFSpec, GBDFSpec, GalerkinSpec, space_of, time_spec_of, semidiscrete_reference


def fem_errors(values, problem, h, reference=None):
    """P1 function L2 norm; compare to the continuum unless temporal reference supplied."""
    values = np.asarray(values)
    if reference is not None:
        delta = values-np.asarray(reference)
        points,weights = np.polynomial.legendre.leggauss(2)
        interpolated = delta[:-1,None]*(1-points[None,:])/2+delta[1:,None]*(1+points[None,:])/2
        l2 = weighted_l2(interpolated,weights[None,:],h/2)
        return {"l2": float(l2), "linf": float(np.max(np.abs(delta)))}
    points, weights = np.polynomial.legendre.leggauss(6)
    left = np.arange(len(values)-1)*h
    x = left[:,None]+h*(points[None,:]+1)/2
    interpolated = values[:-1,None]*(1-points[None,:])/2+values[1:,None]*(1+points[None,:])/2
    delta = interpolated-problem.exact(x)
    l2 = weighted_l2(delta,weights[None,:],h/2)
    nodal = values-problem.exact(np.linspace(0,problem.length,len(values)))
    return {"l2": float(l2), "linf": float(np.max(np.abs(nodal)))}


def evaluate(code, problem, nx=32, dt=0.001, expected_space_order=2,
             expected_time_order=None, spatial_operator="centered-second", convergence=True,
             method_spec=None):
    requested_nt = validate_discretization(problem, nx, dt)
    spatial = space_of(method_spec) if method_spec else {"fem-p1":"fem-p1","sine-galerkin":"sine-galerkin"}.get(spatial_operator,"finite-difference")
    time_spec = time_spec_of(method_spec) if method_spec else None
    if isinstance(time_spec,GBDFSpec) and not time_spec.order <= requested_nt <= 256:
        raise ValueError("当前GBDF-BVM稠密时间求解要求阶数<=时间步数<=256，请调整dt。")
    if method_spec is not None:
        expected_space_order, expected_time_order = method_spec.to_dict()["expected_space_order"], method_spec.time_order
        spatial_operator = "centered-second" if spatial == "finite-difference" else spatial
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError("dt 必须是有限正数。")
    if type(nx) is not int or nx < max(4, 2 * problem.mode + 1):
        raise ValueError("nx 太小，无法解析当前正弦测试模态。")
    for order in (expected_space_order, expected_time_order):
        if order is not None and (not isinstance(order, (int, float)) or not math.isfinite(order) or order <= 0):
            raise ValueError("预期阶数必须是有限正数或留空。")
    started = time.perf_counter()
    logs, checks = [], []
    if method_spec is not None:
        checks.extend(check_fidelity(code, method_spec))
        if not all(check['passed'] for check in checks):
            raise MethodFidelityError(checks)
        logs.append("已按用户独立指定的时间/空间规格进行小网格单步、多步和启动步骤对照，不依赖模型自报阶数。")
        if isinstance(time_spec,BDFSpec):
            logs.append(f"BDF{time_spec.order}启动方式：{time_spec.startup}；本次预期时间阶{time_spec.time_order}。")
            if time_spec.time_order < time_spec.order:
                logs.append("低阶启动会限制整体阶数；当前预期阶已按启动误差下调，不声称达到BDF的形式阶数。")
            if requested_nt < time_spec.order:
                logs.append("单次时间步数少于BDF阶数，本次单次求解只运行启动器；另有足够步数的格式验证。")
        if isinstance(time_spec,GBDFSpec):
            logs.append("GBDF采用含初末附加公式的时间边值实现，不向用户索取最终解，不使用解析解作为末端条件；时间步数上限256。")
    else:
        logs.append("未配置独立方法规格：当前不能判定代码是否忠实实现了用户指定格式。")

    def run(p, n, steps, reference=None):
        values = np.asarray(execute(code, p.to_dict(), n, steps))
        x = np.linspace(0, p.length, n + 1)
        target = p.exact(x) if reference is None else reference
        err = fem_errors(values,p,p.length/n,reference) if spatial == "fem-p1" else errors(values, target, p.length / n)
        return {"nx": n, "nt": steps, "h": p.length/n, "dt": p.final_time/steps,
                "r": p.alpha * (p.final_time/steps)/(p.length/n)**2, **err}, values, target

    nt = requested_nt
    row, values, target = run(problem, nx, nt)
    logs.append("单次计算使用 dt=T/ceil(T/dt_requested)，确保准确到达终止时间。")
    checks.append({"name": "零边界条件", "passed": bool(max(abs(values[0]), abs(values[-1])) < 1e-10)})

    initial_problem = problem.to_dict()
    initial_problem["final_time"] = 0.0
    initial = np.asarray(execute(code, initial_problem, nx, 1))
    initial_error = float(np.max(np.abs(initial - problem.exact(np.linspace(0, problem.length, nx+1), 0))))
    checks.append({"name": "初始条件", "passed": initial_error < 1e-10, "error": initial_error})

    # Source and a second spatial mode expose hard-coded analytic-answer shortcuts
    # and missing source terms more reliably than a single sine example.
    for kind, mode in (("decay", 2), ("manufactured", 1)):
        probe = replace(problem, mode=mode, source_kind=kind)
        probe_nx = 32
        probe_nt = 128 if isinstance(time_spec,GBDFSpec) else max(1024, math.ceil(probe.alpha * probe.final_time / (0.2*(probe.length/probe_nx)**2)))
        check_row, check_values, _ = run(probe, probe_nx, probe_nt)
        boundary_ok = max(abs(check_values[0]), abs(check_values[-1])) < 1e-10
        checks.append({"name": f"独立算例 {kind}, mode={mode}",
                       "passed": bool(check_row["linf"] < 0.01 and boundary_ok),
                       "linf": check_row["linf"], "tolerance": 0.01})

    space_rows, time_rows = [], []
    contamination = None
    temporal_problem = problem
    if convergence and spatial != "sine-galerkin":
        for n in (8, 16, 32):
            h = problem.length / n
            # dt = O(h^3) keeps first-order time error asymptotically below O(h^2).
            # The paired-time-step calculation below checks this empirically.
            steps = 128 if isinstance(time_spec,GBDFSpec) else max(16, math.ceil(problem.alpha * problem.final_time / (0.4*h**3)))
            current, _, _ = run(problem, n, steps)
            current["observed_order"] = None if not space_rows else observed_order(
                space_rows[-1]["l2"], current["l2"], space_rows[-1]["h"], current["h"])
            space_rows.append(current)
        fine = space_rows[-1]
        paired, paired_values, paired_target = run(problem, fine["nx"], fine["nt"]*2)
        fine_values = np.asarray(execute(code, problem.to_dict(), fine["nx"], fine["nt"]))
        temporal_change = errors(fine_values, paired_values, fine["h"])["l2"]
        contamination = temporal_change / max(paired["l2"], 1e-15)
        checks.append({"name": "空间实验的时间步敏感性检查", "passed": contamination < 0.1,
                       "change_to_error_ratio": contamination, "threshold": 0.1})
        if contamination >= 0.1:
            logs.append("空间误差对时间步仍然敏感；当前结果不足以判断纯空间精度阶。")

    if convergence:
        if spatial == "sine-galerkin":
            logs.append("当前正弦初值和源项能被所选正弦基精确表示，空间截断误差不可用于拟合有限阶收敛率；已跳过空间阶曲线，没有伪造谱收敛阶。")
        if spatial_operator in ("centered-second","fem-p1","sine-galerkin") or hasattr(method_spec,"semidiscrete_reference"):
            temporal_nx = 12
            if isinstance(time_spec,(BDFSpec,GBDFSpec)) and time_spec.time_order >= 3:
                temporal_problem = replace(problem,mode=2,source_kind="decay")
                base_nt = max(8,time_spec.order+2)
                logs.append("高阶BDF时间阶实验采用无源第二模态及较粗起始时间网格，避免误差过早落入舍入区；具体参数见temporal_problem。")
            elif isinstance(time_spec, GBDFSpec):
                # All four refinement levels must stay inside the BVM solver's cap.
                base_nt = 32
                logs.append("低阶 GBDF 时间实验采用 32、64、128、256 步，遵守全局求解上限。")
            else:
                base_nt = max(64, math.ceil(problem.alpha * problem.final_time / (0.25*(problem.length/temporal_nx)**2)))
            temporal_reference = method_spec.semidiscrete_reference(temporal_problem,temporal_nx) if hasattr(method_spec,"semidiscrete_reference") else semidiscrete_reference(temporal_problem,temporal_nx,spatial)
            for factor in (1, 2, 4, 8):
                current, _, _ = run(temporal_problem, temporal_nx, base_nt*factor, temporal_reference)
                current["observed_order"] = None if not time_rows else observed_order(
                    time_rows[-1]["l2"], current["l2"], time_rows[-1]["dt"], current["dt"])
                time_rows.append(current)
            logs.append("时间阶在固定空间离散下，以匹配该有限差分/有限元/正弦Galerkin算子的半离散精确解作参考。")
        else:
            logs.append("未确认使用二阶中心空间算子，已跳过时间阶判断；新空间格式需补充对应半离散参考。")
            if expected_time_order is not None:
                checks.append({"name": "所要求的时间阶尚未评估", "passed": False,
                               "reason": "当前半离散时间参考不适用于该空间算子。"})

        for name, rows, expected in (("空间经验阶", space_rows, expected_space_order),
                                     ("时间经验阶", time_rows, expected_time_order)):
            if rows and expected is not None:
                measured = rows[-1]["observed_order"]
                reliable = name != "空间经验阶" or (contamination is not None and contamination < 0.1)
                checks.append({"name": name, "passed": bool(reliable and measured is not None and abs(measured-expected) <= 0.4),
                               "expected": expected, "measured": measured, "tolerance": 0.4})

    return {"problem": problem.to_dict(), "single": row,
            "temporal_problem": temporal_problem.to_dict(), "spatial_discretization": spatial,
            "error_definition": ("L2为分片线性有限元函数与解析解的6点Gauss求积误差；时间实验用一致质量范数。L∞为节点误差。" if spatial == "fem-p1" else "L2采用含端点半权重的梯形求积；L∞为节点最大误差。"),
            "method_spec": method_spec.to_dict() if method_spec is not None else None,
            "solution": {"x": np.linspace(0, problem.length, nx+1).tolist(),
                         "numerical": values.tolist(), "exact": target.tolist()},
            "space": space_rows, "time": time_rows, "checks": checks,
            "passed": all(check["passed"] for check in checks), "notes": logs,
            "runtime_seconds": time.perf_counter()-started,
            "scope": "仅支持一维常系数热方程、零 Dirichlet 边界和内置解析算例。经验验证不是数学证明，也不单独证明实现忠实于方法说明。"}
