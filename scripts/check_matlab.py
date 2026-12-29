"""Optional cross-language checks. Requires a local MATLAB with -batch support."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pde_agent.matlab import heat_matlab, poisson_matlab, save_matlab
from pde_agent.methods import make_spec, dense_method_reference
from pde_agent.poisson import CASES, SPACES, PoissonProblem, fields
from pde_agent.poisson_checks import system
from pde_agent.poisson_solver import solve
from pde_agent.problem import HeatProblem


def cases():
    for space in ("finite-difference", "fem-p1", "sine-galerkin"):
        for option in ({"theta": .5}, {"theta": .7}, {"bdf_order": 1}, {"bdf_order": 2},
                       {"bdf_order": 4}, {"bdf_order": 6}, {"gbdf_order": 3}, {"gbdf_order": 6}):
            spec = make_spec(spatial=space, **option)
            p = HeatProblem(.4, 1.3, .125, 2, "manufactured" if option != {"theta": .5} else "decay")
            yield (f"{space} {option}", heat_matlab(p, 10, .016, spec, False), "u",
                   dense_method_reference(p, 10, 8, spec))
    for space in SPACES:
        for case in CASES:
            p = PoissonProblem(nx=8, ny=10, spatial=space, case=case)
            expected = []
            for scale in (1, 2, 4):
                nx, ny = p.nx*scale, p.ny*scale
                data, exact = fields(p, nx, ny)
                if space == "finite-difference":
                    u = solve(data, nx, ny)
                else:
                    # Independent direct solve in nodal coordinates (small grids only).
                    pairs, rhs = system(space, data)
                    u = np.array(data["boundary"])
                    matrix = sum(np.kron(a, b) for a, b in pairs)
                    u[1:-1, 1:-1] = np.linalg.solve(matrix, rhs.ravel()).reshape(rhs.shape)
                expected.append([np.linalg.norm(u-exact)*np.sqrt(p.lx*p.ly/(nx*ny)), np.max(abs(u-exact))])
            yield (space+" "+case, poisson_matlab(p, False), "[reshape(results(:,3:4),[],1); U(:)]",
                   np.r_[np.ravel(expected, order="F"), u.ravel(order="F")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matlab", default="matlab")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        checks = {}
        commands = ["disp(version)"]
        for i, (label, source, expression, expected) in enumerate(cases()):
            name = f"pde_case_{i}"
            save_matlab(root/(name+".m"), source)
            commands.append(f"clear; {name}; writematrix({expression},'{name}.csv');")
            checks[label] = root/(name+".csv"), expected
        save_matlab(root/"run_pde_checks.m", "\n".join(commands))
        cmd = [args.matlab] + (["-wait"] if os.name == "nt" else []) + ["-batch", "run_pde_checks"]
        subprocess.run(cmd, cwd=root, timeout=240, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        errors = {}
        for label, (path, expected) in checks.items():
            actual = np.loadtxt(path, delimiter=",")
            np.testing.assert_allclose(actual, expected, atol=2e-10, rtol=0, equal_nan=False, err_msg=label)
            errors[label] = float(np.max(np.abs(actual-expected)))
        print(json.dumps({"passed": len(errors), "max_abs": max(errors.values()), "errors": errors}))


if __name__ == "__main__":
    main()
