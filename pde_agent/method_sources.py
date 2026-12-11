"""Standalone NumPy solvers generated from explicitly selected method specs."""
import math
from .methods import BDFSpec, GBDFSpec, BDF_COEFFICIENTS, space_of, time_spec_of

GBDF_SOLVER = '''import numpy as np
ORDER = {order}
NU = {nu}
SPACE = {space!r}

def derivative_weights(offsets):
    matrix = np.zeros((ORDER+1,ORDER+1))
    for p in range(ORDER+1):
        matrix[p,:] = offsets**p
    target = np.zeros(ORDER+1)
    target[1] = 1.0
    return np.linalg.solve(matrix,target)

def solve(problem,nx,nt):
    length,alpha,total = problem['length'],problem['alpha'],problem['final_time']
    x = np.linspace(0,length,nx+1)
    wave = problem['mode']*np.pi/length
    initial = np.sin(wave*x)
    initial[0],initial[-1] = 0.0,0.0
    if total == 0:
        return initial
    if nt < ORDER or nt > 256:
        raise ValueError('GBDF-BVM requires ORDER<=nt<=256')
    h,dt = length/nx,total/nt
    if SPACE == 'finite-difference':
        rate = alpha*4*np.sin(wave*h/2)**2/h**2
        forcing = alpha*wave**2-1.0
    elif SPACE == 'fem-p1':
        mass_eigenvalue = h*(2.0/3.0+np.cos(wave*h)/3.0)
        rate = alpha*4*np.sin(wave*h/2)**2/(h*mass_eigenvalue)
        load = 4*np.sin(wave*h/2)**2/(h*wave**2)
        forcing = (alpha*wave**2-1.0)*load/mass_eigenvalue
    else:
        if problem['mode'] >= nx:
            raise ValueError('Sine mode exceeds cutoff')
        rate = alpha*wave**2
        forcing = alpha*wave**2-1.0
    if problem['source_kind'] != 'manufactured':
        forcing = 0.0
    matrix = np.zeros((nt,nt))
    rhs = dt*forcing*np.exp(-np.arange(1,nt+1)*dt)
    for n in range(1,nt+1):
        if n < NU:
            start = 0
        elif n > nt-ORDER+NU:
            start = nt-ORDER
        else:
            start = n-NU
        nodes = np.arange(start,start+ORDER+1)
        weights = derivative_weights(nodes-n)
        for j in range(ORDER+1):
            node = nodes[j]
            if node == 0:
                rhs[n-1] -= weights[j]
            else:
                matrix[n-1,node-1] += weights[j]
        matrix[n-1,n-1] += dt*rate
    amplitudes = np.linalg.solve(matrix,rhs)
    return amplitudes[-1]*initial
'''

