import numpy as np

def solve(problem, nx, nt):
    alpha = problem['alpha']
    L = problem['length']
    T = problem['final_time']
    mode = problem['mode']
    source_kind = problem['source_kind']
    dx = L / nx
    dt = T / nt
    x = np.linspace(0.0, L, nx+1)
    N = nx - 1
    u = np.zeros(nx+1)
    for i in range(1, nx):
        u[i] = np.sin(mode * np.pi * x[i] / L)
    if nt == 0 or T == 0.0:
        return u
    k = 3
    a = [1.8333333333333333, -3.0, 1.5, -0.3333333333333333]

    def source(t):
        if source_kind == 'decay':
            return np.zeros(nx+1)
        else:
            f = np.zeros(nx+1)
            c = alpha * (mode * np.pi / L) ** 2 - 1.0
            for i in range(1, nx):
                f[i] = c * np.exp(-t) * np.sin(mode * np.pi * x[i] / L)
            return f

    def build_mat(theta, dtt):
        main = np.zeros(N)
        lower = np.zeros(N-1)
        upper = np.zeros(N-1)
        for i in range(N):
            main[i] = 1.0 + 2.0 * theta * alpha * dtt / dx**2
        for i in range(N-1):
            lower[i] = -theta * alpha * dtt / dx**2
            upper[i] = -theta * alpha * dtt / dx**2
        return main, lower, upper

    def thomas(main, lower, upper, rhs):
        n = len(rhs)
        cp = np.zeros(n-1)
        dp = np.zeros(n)
        dp[0] = rhs[0] / main[0]
        if n > 1:
            cp[0] = upper[0] / main[0]
        for i in range(1, n):
            den = main[i] - lower[i-1] * cp[i-1]
            dp[i] = (rhs[i] - lower[i-1] * dp[i-1]) / den
            if i < n-1:
                cp[i] = upper[i] / den
        sol = np.zeros(n)
        sol[n-1] = dp[n-1]
        for i in range(n-2, -1, -1):
            sol[i] = dp[i] - cp[i] * sol[i+1]
        return sol

    def step_be(u_cur, t_new, dtt):
        main, lower, upper = build_mat(1.0, dtt)
        fnew = source(t_new)
        rhs = np.array([u_cur[i+1] + dtt * fnew[i+1] for i in range(N)])
        sol = thomas(main, lower, upper, rhs)
        out = np.zeros(nx+1)
        out[1:nx] = sol
        return out

    n = 0
    while n < nt:
        n += 1
        t_new = n * dt
        if n < k:
            mvals = []
            for mm in range(1, k+1):
                sub = u.copy()
                h = dt / mm
                for j in range(1, mm+1):
                    sub = step_be(sub, t_new - dt + j * h, h)
                val = np.zeros(N)
                for i in range(N):
                    val[i] = sub[i+1]
                mvals.append(val)
            u_prev = np.zeros(N)
            for i in range(N):
                u_prev[i] = u[i+1]
            total = np.zeros(N)
            for mm in range(1, k+1):
                w = ((-1) ** (k - mm)) * (mm ** (k-1))
                denom = 1
                for q in range(1, mm):
                    denom *= q
                for q in range(1, k - mm + 1):
                    denom *= q
                w = w / denom
                total = total + w * mvals[mm-1]
            u = np.zeros(nx+1)
            u[1:nx] = total
        else:
            main, lower, upper = build_mat(1.0, dt)
            fnew = source(t_new)
            rhs = np.zeros(N)
            for i in range(N):
                s = 0.0
                for j in range(1, k+1):
                    s += a[j] * u[i+1]
                rhs[i] = -s + dt * fnew[i+1]
            sol = thomas(main, lower, upper, rhs)
            u = np.zeros(nx+1)
            u[1:nx] = sol
    return u
