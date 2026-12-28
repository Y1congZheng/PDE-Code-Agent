"""Five-point Dirichlet solver on [0,lx] x [0,ly]. Rows follow y."""
import numpy as np


def sine_basis(n):
    j = np.arange(1, n)
    return np.sqrt(2.0 / n) * np.sin((np.pi / n) * j[:, None] * j[None, :])


def solve(problem, nx, ny):
    hx, hy = problem["lx"] / nx, problem["ly"] / ny
    u = np.array(problem["boundary"], dtype=float)
    b = np.array(problem["rhs"], dtype=float)[1:-1, 1:-1].copy()
    # Move each known boundary value to the right-hand side.
    b[:, 0] += u[1:-1, 0] / hx**2
    b[:, -1] += u[1:-1, -1] / hx**2
    b[0, :] += u[0, 1:-1] / hy**2
    b[-1, :] += u[-1, 1:-1] / hy**2
    sx, sy = sine_basis(nx), sine_basis(ny)
    dx = 4 * np.sin(np.pi * np.arange(1, nx) / (2 * nx))**2 / hx**2
    dy = 4 * np.sin(np.pi * np.arange(1, ny) / (2 * ny))**2 / hy**2
    modes = (sy.T @ b @ sx) / (dy[:, None] + dx[None, :])
    u[1:-1, 1:-1] = sy @ modes @ sx.T
    return u