SOLVER = '''import numpy as np

SPACE = {space!r}
TIME = {time!r}
THETA = {theta!r}
ORDER = {order!r}
STARTUP = {startup!r}
COEFFICIENTS = {coefficients!r}
STARTUP_WEIGHTS = {weights!r}

def tridiagonal(lower, diagonal, upper, rhs):
    b, d = diagonal.copy(), rhs.copy()
    for i in range(1, len(b)):
        factor = lower[i-1]/b[i-1]
        b[i] -= factor*upper[i-1]
        d[i] -= factor*d[i-1]
    result = np.empty(len(b))
    result[-1] = d[-1]/b[-1]
    for i in range(len(b)-2, -1, -1):
        result[i] = (d[i]-upper[i]*result[i+1])/b[i]
    return result

def multiply_tridiagonal(diagonal, off, value):
    result = diagonal*value
    result[:-1] += off*value[1:]
    result[1:] += off*value[:-1]
    return result

def solve(problem, nx, nt):
    alpha, length, total = problem['alpha'], problem['length'], problem['final_time']
    h, dt = length/nx, total/nt
    x = np.linspace(0, length, nx+1)
    wave = problem['mode']*np.pi/length
    initial = np.sin(wave*x[1:-1])
    mass = np.ones(nx-1)
    mass_off = np.zeros(nx-2)
    stiffness = np.full(nx-1,2/h**2)
    stiffness_off = np.full(nx-2,-1/h**2)
    force = initial.copy()
    if SPACE == 'fem-p1':
        mass = np.full(nx-1,2*h/3)
        mass_off = np.full(nx-2,h/6)
        stiffness = np.full(nx-1,2/h)
        stiffness_off = np.full(nx-2,-1/h)
        force = 4*np.sin(wave*h/2)**2/(h*wave**2)*initial
    if SPACE == 'sine-galerkin':
        if problem['mode'] >= nx:
            raise ValueError('Initial mode exceeds sine basis cutoff')
        mass = np.full(nx-1,length/2)
        stiffness = (np.arange(1,nx)*np.pi/length)**2*length/2
        stiffness_off = np.zeros(nx-2)
        initial = np.zeros(nx-1)
        initial[problem['mode']-1] = 1.0
        force = length/2*initial
    if problem['source_kind'] == 'manufactured':
        force = (alpha*wave**2-1)*force
    else:
        force = np.zeros(nx-1)

    def implicit_step(value, end_time, step):
        rhs = multiply_tridiagonal(mass,mass_off,value)+step*np.exp(-end_time)*force
        diagonal = mass+step*alpha*stiffness
        off = mass_off+step*alpha*stiffness_off
        return tridiagonal(off,diagonal,off,rhs)

    value = initial.copy()
    history = [value.copy()]
    for n in range(1,nt+1):
        if TIME == 'theta':
            rhs = multiply_tridiagonal(mass-(1-THETA)*dt*alpha*stiffness,
                       mass_off-(1-THETA)*dt*alpha*stiffness_off, value)
            rhs += dt*((1-THETA)*np.exp(-(n-1)*dt)+THETA*np.exp(-n*dt))*force
            diagonal = mass+THETA*dt*alpha*stiffness
            off = mass_off+THETA*dt*alpha*stiffness_off
            value = tridiagonal(off,diagonal,off,rhs)
        elif n < ORDER:
            value = np.zeros(nx-1)
            counts = range(1,ORDER+1) if STARTUP == 'extrapolated-euler' else (1,)
            for m in counts:
                subvalue = history[-1].copy()
                for j in range(1,m+1):
                    subvalue = implicit_step(subvalue,(n-1)*dt+j*dt/m,dt/m)
                weight = STARTUP_WEIGHTS[m-1] if STARTUP == 'extrapolated-euler' else 1.0
                value += weight*subvalue
        else:
            rhs = dt*np.exp(-n*dt)*force
            for j in range(1,ORDER+1):
                rhs -= COEFFICIENTS[j]*multiply_tridiagonal(mass,mass_off,history[-j])
            diagonal = COEFFICIENTS[0]*mass+dt*alpha*stiffness
            off = COEFFICIENTS[0]*mass_off+dt*alpha*stiffness_off
            value = tridiagonal(off,diagonal,off,rhs)
        history.append(value.copy())
        history = history[-ORDER:]
    if SPACE == 'sine-galerkin':
        frequencies = np.arange(1,nx)*np.pi/length
        return np.sin(x[:,None]*frequencies[None,:])@value
    return np.concatenate((np.zeros(1),value,np.zeros(1)))
'''


def source_for_spec(spec):
    from .fidelity import ThetaSpec
    from .baseline import theta_source
    if isinstance(spec,ThetaSpec):
        return theta_source(spec.theta)
    if hasattr(spec,"build_source"):
        return spec.build_source()
    time = time_spec_of(spec)
    if isinstance(time,GBDFSpec):
        return GBDF_SOLVER.format(order=time.order,nu=time.nu,space=space_of(spec))
    is_bdf = isinstance(time,BDFSpec)
    order = time.order if is_bdf else 1
    weights = [(-1)**(order-m)*m**(order-1)/(math.factorial(m-1)*math.factorial(order-m)) for m in range(1,order+1)]
    return SOLVER.format(space=space_of(spec), time="bdf" if is_bdf else "theta",
             theta=None if is_bdf else time.theta, order=order,
             startup=time.startup if is_bdf else "none",
             coefficients=list(BDF_COEFFICIENTS[order]) if is_bdf else [1.,-1.], weights=weights)
