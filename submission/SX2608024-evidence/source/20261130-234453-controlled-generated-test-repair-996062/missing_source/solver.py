import numpy as np

THETA = 0.5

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

def source_value(x, t, alpha, length, mode, source_kind):
    if source_kind == "decay":
        return np.zeros_like(x)
    if source_kind == "manufactured":
        wave = mode * np.pi / length
        return (alpha * wave**2 - 1.0) * np.exp(-t) * np.sin(wave * x)
    raise ValueError("Unsupported source_kind")

def solve(problem, nx, nt):
    alpha = float(problem["alpha"])
    length = float(problem["length"])
    final_time = float(problem["final_time"])
    mode = int(problem["mode"])
    source_kind = problem["source_kind"]
    x = np.linspace(0.0, length, nx + 1)
    wave = mode * np.pi / length
    u = np.sin(wave * x)
    u[0] = 0.0
    u[-1] = 0.0
    if final_time == 0.0:
        return u
    h = length / nx
    dt = final_time / nt
    r = alpha * dt / h**2
    if THETA < 0.5 and r > 1.0 / (2.0 * (1.0 - 2.0 * THETA)) + 1e-12:
        raise ValueError("Unstable theta-method parameters: decrease dt.")
    diagonal = np.full(nx - 1, 1.0 + 2.0 * THETA * r)
    off = np.full(nx - 2, -THETA * r)
    interior_x = x[1:-1]
    for n in range(nt):
        t_n = n * dt
        t_next = (n + 1) * dt
        rhs = u[1:-1] + (1.0 - THETA) * r * (u[:-2] - 2.0*u[1:-1] + u[2:])
        f_n = source_value(interior_x, t_n, alpha, length, mode, source_kind)
        f_next = source_value(interior_x, t_next, alpha, length, mode, source_kind)
        rhs = rhs + dt * (THETA * f_next + (1.0 - THETA) * f_n)
        if THETA == 0.0:
            u[1:-1] = rhs
        else:
            u[1:-1] = tridiagonal(off, diagonal, off, rhs)
    return u
