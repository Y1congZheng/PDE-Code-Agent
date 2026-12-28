"""A fresh restricted subprocess for each experiment, with bounded grids and time."""
import json
import os
from pathlib import Path
import subprocess
import sys
from .guard import validate_code


def execute(code, problem, nx, nt, timeout=30):
    if type(nx) is not int or type(nt) is not int or not (4 <= nx <= 256 and 1 <= nt <= 200000):
        raise ValueError("网格范围: 4 <= nx <= 256, 1 <= nt <= 200000。")
    if nx * nt > 20000000:
        raise ValueError("当前原型限制 nx*nt <= 20000000，请缩小实验。")
    validate_code(code)
    return _run_worker({"code": code, "problem": problem, "nx": nx, "nt": nt}, timeout)


def execute_poisson(code, problem, nx, ny, timeout=10):
    if any(type(n) is not int or not 4 <= n <= 128 for n in (nx, ny)):
        raise ValueError("二维网格的每个方向限 4 至 128 个区间。")
    validate_code(code, poisson=True)
    return _run_worker({"code": code, "problem": problem, "nx": nx, "ny": ny}, timeout)


def _run_worker(task, timeout):
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "PATH", "TEMP", "TMP") if key in os.environ}
    env.update({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8"})
    try:
        proc = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("worker.py"))],
                              input=json.dumps(task), text=True, encoding="utf-8", capture_output=True,
                              timeout=timeout, env=env, cwd=str(Path(__file__).resolve().parents[1]),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"候选代码超过 {timeout} 秒，执行已终止。") from exc
    if proc.returncode:
        raise ValueError("执行进程失败: " + proc.stderr[-1500:])
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("执行进程未返回合法 JSON。") from exc
    if not result.get("ok"):
        raise ValueError(result.get("error", "未知执行错误"))
    return result["values"]
