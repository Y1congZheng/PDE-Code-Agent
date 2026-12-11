import numpy as np

def tridiagonal(lower, diagonal, upper, rhs):
    b = diagonal.copy()
    d = rhs.copy()
    n = len(b)
    for i in range(1, n):
        w = lower[i - 1] / b[i - 1]
        b[i] -= w * upper[i - 1]
        d[i] -= w * d[i - 1]
    result = np.empty(n)
    result[-1] = d[-1] / b[-1]
    for i in range(n - 2, -1, -1):
        result[i] = (d[i] - upper[i] * result[i + 1]) / b[i]
    return result

def solve(problem, nx, nt):
    alpha = float(problem["alpha"])
    length = float(problem["length"])
    final_time = float(problem["final_time"])
    mode = int(problem["mode"])
    source_kind = problem["source_kind"]
    theta = 0.65
    x = np.linspace(0.0, length, nx + 1)
    h = length / nx
    wave = mode * np.pi / length
    u = np.sin(wave * x)
    u[0] = 0.0
    u[-1] = 0.0
    if final_time == 0.0:
        return u
    dt = final_time / nt
    r = alpha * dt / (h * h)
    interior = np.sin(wave * x[1:-1])
    if source_kind == "manufactured":
        source_amplitude = (alpha * wave * wave - 1.0) * interior
    else:
        source_amplitude = np.zeros(nx - 1)
    n_int = nx - 1
    diagonal = np.full(n_int, 1.0 + 2.0 * theta * r)
    if n_int > 1:
        off = np.full(n_int - 1, -theta * r)
    else:
        off = np.zeros(0)
    for n in range(nt):
        rhs = u[1:-1] + (1.0 - theta) * r * (u[:-2] - 2.0 * u[1:-1] + u[2:])
        t_old = n * dt
        t_new = (n + 1) * dt
        source_weight = (1.0 - theta) * np.exp(-t_old) + theta * np.exp(-t_new)
        rhs = rhs + dt * source_weight * source_amplitude
        if n_int == 1:
            u[1:-1] = rhs / diagonal
        else:
            u[1:-1] = tridiagonal(off, diagonal, off, rhs)
        u[0] = 0.0
        u[-1] = 0.0
    return u
