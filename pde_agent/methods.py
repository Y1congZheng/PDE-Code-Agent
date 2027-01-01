"""Composable method specifications: time integration and spatial Galerkin choices."""
from dataclasses import dataclass
import json
import math
import numpy as np

BDF_COEFFICIENTS = {
    1: (1., -1.), 2: (3/2, -2., 1/2), 3: (11/6, -3., 3/2, -1/3),
    4: (25/12, -4., 3., -4/3, 1/4),
    5: (137/60, -5., 5., -10/3, 5/4, -1/5),
    6: (49/20, -6., 15/2, -20/3, 15/4, -6/5, 1/6)}

METHOD_REGISTRY = {}


def register_method(family, factory):
    """Explicit developer registration; JSON never imports or executes plugin code."""
    if not isinstance(family,str) or not family.strip() or family in {"theta-centered-second","bdf-centered-second","gbdf-bvm","galerkin"} or family in METHOD_REGISTRY:
        raise ValueError("方法族名称无效或已注册。")
    if not callable(factory):
        raise ValueError("方法工厂必须可调用。")
    METHOD_REGISTRY[family] = factory


@dataclass(frozen=True)
class BDFSpec:
    order: int = 2
    startup: str | None = None

    def __post_init__(self):
        if type(self.order) is not int or self.order not in BDF_COEFFICIENTS:
            raise ValueError("固定步长BDF支持1到6阶。")
        if self.startup is None:
            object.__setattr__(self, "startup", "backward-euler" if self.order <= 2 else "extrapolated-euler")
        if self.startup not in ("backward-euler", "extrapolated-euler"):
            raise ValueError("未知BDF启动方式。")

    @property
    def time_order(self):
        return min(self.order, 2) if self.startup == "backward-euler" else self.order

    def to_dict(self):
        return {"family": "bdf-centered-second", "order": self.order, "startup": self.startup,
                "coefficients_newest_first": list(BDF_COEFFICIENTS[self.order]),
                "expected_space_order": 2, "expected_time_order": self.time_order,
                "origin": "用户独立指定的固定步长BDF规格"}

    def prompt_instruction(self):
        return ("用户独立指定BDF："+json.dumps(self.to_dict(), ensure_ascii=False)+
                "。公式sum(a_j*u[n-j],j=0..k)=dt*(alpha*Dxx(u[n])+f[n])。"
                "第1到k-1步必须使用指定启动器，不得直接使用解析解生成历史层。"
                "backward-euler是逐步隐式Euler；extrapolated-euler在每个启动步分别用m=1..k个隐式Euler子步，"
                "再以1/m为外推变量取到0，权重w_m=(-1)^(k-m)*m^(k-1)/((m-1)!*(k-m)!)。"
                "若用外推，第一步也必须外推。nt<k 时只做所需的启动步。"
                "差分递推左端主对角为 a0+2r，右端历史项为 -sum(a_j*u[n-j],j=1..k)，r=alpha*dt/h^2。"
                "后续始终使用完整k步系数，不得偷偷降低阶数或步长。")


@dataclass(frozen=True)
class GBDFSpec:
    """Brugnano/Trigiante GBDF as a boundary value method, with endpoint closures."""
    order: int = 3

    def __post_init__(self):
        if type(self.order) is not int or not 1 <= self.order <= 6:
            raise ValueError("当前GBDF-BVM支持1到6阶。")

    @property
    def time_order(self):
        return self.order

    @property
    def nu(self):
        return (self.order+2)//2

    def to_dict(self):
        return {"family":"gbdf-bvm","order":self.order,"nu":self.nu,
                "closure":"first-last-k-plus-one-node-derivatives","max_time_steps":256,
                "expected_space_order":2,"expected_time_order":self.order,
                "origin":"Brugnano/Trigiante时间边值GBDF，含初末附加公式"}

    def prompt_instruction(self):
        return ("独立GBDF-BVM规格："+json.dumps(self.to_dict(),ensure_ascii=False)+
                "。固定步长，全局时间节点0..N。对每个n=1..N，主区间nu<=n<=N-k+nu使用节点n-nu..n+k-nu；"
                "左端n<nu使用节点0..k，右端n>N-k+nu使用节点N-k..N。"
                "在所选k+1节点上对插值多项式于n求一阶导数，得到权重w_j；"
                "每行sum(w_j*u[j])=dt*(alpha*Dxx(u[n])+f[n])。u[0]为已知初值，其余时间层联立求解。"
                "不需要用户给最终状态，不得将其设为解析解；初末附加公式已经定义闭合。"
                "当前稠密时间原型限制k<=N<=256；final_time=0时返回初值。"
                "可对空间算子做离散正弦模态对角化，逐模态求全局时间系统，不可用普通因果BDF冒充。")


