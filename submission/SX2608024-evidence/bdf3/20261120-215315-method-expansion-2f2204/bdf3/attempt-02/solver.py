import numpy as np

def solve(problem, nx, nt):
    alpha = problem['alpha']
    L = problem['length']
    T = problem['final_time']
    mode = problem['mode']
    source_kind = problem['source_kind']
    dx = L / nx
    dt = T / nt if nt > 0 else 0.0
    x = np.array([i * L / nx for i in range(nx + 1)])
    N = nx - 1
    u = np.zeros(nx + 1)
    for i in range(1, nx):
        u[i] = np.sin(mode * np.pi * x[i] / L)
    if nt == 0 or T == 0.0:
        return u
    k = 3
    a = [1.8333333333333333, -3.0, 1.5, -0.3333333333333333]

    def source(t):
        f = np.zeros(nx + 1)
        if source_kind == 'decay':
            return f
        c = alpha * (mode * np.pi / L) ** 2 - 1.0
        for i in range(1, nx):
            f[i] = c * np.exp(-t) * np.sin(mode * np.pi * x[i] / L)
        return f

    def thomas(main, lower, upper, rhs):
        n = len(rhs)
        cp = np.zeros(n)
        dp = np.zeros(n)
        dp[0] = rhs[0] / main[0]
        if n > 1:
            cp[0] = upper[0] / main[0]
        for i in range(1, n):
            den = main[i] - lower[i - 1] * cp[i - 1]
            dp[i] = (rhs[i] - lower[i - 1] * dp[i - 1]) / den
            if i < n - 1:
                cp[i] = upper[i] / den
        sol = np.zeros(n)
        sol[n - 1] = dp[n - 1]
        for i in range(n - 2, -1, -1):
            sol[i] = dp[i] - cp[i] * sol[i + 1]
        return sol

    def implicit_euler(u_cur, t_start, h):
        lam = alpha * h / dx ** 2
        main = np.zeros(N)
        lower = np.zeros(N - 1) if N > 1 else np.zeros(0)
        upper = np.zeros(N - 1) if N > 1 else np.zeros(0)
        for i in range(N):
            main[i] = 1.0 + 2.0 * lam
        for i in range(N - 1):
            lower[i] = -lam
            upper[i] = -lam
        t_new = t_start + h
        fnew = source(t_new)
        rhs = np.zeros(N)
        for i in range(N):
            rhs[i] = u_cur[i + 1] + h * fnew[i + 1]
        sol = thomas(main, lower, upper, rhs)
        out = np.zeros(nx + 1)
        out[1:nx] = sol
        return out

    def extrapolated_euler_startup(u_prev, t_prev, dtt):
        mvals = []
        for mm in range(1, k + 1):
            sub = u_prev.copy()
            h = dtt / mm
            t0 = t_prev
            for j in range(1, mm + 1):
                sub = implicit_euler(sub, t0, h)
                t0 += h
            val = np.zeros(N)
            for i in range(N):
                val[i] = sub[i + 1]
            mvals.append(val)
        total = np.zeros(N)
        for mm in range(1, k + 1):
            w = ((-1) ** (k - mm)) * (mm ** (k - 1))
            denom = 1
            for q in range(1, mm):
                denom *= q
            for q in range(1, k - mm + 1):
                denom *= q
            w = w / denom
            total = total + w * mvals[mm - 1]
        out = np.zeros(nx + 1)
        out[1:nx] = total
        return out

    history = [u.copy()]
    for n in range(1, nt + 1):
        t_new = n * dt
        if n < k:
            u_new = extrapolated_euler_startup(history[n - 1], (n - 1) * dt, dt)
        else:
            lam = alpha * dt / dx ** 2
            main = np.zeros(N)
            lower = np.zeros(N - 1) if N > 1 else np.zeros(0)
            upper = np.zeros(N - 1) if N > 1 else np.zeros(0)
            for i in range(N):
                main[i] = a[0] + 2.0 * lam
            for i in range(N - 1):
                lower[i] = -lam
                upper[i] = -lam
            fnew = source(t_new)
            rhs = np.zeros(N)
            for i in range(N):
                s = 0.0
                for j in range(1, k + 1):
                    s += a[j] * history[n - j][i + 1]
                rhs[i] = -s + dt * fnew[i + 1]
            sol = thomas(main, lower, upper, rhs)
            u_new = np.zeros(nx + 1)
            u_new[1:nx] = sol
        history.append(u_new.copy())
    return history[nt].copy()
