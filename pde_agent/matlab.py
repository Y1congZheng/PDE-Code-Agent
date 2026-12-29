"""Offline MATLAB script generation from validated method selections only."""
import math
from pathlib import Path

from .fidelity import ThetaSpec
from .methods import (BDFSpec, BDF_COEFFICIENTS, GBDFSpec, space_of,
                      time_spec_of, validate_method_grid)


# Modal coordinates diagonalize both uniform P1 matrices and the FD operator.
HEAT_SPACE = {
    "finite-difference": """
S = sqrt(2/nx)*sin(pi/nx*(j*j'));
mass = ones(nx-1,1);
stiff = 4*sin(pi*j/(2*nx)).^2/h^2;
v = S'*sin(w*x(2:end-1));
F = amplitude*v;
""",
    "fem-p1": """
% Consistent P1 mass, stiffness, and exact sine load integrals.
e = ones(nx-1,1);
M = h/6*spdiags([e 4*e e], -1:1, nx-1, nx-1);
K = spdiags([-e 2*e -e], -1:1, nx-1, nx-1)/h;
S = sqrt(2/nx)*sin(pi/nx*(j*j'));
mass = sum(S.*(M*S),1)';
stiff = sum(S.*(K*S),1)';
v = S'*sin(w*x(2:end-1));
F = amplitude*(4*sin(w*h/2)^2/(h*w^2))*v;
""",
    "sine-galerkin": """
% Sine Galerkin coefficients for modes 1 ... nx-1.
S = sin(pi/nx*(j*j'));
mass = (L/2)*ones(nx-1,1);
stiff = mass.*(pi*j/L).^2;
v = double(j==mode);
F = amplitude*mass.*v;
"""}

THETA = """
if (1-2*theta)*dt*max(rate) > 2+1e-12
    error('Unstable theta time step');
end
for n = 1:nt
    forcing = (1-theta)*exp(-(n-1)*dt) + theta*exp(-n*dt);
    v = ((1-(1-theta)*dt*rate).*v + dt*forcing*force)./(1+theta*dt*rate);
end
"""

BDF = """
% Columns of H are ordered from newest to oldest.
H = zeros(nx-1,k);
H(:,1) = v;
for n = 1:nt
    if n < k
        v = zeros(nx-1,1);
        for m = 1:numel(weights)
            sub = dt/m;
            z = H(:,1);
            for i = 1:m
                z = (z+sub*exp(-((n-1)*dt+i*sub))*force)./(1+sub*rate);
            end
            v = v + weights(m)*z;
        end
    else
        v = (dt*exp(-n*dt)*force-H*a(2:end)')./(a(1)+dt*rate);
    end
    H = [v H(:,1:k-1)];
end
"""

GBDF = r"""
% Global time system, one equation per time node and one solve per spatial mode.
powers = (0:k)';
D = zeros(nt,nt+1);
for n = 1:nt
    start = min(max(n-nu,0),nt-k);
    nodes = start+(0:k);
    moments = (nodes-n).^powers;
    D(n,nodes+1) = (moments\double(powers==1))';
end
for i = 1:nx-1
    b = dt*exp(-(1:nt)'*dt)*force(i) - D(:,1)*v(i);
    z = (D(:,2:end)+dt*rate(i)*eye(nt))\b;
    v(i) = z(end);
end
"""

HEAT_END = r"""
u = [0; S*v; 0];
assert(all(isfinite(u)), 'Non-finite heat solution');
% Independent diagnostics, evaluated only after solving.
exact = exp(-exactRate*T)*sin(w*x);
exact([1 end]) = 0;
kernel = T*exp(-T)*ones(size(rate));
idx = abs(rate-1)>1e-10;
kernel(idx) = (exp(-T)-exp(-rate(idx)*T))./(rate(idx)-1);
semi = [0; S*(exp(-rate*T).*initial+kernel.*force); 0];
L2 = sqrt(h)*norm(u-exact);
Linf = norm(u-exact,inf);
spaceL2 = sqrt(h)*norm(semi-exact);
timeL2 = sqrt(h)*norm(u-semi);
fprintf('nx=%d nt=%d dt=%.8g L2=%.6e Linf=%.6e spaceL2=%.6e timeL2=%.6e\n', ...
        nx,nt,dt,L2,Linf,spaceL2,timeL2);
if showPlots
    figure;
    subplot(1,2,1); plot(x,exact,'k-',x,u,'bo'); legend('exact','numerical'); xlabel('x');
    subplot(1,2,2); plot(x,abs(u-exact)); title('Absolute error'); xlabel('x');
end
"""


