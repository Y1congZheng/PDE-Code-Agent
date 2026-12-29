"""Rectangular Q1 Galerkin with a consistent load for the nodal interpolant of f."""
import numpy as np


def axis(n, h):
    # Interior test functions against ALL trial nodes, including both endpoints.
    eye = np.eye(n+1)
    mass = h*(eye[:-2]+4*eye[1:-1]+eye[2:])/6
    stiff = (2*eye[1:-1]-eye[:-2]-eye[2:])/h
    j = np.arange(1, n)
    s = np.sqrt(2/n)*np.sin(np.pi/n*j[:, None]*j[None, :])
    angle = np.pi*j/n
    return mass, stiff, s, h*(2+np.cos(angle))/3, 4*np.sin(angle/2)**2/h


def solve(problem, nx, ny):
    mx, kx, sx, dx, ex = axis(nx, problem["lx"]/nx)
    my, ky, sy, dy, ey = axis(ny, problem["ly"]/ny)
    f = np.array(problem["rhs"], dtype=float)
    u = np.array(problem["boundary"], dtype=float)
    u[1:-1, 1:-1] = 0
    b = my @ f @ mx.T - ky @ u @ mx.T - my @ u @ kx.T
    modes = (sy.T @ b @ sx)/(ey[:, None]*dx[None, :]+dy[:, None]*ex[None, :])
    u[1:-1, 1:-1] = sy @ modes @ sx.T
    return u
