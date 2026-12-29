"""Independent nodal matrices for spatial probes and full-grid residuals."""
import numpy as np

from .execution import execute_poisson


def elements(n, h):
    # Assemble each 1D element, retaining boundary columns for Dirichlet elimination.
    mass = np.zeros((n+1, n+1))
    stiff = np.zeros_like(mass)
    for i in range(n):
        local = np.s_[i:i+2, i:i+2]
        mass[local] += h/6*np.array([[2., 1.], [1., 2.]])
        stiff[local] += np.array([[1., -1.], [-1., 1.]])/h
    return mass[1:-1], stiff[1:-1]


def sine_laplacian(n, length):
    # Apply the continuous eigenvalues to the interpolating sine polynomial.
    j = np.arange(1, n)
    v = np.sin(np.pi*np.outer(j, j)/n)
    return np.linalg.solve(v.T, (v*(np.pi*j/length)**2).T).T


def system(spatial, data):
    """Return terms A @ U_inner @ B.T and the boundary-corrected right side."""
    g = np.asarray(data["boundary"])
    f = np.asarray(data["rhs"])
    ny, nx = np.array(g.shape)-1
    if spatial == "fem-q1":
        mx, kx = elements(nx, data["lx"]/nx)
        my, ky = elements(ny, data["ly"]/ny)
        rhs = my @ f @ mx.T - my @ g @ kx.T - ky @ g @ mx.T
        terms = [(a[:, 1:-1], b[:, 1:-1]) for a, b in ((my, kx), (ky, mx))]
        return terms, rhs
    if spatial != "sine-spectral":
        raise ValueError("未知空间离散。")
    dx = sine_laplacian(nx, data["lx"])
    dy = sine_laplacian(ny, data["ly"])
    y = np.arange(1, ny)[:, None]/ny
    lift = (1-y)*g[0, 1:-1]+y*g[-1, 1:-1]
    return [(dy, np.eye(nx-1)), (np.eye(ny-1), dx)], f[1:-1, 1:-1]+dy@lift+lift@dx.T


def spatial_probe(code, spatial):
    nx, ny = 7, 5
    x = np.linspace(0, 1, nx+1)[None, :]
    y = np.linspace(0, 1, ny+1)[:, None]
    g = .3 + x - .7*y + .4*x*y
    if spatial == "fem-q1":
        g += np.cos(2*x + y)
    g[1:-1, 1:-1] = 0
    data = dict(lx=1.25, ly=.8, boundary=g.tolist(), rhs=(np.cos(3*x+y)+x*y**2).tolist())
    u = np.asarray(execute_poisson(code, data, nx, ny))
    terms, rhs = system(spatial, data)
    matrix = sum(np.kron(a, b) for a, b in terms)
    expected = g.copy()
    expected[1:-1, 1:-1] = np.linalg.solve(matrix, rhs.ravel()).reshape(rhs.shape)
    delta = np.abs(u-expected)
    hint = ("请检查 Q1 一致质量矩阵、源项边界节点及刚度矩阵的边界移项。" if spatial == "fem-q1"
            else "请检查双线性边界提升和连续特征值，不能用五点差分特征值代替谱微分。")
    edge = max(delta[[0, -1], :].max(), delta[:, [0, -1]].max())
    return float(edge), float(delta.max()), hint
