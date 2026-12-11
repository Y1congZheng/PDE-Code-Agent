"""Analytic and semi-discrete references independent of generated code."""
from dataclasses import asdict, dataclass
import math
import numpy as np


@dataclass(frozen=True)
class HeatProblem:
    alpha: float = 1.0
    length: float = 1.0
    final_time: float = 0.1
    mode: int = 1
    source_kind: str = "decay"

    def __post_init__(self):
        for name in ("alpha", "length", "final_time"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} 必须是有限正数。")
        if type(self.mode) is not int or not 1 <= self.mode <= 4:
            raise ValueError("mode 必须为 1 到 4 的整数。")
        if self.source_kind not in ("decay", "manufactured"):
            raise ValueError("source_kind 必须为 decay 或 manufactured。")

    def to_dict(self):
        return asdict(self)

    def exact(self, x, t=None):
        t = self.final_time if t is None else t
        frequency = self.mode * np.pi / self.length
        rate = self.alpha * frequency**2 if self.source_kind == "decay" else 1.0
        return np.exp(-rate * t) * np.sin(frequency * np.asarray(x))

    def semidiscrete_exact(self, nx):
        """Exact-in-time solution of the second-order centered spatial discretization.

        This reference isolates temporal error ONLY for that spatial operator.
        It must not be used to assess a new fourth-order/nonstandard spatial scheme.
        """
        h = self.length / nx
        wave = self.mode * np.pi / self.length
        discrete_rate = self.alpha * 4 * np.sin(wave * h / 2)**2 / h**2
        t = self.final_time
        amplitude = np.exp(-discrete_rate * t)
        if self.source_kind == "manufactured":
            c = self.alpha * wave**2 - 1
            if abs(discrete_rate - 1) < 1e-10:
                amplitude = np.exp(-t) * (1 + c * t)
            else:
                amplitude += c * (np.exp(-t) - np.exp(-discrete_rate * t)) / (discrete_rate - 1)
        return amplitude * np.sin(wave * np.linspace(0, self.length, nx + 1))


def errors(values, reference, h):
    with np.errstate(over="ignore",invalid="ignore"):
        delta = np.asarray(values) - np.asarray(reference)
    # Composite trapezoidal quadrature, including half-weight endpoints.
    weights = np.ones(delta.size)
    weights[[0, -1]] = 0.5
    return {"l2": weighted_l2(delta,weights,h),
            "linf": float(np.max(np.abs(delta)))}


def weighted_l2(delta,weights,factor):
    delta = np.asarray(delta)
    if not np.all(np.isfinite(delta)):
        raise ValueError("误差包含非有限值，数值求解可能已发散。")
    scale = float(np.max(np.abs(delta)))
    if scale == 0:
        return 0.0
    with np.errstate(over="ignore",invalid="ignore"):
        value = scale*np.sqrt(factor*np.sum(np.asarray(weights)*(delta/scale)**2))
    if not np.isfinite(value):
        raise ValueError("误差范数超出浮点范围，数值求解可能已发散。")
    return float(value)


def observed_order(previous_error, error, previous_step, step):
    # Roundoff-sized or zero errors do not carry a meaningful convergence order.
    if not all(math.isfinite(v) for v in (previous_error,error,previous_step,step)) or min(previous_error, error) <= 1e-13 or min(previous_step,step)<=0 or previous_step <= step:
        return None
    return float((math.log(previous_error)-math.log(error)) / (math.log(previous_step)-math.log(step)))


def validate_discretization(problem, nx, dt):
    """Validate user input before calling an external model or creating artifacts."""
    if type(nx) is not int or not max(4, 2*problem.mode+1) <= nx <= 256:
        raise ValueError("nx必须是4到256的整数，且足够解析当前初值模态（nx>=2*mode+1）。")
    if type(dt) not in (int, float) or not math.isfinite(dt) or dt <= 0:
        raise ValueError("dt必须是有限正数。")
    ratio = problem.final_time/dt
    if not math.isfinite(ratio) or ratio > 200000:
        raise ValueError("时间步过小，超过当前原型最多200000步的限制。")
    nt = max(1, math.ceil(ratio))
    if nx*nt > 20000000:
        raise ValueError("计算规模超过当前原型nx*nt<=20000000的限制。")
    return nt