def heat_matlab(problem, nx, dt, spec=None, plots=True):
    """Return a standalone script, never translate or execute candidate source."""
    if spec is None:
        spec = ThetaSpec(.5)
    time, space = time_spec_of(spec), space_of(spec)
    nt = validate_method_grid(problem, nx, dt, spec)
    if isinstance(time, ThetaSpec):
        z = math.pi*(nx-1)/nx
        h = problem.length/nx
        largest = 4*math.sin(z/2)**2/h**2
        if space == "fem-p1":
            largest /= (2+math.cos(z))/3
        elif space == "sine-galerkin":
            largest = (z/h)**2
        if (1-2*time.theta)*problem.alpha*largest*problem.final_time/nt > 2+1e-12:
            raise ValueError("当前空间方法的 θ 格式不稳定，请减小时间步长或增大 θ。")
        timing = f"theta = {time.theta};\n"+THETA
    elif isinstance(time, BDFSpec):
        k = time.order
        weights = [1.]
        if time.startup == "extrapolated-euler":
            weights = [(-1)**(k-m)*m**(k-1)/(math.factorial(m-1)*math.factorial(k-m))
                       for m in range(1, k+1)]
        timing = (f"% BDF{k}, startup: {time.startup}\nk = {k}; a = {list(BDF_COEFFICIENTS[k])};\n"
                  f"weights = {weights};\n"+BDF)
    elif isinstance(time, GBDFSpec):
        timing = f"% GBDF{time.order}\nk = {time.order}; nu = {time.nu};\n"+GBDF
    else:
        raise ValueError("MATLAB 导出仅支持 θ、BDF 和 GBDF。")
    manufactured = int(problem.source_kind == "manufactured")
    return f"""% Heat equation, zero Dirichlet data, {space}. Standalone MATLAB script.
showPlots = {int(bool(plots))};
alpha = {float(problem.alpha)}; L = {float(problem.length)}; T = {float(problem.final_time)};
nx = {nx}; nt = {nt}; mode = {problem.mode}; manufactured = {manufactured};
dt = T/nt; h = L/nx; w = mode*pi/L;
x = linspace(0,L,nx+1)'; j = (1:nx-1)';
amplitude = manufactured*(alpha*w^2-1);
exactRate = alpha*w^2-amplitude;
{HEAT_SPACE[space]}
rate = alpha*stiff./mass; force = F./mass; initial = v;
{timing}
{HEAT_END}"""


POISSON_SPACE = {
    "finite-difference": """
    b = f(2:ny,2:nx);
    b(:,1) = b(:,1)+g(2:ny,1)/hx^2;
    b(:,end) = b(:,end)+g(2:ny,end)/hx^2;
    b(1,:) = b(1,:)+g(1,2:nx)/hy^2;
    b(end,:) = b(end,:)+g(end,2:nx)/hy^2;
    lambda = 4*sin(pi*jy/(2*ny)).^2/hy^2 + 4*sin(pi*jx'/(2*nx)).^2/hx^2;
    U = g;
""",
    "fem-q1": """
    % Tensor-product Q1 Galerkin with a Q1 interpolant of f.
    Ix = eye(nx+1); Iy = eye(ny+1);
    Mx = hx/6*(Ix(1:nx-1,:)+4*Ix(2:nx,:)+Ix(3:end,:));
    My = hy/6*(Iy(1:ny-1,:)+4*Iy(2:ny,:)+Iy(3:end,:));
    Kx = (2*Ix(2:nx,:)-Ix(1:nx-1,:)-Ix(3:end,:))/hx;
    Ky = (2*Iy(2:ny,:)-Iy(1:ny-1,:)-Iy(3:end,:))/hy;
    b = My*f*Mx'-Ky*g*Mx'-My*g*Kx';
    mx = hx*(2+cos(pi*jx/nx))/3; my = hy*(2+cos(pi*jy/ny))/3;
    kx = 4*sin(pi*jx/(2*nx)).^2/hx; ky = 4*sin(pi*jy/(2*ny)).^2/hy;
    lambda = ky*mx'+my*kx';
    U = g;
""",
    "sine-spectral": """
    % Bilinear harmonic lift, continuous eigenvalues on the sine grid.
    U = (1-Y).*((1-X)*g(1,1)+X*g(1,end)) + Y.*((1-X)*g(end,1)+X*g(end,end));
    b = f(2:ny,2:nx);
    lambda = (pi*jy/Ly).^2 + (pi*jx'/Lx).^2;
"""}


