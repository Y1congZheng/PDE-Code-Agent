import numpy as np

THETA = 0.65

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
    source_kind = str(problem["source_kind"])
    x = np.linspace(0.0, length, nx + 1)
    h = length / nx
    wave = mode * np.pi / length
    u = np.sin(wave * x)
    u[0] = 0.0
    u[-1] = 0.0
    if final_time == 0.0:
        return u
    dt = final_time / nt
    r = alpha * dt / h**2
    if THETA < 0.5:
        limit = 1.0 / (2.0 * (1.0 - 2.0 * THETA))
        if r > limit + 1e-12:
            raise ValueError("Unstable theta-method parameters: decrease dt.")
    interior = nx - 1
    diagonal = np.full(interior, 1.0 + 2.0 * THETA * r)
    off = np.full(interior - 1, -THETA * r) if interior > 1 else np.zeros(0)
    if source_kind == "manufactured":
        source_amplitude = (alpha * wave**2 - 1.0) * np.sin(wave * x[1:-1])
    else:
        source_amplitude = np.zeros(interior)
    for n in range(nt):
        t_n = n * dt
        rhs = u[1:-1] + (1.0 - THETA) * r * (u[:-2] - 2.0 * u[1:-1] + u[2:])
        if source_kind == "manufactured":
            source_weight = (1.0 - THETA) * np.exp(-t_n) + THETA * np.exp(-(t_n + dt))
            rhs = rhs + dt * source_weight * source_amplitude
        if interior == 1:
            u[1] = rhs[0] / diagonal[0]
        else:
            u[1:-1] = tridiagonal(off, diagonal, off, rhs)
        u[0] = 0.0
        u[-1] = 0.0
    return u
