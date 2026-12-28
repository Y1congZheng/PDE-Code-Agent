"""Rule-based, evidence-linked feedback from visible checks only."""
from .fidelity import ThetaSpec, check_fidelity
from .methods import BDFSpec, GBDFSpec, time_spec_of, space_of
from .problem import HeatProblem


def diagnostic_probes(code, spec):
    """Compare at fixed dt before/after startup, then change only forcing."""
    time = time_spec_of(spec)
    if not isinstance(time, (ThetaSpec, BDFSpec, GBDFSpec)):
        return []
    steps = getattr(time, "order", 1)
    plan = []
    if isinstance(time, BDFSpec) and steps > 1:
        plan.append(("启动阶段", steps-1, "decay"))
    plan.extend([("无源递推", steps, "decay"), ("有源递推", steps, "manufactured")])
    probes = [(HeatProblem(alpha=.5, length=1.25, final_time=n*.002, mode=2, source_kind=kind), 8, n)
              for _, n, kind in plan]
    rows = check_fidelity(code, spec, probes, timeout=4)
    for row, (label, _, _) in zip(rows, plan):
        row["name"] = label.replace("递推", "联立求解") if isinstance(time, GBDFSpec) else label
    return rows


def reflect(code, spec, checks=(), error=""):
    failed = [c for c in checks if not c["passed"]]
    errors = [c["error"] for c in failed if c.get("error")]
    detail = errors[0] if errors else error
    report = {"basis": "可见检查与本地规则", "failed": [c["name"] for c in failed],
              "detail": detail[:1000], "probes": []}

    def issue(key, title, advice):
        return dict(report, category=key, title=title, advice=advice)

    if "不允许属性: format" in detail:
        return issue("policy", "字符串格式化被执行规则拦截",
                     "把 .format 改为固定报错文本，保留稳定性条件和异常处理。")
    if detail.startswith("IndexError:"):
        return issue("index", "数组下标越界",
                     "定位报错行。若使用 Thomas 法，N 行系统的两条副对角各长 N−1，"
                     "第 i 行消元用下对角 a[i−1]，最后一行无需计算上对角系数。")
    if errors or (error and not failed):
        if "候选代码" in detail or "必须定义" in detail:
            return issue("policy", "代码接口或执行规则不匹配", "检查 solve 的签名、导入和可用属性，保留原数值方法。")
        if "模型 API" in detail or "调用预算" in detail:
            return issue("service", "模型调用未完成", "检查服务设置或调用预算，本轮无法评价数值算法。")
        if "模型响应" in detail or "JSON" in detail:
            return issue("protocol", "模型响应格式不完整", "按约定返回完整 JSON 对象，检查缺失项和代码字段。")
        return issue("execution", "执行未完成", "根据异常信息检查输出形状、有限性、网格范围和步长。")
    names = " ".join(report["failed"])
    if "方法忠实性" in names and code and spec is not None:
        probes = diagnostic_probes(code, spec)
        report["probes"] = probes
        if any(p.get("error") for p in probes):
            report["detail"] = next(p["error"] for p in probes if p.get("error"))
            return issue("execution", "补充算例执行失败", "先检查短时间网格和报错位置，再重新对比离散解。")
        time = time_spec_of(spec)
        if probes and probes[-2]["passed"] and not probes[-1]["passed"]:
            return issue("source", "同一网格下仅有源对照失败",
                         "检查 manufactured 分支的源项系数、时间层、载荷投影和 dt 权重。")
        if isinstance(time, BDFSpec) and probes:
            if len(probes) == 3 and not probes[0]["passed"]:
                return issue("startup", "进入 BDF 递推前已有偏差",
                             f"逐步核对前 {time.order-1} 步的 {time.startup} 启动器。"
                             "选择外推时第一步也要外推。随后核对移项后历史项的负号。")
            if not probes[-2]["passed"]:
                matrix = ("一致质量矩阵 M 和刚度矩阵 K" if space_of(spec) == "fem-p1"
                          else "相应空间算子的质量矩阵 M 和刚度矩阵 K")
                return issue("recurrence", "首次完整 BDF 递推出现偏差",
                             f"使用{matrix}，左端为 a₀M+dt·αK，右端为 dt·Fₙ−Σⱼ₌₁ᵏ aⱼM uₙ₋ⱼ。"
                             "检查是否误用了启动矩阵或颠倒了历史项符号。")
        if isinstance(time, GBDFSpec):
            return issue("gbdf", "时间边值离散不一致", "复核全局时间系统、初末附加公式和已知初值的移项。")
        return issue("scheme", "数值解与指定离散格式不一致", "按输入规格逐项核对时间权重、空间算子和多步更新。")
    if "初始条件" in names or "边界" in names:
        return issue("conditions", "初边值检查失败", "先处理 T=0 的初值，并在每次更新后检查两个边界节点。")
    if "敏感性" in names or "经验阶" in names or "时间阶" in names:
        return issue("order", "收敛阶证据不足", "先核对时间误差污染、半离散参考及舍入误差，再判断是否要改离散公式。")
    return issue("accuracy", "独立算例未通过", "对照未通过算例的模态、网格、源项和边界，逐项检查。")


def describe(report):
    lines = [report["title"], "", "建议核对", report["advice"]]
    if report["detail"]:
        lines.extend(["", "异常信息", report["detail"]])
    if report["failed"]:
        lines.extend(["", "未通过的检查", *report["failed"]])
    if report["probes"]:
        lines.extend(["", "补充对照（固定 Δt = 0.002，nx = 8）"])
        for row in report["probes"]:
            result = "通过" if row["passed"] else "未通过"
            delta = f"  最大偏差 {row['max_difference']:.3e}" if "max_difference" in row else ""
            lines.append(f"{row['name']}  nt = {row['nt']}  {result}{delta}")
    lines.extend(["", "诊断来自可见算例与本地规则，修复后仍需重新验证。"])
    return "\n".join(lines) + "\n"
