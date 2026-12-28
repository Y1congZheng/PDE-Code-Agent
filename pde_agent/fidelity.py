"""Small-grid method oracle defined by the user, independent of model claims."""
from dataclasses import asdict, dataclass
import math
import numpy as np
from .execution import execute
from .problem import HeatProblem


class MethodFidelityError(ValueError):
    def __init__(self,checks):
        self.checks = checks
        names = [check['name'] for check in checks if not check['passed']]
        super().__init__("独立方法检查未通过："+"；".join(names)+"。已停止后续收敛分析，避免给错误格式绘制误导性曲线。")


@dataclass(frozen=True)
class ThetaSpec:
    theta: float

    def __post_init__(self):
        if type(self.theta) not in (int, float) or not math.isfinite(self.theta) or not 0 <= self.theta <= 1:
            raise ValueError("theta 必须在 [0,1] 内，且由用户独立指定。")

    @property
    def time_order(self):
        return 2 if self.theta == 0.5 else 1

    def to_dict(self):
        return {"family": "theta-centered-second", **asdict(self),
                "expected_space_order": 2, "expected_time_order": self.time_order,
                "origin": "用户指定，不采用模型自行声明的格式参数"}

    def prompt_instruction(self):
        return f"用户独立指定格式：theta={self.theta:g}，二阶三点中心空间差分。若方法说明与此冲突，必须列出冲突并询问，不得自行选择。"


def dense_theta_reference(problem, nx, nt, theta):
    """Assemble a dense matrix; deliberately does not reuse baseline Thomas code."""
    h, dt = problem.length/nx, problem.final_time/nt
    x = np.linspace(0, problem.length, nx+1)
    wave = problem.mode*np.pi/problem.length
    u = np.sin(wave*x)
    u[[0, -1]] = 0
    laplacian = (np.diag(np.full(nx-1, -2.0)) + np.diag(np.ones(nx-2), 1)
                 + np.diag(np.ones(nx-2), -1))/h**2
    matrix = np.eye(nx-1)-theta*dt*problem.alpha*laplacian
    old_matrix = np.eye(nx-1)+(1-theta)*dt*problem.alpha*laplacian
    forcing = np.zeros(nx-1)
    if problem.source_kind == "manufactured":
        forcing = (problem.alpha*wave**2-1)*np.sin(wave*x[1:-1])
    for n in range(nt):
        forcing_weight = (1-theta)*np.exp(-n*dt)+theta*np.exp(-(n+1)*dt)
        rhs = old_matrix @ u[1:-1]+dt*forcing_weight*forcing
        u[1:-1] = np.linalg.solve(matrix, rhs)
    return u


def check_fidelity(code, spec, probes=None, *, timeout=30):
    """Finite probes detect substitutions and source mistakes, not a universal proof."""
    from .methods import BDFSpec, GBDFSpec, dense_method_reference, time_spec_of
    time_spec = time_spec_of(spec)
    if probes is None and isinstance(time_spec,GBDFSpec):
        probes = ((HeatProblem(final_time=.014),6,time_spec.order+3),
                  (HeatProblem(alpha=.4,length=1.7,final_time=.024,mode=3),9,time_spec.order+4),
                  (HeatProblem(alpha=.7,length=1.3,final_time=.017,mode=2,source_kind="manufactured"),8,time_spec.order+2))
    if probes is None and isinstance(time_spec,BDFSpec):
        probes = ((HeatProblem(final_time=0.014),7,time_spec.order+3),
                  (HeatProblem(alpha=0.4,length=1.7,final_time=0.024,mode=3),9,time_spec.order+5),
                  (HeatProblem(alpha=0.7,length=1.3,final_time=0.017,mode=2,source_kind="manufactured"),8,time_spec.order+2),
                  (HeatProblem(final_time=0.003),6,1))
    probes = probes if probes is not None else ((HeatProblem(final_time=0.004), 6, 1),
              (HeatProblem(alpha=0.4, length=1.7, final_time=0.008, mode=3), 9, 3),
              (HeatProblem(alpha=0.7, length=1.3, final_time=0.007, mode=2,
                           source_kind="manufactured"), 8, 2))
    checks = []
    for index, (problem, nx, nt) in enumerate(probes, 1):
        if hasattr(spec,"reference"):
            reference = spec.reference(problem,nx,nt)
        else:
            reference = dense_theta_reference(problem,nx,nt,spec.theta) if isinstance(spec,ThetaSpec) else dense_method_reference(problem,nx,nt,spec)
        try:
            actual = np.asarray(execute(code, problem.to_dict(), nx, nt, timeout=timeout))
            difference = float(np.max(np.abs(actual-reference)))
            tolerance = 1e-10 * max(1.0, float(np.max(np.abs(reference))))
            label = f"theta={spec.theta:g}" if isinstance(spec,ThetaSpec) else spec.to_dict()["family"]
            check = {"name": f"方法忠实性 {index} ({problem.source_kind}, {label})",
                     "passed": difference <= tolerance, "max_difference": difference,
                     "tolerance": tolerance}
        except (ValueError, SyntaxError) as exc:
            check = {"name": f"方法忠实性 {index}", "passed": False, "error": str(exc)}
        check.update({"problem": problem.to_dict(), "nx": nx, "nt": nt})
        checks.append(check)
    return checks
