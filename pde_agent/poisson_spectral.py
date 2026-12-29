"""Double sine collocation with a harmonic bilinear boundary lift."""
import numpy as np


def axis(n, length):
    j = np.arange(1, n)
    s = np.sqrt(2/n)*np.sin(np.pi/n*j[:, None]*j[None, :])
    return s, (np.pi*j/length)**2


def solve(problem, nx, ny):
    g = np.array(problem["boundary"], dtype=float)
    x = np.arange(nx+1)[None, :]/nx
    y = np.arange(ny+1)[:, None]/ny
    u = (1-y)*((1-x)*g[0, 0]+x*g[0, -1])+y*((1-x)*g[-1, 0]+x*g[-1, -1])
    if max(np.max(np.abs(u[[0, -1], :]-g[[0, -1], :])),
           np.max(np.abs(u[:, [0, -1]]-g[:, [0, -1]]))) > 1e-10:
        raise ValueError("Sine collocation requires linear data on each edge")
    sx, dx = axis(nx, problem["lx"])
    sy, dy = axis(ny, problem["ly"])
    f = np.array(problem["rhs"], dtype=float)[1:-1, 1:-1]
    modes = (sy.T @ f @ sx)/(dy[:, None]+dx[None, :])
    u[1:-1, 1:-1] += sy @ modes @ sx.T
    return u