@dataclass(frozen=True)
class GalerkinSpec:
    spatial: str
    time_spec: object

    def __post_init__(self):
        if self.spatial not in ("fem-p1", "sine-galerkin"):
            raise ValueError("空间方法支持fem-p1和sine-galerkin。")
        from .fidelity import ThetaSpec
        if not isinstance(self.time_spec, (ThetaSpec, BDFSpec, GBDFSpec)):
            raise ValueError("Galerkin时间积分必须指定theta或BDF规格。")

    @property
    def time_order(self):
        return self.time_spec.time_order

    def to_dict(self):
        return {"family": "galerkin", "spatial": self.spatial, "time": self.time_spec.to_dict(),
                "expected_space_order": 2 if self.spatial == "fem-p1" else None,
                "expected_time_order": self.time_order,
                "origin": "用户指定空间弱形式和独立时间积分规格"}

    def prompt_instruction(self):
        if self.spatial == "fem-p1":
            spatial = ("空间必须采用均匀网格连续分片线性Galerkin有限元，使用一致质量矩阵，不可质量集总或改成有限差分。"
                       "内部自由度M对角2h/3、次对角h/6；K对角2/h、次对角-1/h。"
                       "初值取节点插值sin(wave*x_i)。精确载荷F_i(t)为f的正弦振幅乘"
                       "2*(1-cos(wave*h))/(h*wave**2)*sin(wave*x_i)。半离散方程M*u'=-alpha*K*u+F。")
        else:
            spatial = ("空间必须采用正弦谱Galerkin，基函数sin(j*pi*x/L)，j=1..nx-1。"
                       "质量M_jj=L/2、刚度K_jj=(j*pi/L)^2*L/2。初始正弦模态的对应系数为1，其余0。"
                       "源项投影只有对应mode非零。按指定时间方法演化模态系数，再在nx+1个节点重构。"
                       "不能直接返回时间解析解，也不能改成有限差分或有限元。")
        if isinstance(self.time_spec,GBDFSpec):
            timing = self.time_spec.prompt_instruction()+" 时间每行应为sum(w_j*M*u[j])+dt*alpha*K*u[n]=dt*F[n]。"
        elif isinstance(self.time_spec,BDFSpec):
            timing = self.time_spec.prompt_instruction()+" 对M系统必须是(a0*M+dt*alpha*K)u[n]=-sum(a_j*M*u[n-j])+dt*F[n]。"
        else:
            theta = self.time_spec.theta
            timing = f"theta={theta:g}，(M+theta*dt*alpha*K)u[n+1]=(M-(1-theta)*dt*alpha*K)u[n]+dt*((1-theta)*F[n]+theta*F[n+1])。"
        return spatial+" 时间积分："+timing+" 不可用有限差分算子替代质量/刚度系统。"


def time_spec_of(spec):
    return spec.time_spec if isinstance(spec, GalerkinSpec) else spec


def space_of(spec):
    return getattr(spec,"spatial","finite-difference")


def spec_from_dict(data):
    from .fidelity import ThetaSpec
    if data["family"] == "theta-centered-second":
        return ThetaSpec(data["theta"])
    if data["family"] == "bdf-centered-second":
        spec=BDFSpec(data["order"], data.get("startup"))
        if 'coefficients_newest_first' in data:
            coefficients=np.asarray(data['coefficients_newest_first'],dtype=float)
            target=np.asarray(BDF_COEFFICIENTS[spec.order])
            if coefficients.shape != target.shape or not np.allclose(coefficients,target,rtol=0,atol=1e-12):
                raise ValueError('输入系数与标准BDF不一致；加权/自定义BDF必须注册新方法族，不会被静默替换。')
        if any(key in data for key in ('weights','weight','gamma','beta')):
            raise ValueError('标准BDF规格不接受未定义的权重参数；请注册具有明确公式的新方法族。')
        return spec
    if data["family"] == "gbdf-bvm":
        spec=GBDFSpec(data["order"])
        if data.get('nu',spec.nu) != spec.nu or data.get('closure',spec.to_dict()['closure']) != spec.to_dict()['closure']:
            raise ValueError('GBDF参数不符合当前文献版本，请使用单独的方法族定义其他广义格式。')
        return spec
    if data["family"] == "galerkin":
        return GalerkinSpec(data["spatial"], spec_from_dict(data["time"]))
    if data["family"] in METHOD_REGISTRY:
        return METHOD_REGISTRY[data["family"]](data)
    raise ValueError("未知方法规格；请先注册对应实现与参考，不能只更换方法名称。")


