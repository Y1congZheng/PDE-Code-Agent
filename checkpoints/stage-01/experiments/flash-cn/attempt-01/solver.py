import numpy as np

def solve(problem, nx, nt):
    alpha = problem['alpha']
    length = problem['length']
    final_time = problem['final_time']
    mode = problem['mode']
    source_kind = problem['source_kind']
    h = length / nx
    x = np.array([i * length / nx for i in range(nx + 1)], dtype=float)
    u = np.sin(mode * np.pi * x / length)
    if final_time == 0.0 or nt == 0:
        return u
    dt = final_time / nt
    r = alpha * dt / (h * h)
    n_inner = nx - 1
    lower = np.full(n_inner - 1, -r / 2.0)
    diag = np.full(n_inner, 1.0 + r)
    upper = np.full(n_inner - 1, -r / 2.0)
    for n in range(nt):
        t_n = n * dt
        t_next = (n + 1) * dt
        u_old = u.copy()
        rhs = np.zeros(n_inner)
        for idx in range(n_inner):
            i = idx + 1
            rhs[idx] = (r / 2.0) * u_old[i - 1] + (1.0 - r) * u_old[i] + (r / 2.0) * u_old[i + 1]
        if source_kind == 'manufactured':
            k2 = (mode * np.pi / length) ** 2
            coef = alpha * k2 - 1.0
            f_n = coef * np.exp(-t_n) * np.sin(mode * np.pi * x / length)
            f_next = coef * np.exp(-t_next) * np.sin(mode * np.pi * x / length)
            for idx in range(n_inner):
                i = idx + 1
                rhs[idx] = rhs[idx] + (dt / 2.0) * (f_n[i] + f_next[i])
        cp = np.zeros(n_inner)
        dp = np.zeros(n_inner)
        cp[0] = upper[0] / diag[0] if n_inner > 1 else 0.0
        dp[0] = rhs[0] / diag[0]
        for idx in range(1, n_inner):
            denom = diag[idx] - lower[idx - 1] * cp[idx - 1]
            if idx < n_inner - 1:
                cp[idx] = upper[idx] / denom
            dp[idx] = (rhs[idx] - lower[idx - 1] * dp[idx - 1]) / denom
        u_new = np.zeros(nx + 1)
        u_new[n_inner] = dp[n_inner - 1]
        for idx in range(n_inner - 2, -1, -1):
            u_new[idx + 1] = dp[idx] - cp[idx] * u_new[idx + 2]
        u_new[0] = 0.0
        u_new[nx] = 0.0
        u = u_new
    return u
