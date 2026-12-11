"""Standalone, hand-written baselines; these are never labelled as AI output."""

METHOD_THETA = {"ftcs": 0.0, "backward-euler": 1.0, "crank-nicolson": 0.5}

TEMPLATE = '''import numpy as np

THETA = {theta}

def tridiagonal(lower, diagonal, upper, rhs):
    b = diagonal.copy()
    d = rhs.copy()
    for i in range(1, len(b)):
        w = lower[i - 1] / b[i - 1]
        b[i] -= w * upper[i - 1]
        d[i] -= w * d[i - 1]
    result = np.empty(len(b))
    result[-1] = d[-1] / b[-1]
    for i in range(len(b) - 2, -1, -1):
        result[i] = (d[i] - upper[i] * result[i + 1]) / b[i]
    return result

def solve(problem, nx, nt):
    alpha = float(problem["alpha"])
    length = float(problem["length"])
    final_time = float(problem["final_time"])
    mode = int(problem["mode"])
    x = np.linspace(0.0, length, nx + 1)
    h = length / nx
    dt = final_time / nt
    r = alpha * dt / h**2
    if THETA < 0.5 and r > 1.0 / (2.0 * (1.0 - 2.0 * THETA)) + 1e-12:
        raise ValueError("Unstable theta-method parameters: decrease dt.")
    wave = mode * np.pi / length
    u = np.sin(wave * x)
    u[0] = 0.0
    u[-1] = 0.0
    source_amplitude = np.zeros(nx - 1)
    if problem["source_kind"] == "manufactured":
        source_amplitude = (alpha * wave**2 - 1.0) * np.sin(wave * x[1:-1])
    diagonal = np.full(nx - 1, 1.0 + 2.0 * THETA * r)
    off = np.full(nx - 2, -THETA * r)
    for n in range(nt):
        rhs = u[1:-1] + (1.0 - THETA) * r * (u[:-2] - 2.0*u[1:-1] + u[2:])
        source_weight = (1.0 - THETA)*np.exp(-n*dt) + THETA*np.exp(-(n+1)*dt)
        rhs = rhs + dt * source_weight * source_amplitude
        if THETA == 0.0:
            u[1:-1] = rhs
        else:
            u[1:-1] = tridiagonal(off, diagonal, off, rhs)
    return u
'''


def source(method):
    if method not in METHOD_THETA:
        raise ValueError(f"未知基线方法: {method}")
    return TEMPLATE.format(theta=METHOD_THETA[method])


def theta_source(theta):
    from .fidelity import ThetaSpec
    return TEMPLATE.format(theta=ThetaSpec(theta).theta)
