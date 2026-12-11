"""Small official HumanEval sample, kept separate from PDE-specific evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
from .guard import validate_code
from .model import make_client as DeepSeekClient, ROOT
from .workflow import new_run, save_json

CODE_SYSTEM = '''Implement the Python function described by the user prompt.
Return a JSON object with one field python_code containing complete Python source,
including the required function definition. No Markdown fences, no tests, no main block.
Use only Python builtins, math, and typing; no I/O, networking, commands, reflection,
classes, decorators, eval, exec, open, or names starting with underscores.
Do not use dunder attributes. Do not print. Do not change the requested function name.'''


def execute_code_test(code, task, timeout=10):
    validate_code(code, entry_point=task["entry_point"])
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "PATH", "TEMP", "TMP") if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("code_worker.py"))],
                input=json.dumps({"code": code, "entry_point": task["entry_point"], "test": task["test"]}),
                text=True, encoding="utf-8", capture_output=True, timeout=timeout, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return {"passed": False, "error": "执行超时"}
    if proc.returncode:
        return {"passed": False, "error": proc.stderr[-1500:]}
    return json.loads(proc.stdout)


def run_code_benchmark(model="deepseek-flash", output=None):
    client = DeepSeekClient(model=model)
    model=client.model
    tasks = json.loads((ROOT/"datasets/humaneval/samples.json").read_text(encoding="utf-8"))
    folder = new_run("humaneval-sample", output)
    rows = []
    for task in tasks:
        current = folder/task["task_id"].replace("/", "-")
        current.mkdir()
        print("标准代码任务："+task["task_id"], flush=True)
        try:
            # No canonical solution or test body is sent to the model.
            content, metadata = client.request_completion(CODE_SYSTEM, {"prompt": task["prompt"]}, max_tokens=2048)
            save_json(current/"raw_response.json", {"content": content, **metadata})
            answer = json.loads(content)
            code = answer["python_code"]
            (current/"candidate.py").write_text(code, encoding="utf-8")
            result = execute_code_test(code, task)
        except (ValueError, TypeError, KeyError, SyntaxError) as exc:
            result = {"passed": False, "error": str(exc)}
            if hasattr(exc, "raw_response"):
                save_json(current/"raw_response.json", exc.raw_response)
        save_json(current/"result.json", result)
        rows.append({"task_id": task["task_id"], **result})
    result = {"model": model, "passed": sum(row["passed"] for row in rows), "total": len(rows), "tasks": rows,
              "protocol": "HumanEval/0,/1,/2，每题一次生成；使用原始官方测试，但执行器有额外代码规则；不是官方完整pass@k评测。"}
    save_json(folder/"summary.json", result)
    lines = ["# HumanEval固定抽样", "", result["protocol"], "", f"模型：{model}；通过：{result['passed']}/{result['total']}。", "",
             "| 任务 | 通过 | 错误 |", "|---|---|---|"]
    lines.extend(f"| {row['task_id']} | {row['passed']} | {row.get('error','')} |" for row in rows)
    lines.extend(["", "题目、测试和许可证来自openai/human-eval；canonical_solution与测试未发送给模型。",
                  "这些基础代码题与PDE任务分开统计。不能以3题结果代表164题完整HumanEval成绩。"])
    (folder/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    return folder, result


def replay_code_benchmark(original):
    original = Path(original)
    tasks = json.loads((ROOT/"datasets/humaneval/samples.json").read_text(encoding="utf-8"))
    previous = json.loads((original/"summary.json").read_text(encoding="utf-8"))
    folder = new_run("humaneval-replay")
    rows = []
    for task in tasks:
        path = original/task["task_id"].replace("/", "-")/"candidate.py"
        try:
            code = path.read_text(encoding="utf-8")
            current = folder/task["task_id"].replace("/", "-")
            current.mkdir()
            (current/"candidate.py").write_text(code, encoding="utf-8")
            result = execute_code_test(code, task)
        except (OSError, ValueError, SyntaxError) as exc:
            result = {"passed": False, "error": str(exc)}
        rows.append({"task_id": task["task_id"], **result})
    result = {"model": previous["model"], "original_run": str(original), "original_passed": previous["passed"],
              "passed": sum(row["passed"] for row in rows), "total": len(rows), "new_api_calls": 0, "tasks": rows}
    save_json(folder/"summary.json", result)
    (folder/"report.md").write_text("# HumanEval已有输出重放\n\n"
        f"原始流程：{previous['passed']}/{previous['total']}；执行器校准后重放：{result['passed']}/{result['total']}。\n\n"
        "没有重新调用模型，没有修改原始结果。这是执行器兼容修正后的功能验证，不能代表完整HumanEval成绩。\n",
        encoding="utf-8")
    return folder, result
