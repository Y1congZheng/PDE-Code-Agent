"""Conservative code policy, not an operating-system security sandbox."""
import ast

ALLOWED_ATTRIBUTES = set("""array asarray arange linspace zeros ones empty full zeros_like ones_like
empty_like full_like sin cos tan exp log sqrt abs maximum minimum clip pi e inf float64 int64
diag dot matmul concatenate stack vstack hstack eye identity diff roll pad copy shape size ndim
T dtype reshape ravel flatten astype sum max min mean all any isfinite isnan isinf allclose
where linalg solve norm inv eigh eig eigvals eigvalsh outer get append pop clear tolist item multiply divide power finfo eps factorial comb""".split())
ALLOWED_BUILTINS = ("abs", "all", "any", "bool", "dict", "enumerate", "float", "int",
                    "len", "list", "max", "min", "range", "reversed", "round", "sum",
                    "str", "tuple", "zip", "ValueError", "RuntimeError", "ArithmeticError")
FORBIDDEN_NODES = (ast.ClassDef, ast.Global, ast.Nonlocal, ast.With, ast.AsyncWith,
                   ast.AsyncFunctionDef, ast.Await, ast.Yield, ast.YieldFrom, ast.Delete)
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "globals", "locals", "vars",
                   "getattr", "setattr", "delattr", "input", "breakpoint", "exit", "quit",
                   "help", "memoryview", "object", "type", "super"}


def validate_code(code, entry_point=None, *, poisson=False):
    if not isinstance(code, str) or not code.strip() or len(code) > 60000:
        raise ValueError("候选代码为空或超过 60000 字符。")
    tree = ast.parse(code)
    signature = ["problem", "nx", "ny" if poisson else "nt"]
    solve_found = False
    modules = ("numpy", "math") if entry_point is None else ("math", "typing")
    attributes = ALLOWED_ATTRIBUTES if entry_point is None else ALLOWED_ATTRIBUTES | set("append pop split replace join count startswith endswith lower upper strip sort index extend clear floor ceil trunc fabs modf List Tuple Dict Optional Any Set Union".split())
    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_NODES):
            raise ValueError(f"候选代码不支持语法: {type(node).__name__}")
        if isinstance(node, ast.Name) and (node.id.startswith("_") or node.id in FORBIDDEN_NAMES):
            raise ValueError(f"候选代码不允许名称: {node.id}")
        if isinstance(node, ast.Attribute) and node.attr not in attributes:
            raise ValueError(f"候选代码不允许属性: {node.attr}（第 {node.lineno} 行）")
        if isinstance(node, ast.Import):
            if any(alias.name not in modules for alias in node.names):
                raise ValueError("候选代码导入了当前任务不支持的模块。")
        if isinstance(node, ast.ImportFrom):
            if node.level or node.module not in modules:
                raise ValueError("候选代码导入了当前任务不支持的模块。")
            if any(alias.name.startswith("_") or alias.name not in attributes for alias in node.names):
                raise ValueError("不支持此 from-import 名称。")
        if isinstance(node, ast.FunctionDef):
            if node.name.startswith("_") or node.decorator_list:
                raise ValueError("辅助函数名称不能以下划线开头，也不支持装饰器。")
            if node.name == (entry_point or "solve"):
                solve_found = entry_point is not None or [arg.arg for arg in node.args.args] == signature
    if not solve_found:
        expected = entry_point or "solve(" + ", ".join(signature) + ")"
        raise ValueError(f"必须定义 {expected}。")
    return tree