def make_spec(theta=None, bdf_order=None, startup=None, spatial="finite-difference",gbdf_order=None):
    from .fidelity import ThetaSpec
    if sum(value is not None for value in (theta,bdf_order,gbdf_order)) > 1:
        raise ValueError("theta、BDF阶数、GBDF阶数只能选择一种。")
    if startup is not None and bdf_order is None:
        raise ValueError("BDF启动方式需要同时指定BDF阶数。")
    time = GBDFSpec(gbdf_order) if gbdf_order is not None else (BDFSpec(bdf_order,startup) if bdf_order is not None else (ThetaSpec(theta) if theta is not None else None))
    if spatial == "finite-difference":
        return time
    return GalerkinSpec(spatial,time or ThetaSpec(0.5))


def check_theta_step(problem, nx, nt, spec):
    """Maximum eigenvalue of the selected uniform Dirichlet space operator."""
    from .fidelity import ThetaSpec
    time, space = time_spec_of(spec), space_of(spec)
    if isinstance(time, ThetaSpec) and time.theta < .5:
        z = math.pi*(nx-1)/nx
        h = problem.length/nx
        largest = 4*math.sin(z/2)**2/h**2
        if space == "fem-p1":
            largest /= (2+math.cos(z))/3
        elif space == "sine-galerkin":
            largest = (z/h)**2
        else:
            # Match the conservative r bound in the standalone FD reference.
            largest = 4/h**2
        if (1-2*time.theta)*problem.alpha*largest*problem.final_time/nt > 2+1e-12:
            limit = 2/((1-2*time.theta)*problem.alpha*largest)
            raise ValueError(f"θ 格式不稳定，建议 Δt ≤ {limit*.99:.4g} 或 θ ≥ 0.5。")


def validate_method_grid(problem,nx,dt,spec):
    from .problem import validate_discretization
    nt = validate_discretization(problem,nx,dt)
    time = time_spec_of(spec)
    if isinstance(time,GBDFSpec) and not time.order <= nt <= 256:
        raise ValueError("当前GBDF-BVM要求阶数<=时间步数<=256，请调整dt；此限制会在API调用前检查。")
    try:
        check_theta_step(problem,nx,nt,spec)
    except (OverflowError, ZeroDivisionError):
        raise ValueError("网格尺度超出可计算范围。") from None
    return nt


def dense_operators(problem, nx, spatial):
    """Independent weak-form reference; FEM loads integrated by Gauss quadrature."""
    h = problem.length/nx
    wave = problem.mode*np.pi/problem.length
    x = np.linspace(0, problem.length, nx+1)
    u0 = np.sin(wave*x[1:-1])
    factor = problem.alpha*wave**2-1 if problem.source_kind == "manufactured" else 0.
    eye = np.eye(nx-1)
    neighbors = np.diag(np.ones(nx-2), 1)+np.diag(np.ones(nx-2), -1)
    if spatial == "finite-difference":
        return eye, (2*eye-neighbors)/h**2, u0, factor*u0
    if spatial == "fem-p1":
        mass = h*(2*eye/3+neighbors/6)
        stiffness = (2*eye-neighbors)/h
        points, weights = np.polynomial.legendre.leggauss(16)
        load = np.zeros(nx-1)
        for element in range(nx):
            locations = (element+0.5)*h+0.5*h*points
            values = factor*np.sin(wave*locations)
            for side, phi in ((0, (1-points)/2), (1, (1+points)/2)):
                node = element+side
                if 0 < node < nx:
                    load[node-1] += h/2*np.dot(weights, values*phi)
        return mass, stiffness, u0, load
    if spatial == "sine-galerkin":
        if problem.mode >= nx:
            raise ValueError("谱截断未包含当前初始模态。")
        coefficients = np.zeros(nx-1)
        coefficients[problem.mode-1] = 1
        mass = problem.length/2*eye
        stiffness = np.diag((np.arange(1,nx)*np.pi/problem.length)**2)*problem.length/2
        return mass, stiffness, coefficients, factor*problem.length/2*coefficients
    raise ValueError("未知空间算子。")


