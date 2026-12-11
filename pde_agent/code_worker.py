"""Separate runner for the bundled, trusted HumanEval test definitions."""
import builtins
import contextlib
import io
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pde_agent.guard import ALLOWED_BUILTINS, validate_code


def limited_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name not in ("math", "typing"):
        raise ImportError("Only math and typing are supported for code tasks")
    return builtins.__import__(name, globals, locals, fromlist, level)


def main():
    try:
        task = json.load(sys.stdin)
        tree = validate_code(task["code"], entry_point=task["entry_point"])
        safe = {name: getattr(builtins, name) for name in ALLOWED_BUILTINS}
        safe.update({name: getattr(builtins, name) for name in ("set", "sorted", "map", "filter", "isinstance", "AssertionError")})
        safe["__import__"] = limited_import
        candidate_globals = {"__builtins__": safe}
        trusted_tests = {}
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(tree, "<candidate>", "exec"), candidate_globals)
            exec(task["test"], trusted_tests)
            trusted_tests["check"](candidate_globals[task["entry_point"]])
        result = {"passed": True}
    except Exception as exc:
        result = {"passed": False, "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