def poisson_matlab(problem, plots=True):
    """Three-grid MATLAB experiment for the selected built-in spatial scheme."""
    case = {
        "mixed": """    second = .35*sin(3*pi*X).*sin(pi*Y);
    g = X+2*Y;
    exact = wave+second+g;
    f = f + pi^2*(9/Lx^2+1/Ly^2)*second;""",
        "sine": "    exact = wave;",
        "smooth": """    a = 1.8;
    exact = wave.*exp(a*cos(pi*X));
    f = pi^2*((1+3*a*cos(pi*X)-a^2*sin(pi*X).^2)/Lx^2 + 4/Ly^2).*exact;"""
    }[problem.case]
    return rf"""% -Delta U = f, {problem.spatial}, {problem.case}. Standalone MATLAB script.
showPlots = {int(bool(plots))}; spectral = {int(problem.spatial == 'sine-spectral')};
Lx = {float(problem.lx)}; Ly = {float(problem.ly)}; nx0 = {problem.nx}; ny0 = {problem.ny};
results = nan(3,6);
for level = 1:3
    nx = nx0*2^(level-1); ny = ny0*2^(level-1);
    hx = Lx/nx; hy = Ly/ny;
    [X,Y] = meshgrid((0:nx)/nx,(0:ny)/ny);
    wave = sin(pi*X).*sin(2*pi*Y);
    f = pi^2*(1/Lx^2+4/Ly^2)*wave;
    g = zeros(size(f));
{case}
    exact([1 end],:) = g([1 end],:); exact(:,[1 end]) = g(:,[1 end]);
    g(2:ny,2:nx) = 0;
    jx = (1:nx-1)'; jy = (1:ny-1)';
    Sx = sqrt(2/nx)*sin(pi/nx*(jx*jx'));
    Sy = sqrt(2/ny)*sin(pi/ny*(jy*jy'));
{POISSON_SPACE[problem.spatial]}
    modes = (Sy'*b*Sx)./lambda;
    U(2:ny,2:nx) = U(2:ny,2:nx)+Sy*modes*Sx';
    assert(all(isfinite(U(:))), 'Non-finite Poisson solution');
    delta = abs(U-exact);
    results(level,1:4) = [nx ny sqrt(hx*hy)*norm(delta,'fro') max(delta(:))];
    if ~spectral && level>1
        results(level,5:6) = log2(results(level-1,3:4)./results(level,3:4));
    end
end
disp('nx  ny  L2  Linf  orderL2  orderLinf (NaN = not fitted)');
fprintf('%4d %4d  %.6e  %.6e  %8.4f  %8.4f\n', results');
if showPlots
    figure;
    subplot(1,3,1); imagesc([0 Lx],[0 Ly],U); axis xy; colorbar; title('Solution');
    subplot(1,3,2); imagesc([0 Lx],[0 Ly],delta); axis xy; colorbar; title('Absolute error');
    subplot(1,3,3); loglog(results(:,1),results(:,3:4),'-o'); grid on;
    xlabel('nx'); legend('L2','Linf'); title('Refinement');
end
"""


def save_matlab(path, source):
    path = Path(path)
    if path.suffix.lower() != ".m":
        raise ValueError("MATLAB 文件须以 .m 结尾。")
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(source)
    return path
