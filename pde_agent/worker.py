"""Trusted subprocess runner. No model key is supplied to this process."""
import builtins
import contextlib
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from pde_agent.guard import ALLOWED_BUILTINS, validate_code


def limited_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name not in ("numpy", "math"):
        raise ImportError("Only numpy and math are allowed")
    return builtins.__import__(name, globals, locals, fromlist, level)


def main():
    try:
        task = json.load(sys.stdin)
        code = task["code"]
        poisson = "ny" in task
        tree = validate_code(code, poisson=poisson)
        safe = {name: getattr(builtins, name) for name in ALLOWED_BUILTINS}
        safe["__import__"] = limited_import
        namespace = {"__builtins__": safe}
        with contextlib.redirect_stdout(io.StringIO()), np.errstate(over="raise", invalid="raise", divide="raise"):
            exec(compile(tree, "<candidate>", "exec"), namespace)
            last = task["ny"] if poisson else task["nt"]
            raw = namespace["solve"](task["problem"], task["nx"], last)
            if poisson and np.asarray(raw).dtype.kind not in "fiu":
                raise ValueError("二维解必须由实数构成。")
            values = np.asarray(raw, dtype=float)
        shape = (last+1, task["nx"]+1) if poisson else (task["nx"]+1,)
        if values.shape != shape or not np.all(np.isfinite(values)):
            if poisson:
                raise ValueError(f"二维解应为有限实数矩阵 U[j,i]，预期形状 {shape}，收到 {values.shape}。")
            raise ValueError("solve 必须返回长度 nx+1 的有限实数一维数组。")
        print(json.dumps({"ok": True, "values": values.tolist()}, allow_nan=False))
    except Exception as exc:
        # Keep only candidate frames. Never send worker paths, globals or locals.
        trace = exc.__traceback__
        location = ""
        while trace:
            frame = trace.tb_frame.f_code
            if frame.co_filename == "<candidate>":
                location = f"（{frame.co_name} 第 {trace.tb_lineno} 行）"
            trace = trace.tb_next
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:800]}{location}"}, ensure_ascii=True))


if __name__ == "__main__":
    main()
