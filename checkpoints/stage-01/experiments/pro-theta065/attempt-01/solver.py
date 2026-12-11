import numpy as np

def solve(problem, nx, nt):
    alpha = problem['alpha']
    length = problem['length']
    final_time = problem['final_time']
    mode = problem['mode']
    source_kind = problem['source_kind']
    theta = 0.65
    dx = length / nx
    dt = final_time / nt
    x = np.linspace(0.0, length, nx + 1)
    u = np.sin(mode * np.pi * x / length)
    if final_time == 0.0:
        return u
    r = alpha * dt / dx**2
    a_left = -theta * r
    a_center = 1.0 + 2.0 * theta * r
    a_right = -theta * r
    # 三对角矩阵对角元数组
    lower = np.full(nx - 1, a_left)
    diag = np.full(nx - 1, a_center)
    upper = np.full(nx - 1, a_right)
    for n in range(nt):
        t = n * dt
        t_next = (n + 1) * dt
        b = np.zeros(nx - 1)
        for i in range(1, nx):
            idx = i - 1
            if source_kind == 'decay':
                f_n = 0.0
                f_np1 = 0.0
            elif source_kind == 'manufactured':
                f_n = (alpha * (mode * np.pi / length)**2 - 1.0) * np.exp(-t) * np.sin(mode * np.pi * x[i] / length)
                f_np1 = (alpha * (mode * np.pi / length)**2 - 1.0) * np.exp(-t_next) * np.sin(mode * np.pi * x[i] / length)
            else:
                f_n = 0.0
                f_np1 = 0.0
            if i == 1:
                b[idx] = u[i] + (1.0 - theta) * r * (u[i-1] - 2.0*u[i] + u[i+1]) + dt * ((1.0 - theta) * f_n + theta * f_np1)
            elif i == nx - 1:
                b[idx] = u[i] + (1.0 - theta) * r * (u[i-1] - 2.0*u[i] + u[i+1]) + dt * ((1.0 - theta) * f_n + theta * f_np1)
            else:
                b[idx] = u[i] + (1.0 - theta) * r * (u[i-1] - 2.0*u[i] + u[i+1]) + dt * ((1.0 - theta) * f_n + theta * f_np1)
        # Thomas 算法求解内部点
        c_prime = np.zeros(nx - 1)
        d_prime = np.zeros(nx - 1)
        c_prime[0] = upper[0] / diag[0]
        d_prime[0] = b[0] / diag[0]
        for i in range(1, nx - 1):
            denom = diag[i] - lower[i-1] * c_prime[i-1]
            c_prime[i] = upper[i] / denom
            d_prime[i] = (b[i] - lower[i-1] * d_prime[i-1]) / denom
        x_new = np.zeros(nx - 1)
        x_new[-1] = d_prime[-1]
        for i in range(nx - 3, -1, -1):
            x_new[i] = d_prime[i] - c_prime[i] * x_new[i+1]
        u[1:nx] = x_new
    return u