def dense_method_reference(problem, nx, nt, spec):
    from .fidelity import ThetaSpec
    time_spec = time_spec_of(spec)
    spatial = space_of(spec)
    mass, stiffness, initial, force = dense_operators(problem, nx, spatial)
    dt = problem.final_time/nt
    history = [initial.copy()]
    if isinstance(time_spec,GBDFSpec):
        if not time_spec.order <= nt <= 256:
            raise ValueError("GBDF-BVM时间区间数必须介于阶数和256之间。")
        width = nx-1
        system = np.zeros((nt*width,nt*width))
        rhs = np.zeros(nt*width)
        from numpy.polynomial import Polynomial
        for n in range(1,nt+1):
            start = 0 if n < time_spec.nu else (nt-time_spec.order if n > nt-time_spec.order+time_spec.nu else n-time_spec.nu)
            nodes = np.arange(start,start+time_spec.order+1)
            block = slice((n-1)*width,n*width)
            rhs[block] = dt*np.exp(-n*dt)*force
            for node in nodes:
                others = [int(value) for value in nodes if value != node]
                polynomial = Polynomial.fromroots(others)
                weight = polynomial.deriv()(n)/np.prod([node-other for other in others])
                if node == 0:
                    rhs[block] -= weight*(mass@initial)
                else:
                    system[block,(node-1)*width:node*width] += weight*mass
            system[block,block] += dt*problem.alpha*stiffness
        value = np.linalg.solve(system,rhs)[-width:]
        if spatial == "sine-galerkin":
            return np.sin(np.outer(np.linspace(0,problem.length,nx+1),np.arange(1,nx)*np.pi/problem.length))@value
        return np.concatenate(([0.],value,[0.]))
    if isinstance(time_spec, BDFSpec):
        # Derive coefficients from polynomial moments, independently of the table.
        nodes = -np.arange(time_spec.order+1, dtype=float)
        moments = nodes[None, :]**np.arange(time_spec.order+1)[:, None]
        derivative = np.zeros(time_spec.order+1)
        derivative[1] = 1
        coefficients = np.linalg.solve(moments, derivative)
        reciprocal = 1/np.arange(1,time_spec.order+1,dtype=float)
        rhs = np.zeros(time_spec.order)
        rhs[0] = 1
        weights = np.linalg.solve(reciprocal[None,:]**np.arange(time_spec.order)[:,None], rhs)
    for n in range(1,nt+1):
        if isinstance(time_spec, ThetaSpec):
            theta = time_spec.theta
            rhs = (mass-(1-theta)*dt*problem.alpha*stiffness)@history[-1]
            rhs += dt*((1-theta)*np.exp(-(n-1)*dt)+theta*np.exp(-n*dt))*force
            value = np.linalg.solve(mass+theta*dt*problem.alpha*stiffness, rhs)
        elif n < time_spec.order:
            counts = range(1,time_spec.order+1) if time_spec.startup == "extrapolated-euler" else (1,)
            value = np.zeros_like(initial)
            for m in counts:
                subdt, subvalue = dt/m, history[-1].copy()
                for j in range(1,m+1):
                    subrhs = mass@subvalue+subdt*np.exp(-((n-1)*dt+j*subdt))*force
                    subvalue = np.linalg.solve(mass+subdt*problem.alpha*stiffness, subrhs)
                value += (weights[m-1] if time_spec.startup == "extrapolated-euler" else 1)*subvalue
        else:
            rhs = dt*np.exp(-n*dt)*force
            for j in range(1,time_spec.order+1):
                rhs -= coefficients[j]*(mass@history[-j])
            value = np.linalg.solve(coefficients[0]*mass+dt*problem.alpha*stiffness, rhs)
        history.append(value)
        history = history[-max(1,getattr(time_spec,"order",1)):]
    value = history[-1]
    if spatial == "sine-galerkin":
        x = np.linspace(0,problem.length,nx+1)
        return np.sin(np.outer(x,np.arange(1,nx)*np.pi/problem.length))@value
    return np.concatenate(([0.],value,[0.]))


def semidiscrete_reference(problem, nx, spatial):
    if spatial == "finite-difference":
        return problem.semidiscrete_exact(nx)
    if spatial == "sine-galerkin":
        return problem.exact(np.linspace(0,problem.length,nx+1))
    h = problem.length/nx
    wave = problem.mode*np.pi/problem.length
    mass_eigenvalue = h*(2/3+np.cos(wave*h)/3)
    rate = problem.alpha*4*np.sin(wave*h/2)**2/(h*mass_eigenvalue)
    amplitude = np.exp(-rate*problem.final_time)
    if problem.source_kind == "manufactured":
        load = 2*(1-np.cos(wave*h))/(h*wave**2)
        forcing = (problem.alpha*wave**2-1)*load/mass_eigenvalue
        t = problem.final_time
        amplitude += forcing*(t*np.exp(-t) if abs(rate-1)<1e-10 else (np.exp(-t)-np.exp(-rate*t))/(rate-1))
    return amplitude*np.sin(wave*np.linspace(0,problem.length,nx+1))
