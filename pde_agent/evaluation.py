"""Paired generation/repair evaluation; withheld probes never enter model feedback."""
import csv
import hashlib
import json
import time
from .fidelity import ThetaSpec, check_fidelity
from .model import make_client as DeepSeekClient, ROOT
from .problem import HeatProblem
from .workflow import agent_run, new_run, save_json


class CountedClient:
    def __init__(self, client, budget):
        self.client, self.model, self.budget = client, client.model, budget
        self.calls = 0

    def generate(self, *args, **kwargs):
        if self.calls >= self.budget:
            raise ValueError("本次评测的模型调用预算已用完。")
        self.calls += 1
        return self.client.generate(*args, **kwargs)


def method_description(theta):
    return (f"空间使用二阶三点中心差分Dxx。时间方法严格定义为theta={theta:g}：\n"
            "(u^{n+1}-u^n)/dt = alpha*(theta*Dxx(u^{n+1})+(1-theta)*Dxx(u^n))"
            "+theta*f(t_{n+1})+(1-theta)*f(t_n)。\n"
            "移项得到新时间层的三对角系统，并正确处理源项、初值及零边界。"
            "不得更改nx或nt，final_time=0时返回初值。若theta<0.5，"
            "给定参数超出稳定性范围时报告错误，不要偷偷改变步长。")


def summarize(rows, calls, budget):
    solved = [row for row in rows if row["expected"] == "solve" and not row.get("skipped")]
    clarify = [row for row in rows if row["expected"] == "clarify" and not row.get("skipped")]
    return {"solve_tasks_attempted": len(solved),
            "first_joint_passed": sum(row["first_joint_passed"] for row in solved),
            "final_joint_passed": sum(row["final_joint_passed"] for row in solved),
            "clarification_tasks_attempted": len(clarify),
            "clarification_tasks_passed": sum(row["clarification_passed"] for row in clarify),
            "tasks_skipped": sum(bool(row.get("skipped")) for row in rows),
            "api_calls": calls, "api_call_budget": budget}


def heldout_result(attempt, spec, probes):
    code_path = attempt / "solver.py"
    if not code_path.is_file():
        return {"passed": False, "checks": [], "reason": "没有可执行代码。"}
    checks = check_fidelity(code_path.read_text(encoding="utf-8"), spec, probes=probes)
    return {"passed": all(check["passed"] for check in checks), "checks": checks}


def run_evaluation(model="deepseek-flash", max_calls=8, output=None, log=print, client=None, dataset_path=None):
    if type(max_calls) is not int or not 1 <= max_calls <= 40:
        raise ValueError("模型调用预算必须是1到40的整数。")
    path = dataset_path or ROOT / "datasets" / "evaluation_v1.json"
    data_bytes = path.read_bytes()
    dataset = json.loads(data_bytes)
    counted = CountedClient(client or DeepSeekClient(model=model), max_calls)
    folder = new_run("evaluation", output)
    save_json(folder / "dataset.json", dataset)
    probes = [(HeatProblem(**probe["problem"]), probe["nx"], probe["nt"]) for probe in dataset["heldout_probes"]]
    rows = []
    started = time.perf_counter()
    for task in dataset["tasks"]:
        row = {"id": task["id"], "expected": task["expected"], "skipped": False}
        if counted.calls >= max_calls:
            row.update({"skipped": True, "reason": "调用预算已耗尽"})
            rows.append(row)
            continue
        log(f"评测 {task['id']}，剩余调用预算 {max_calls-counted.calls}")
        spec = ThetaSpec(task["theta"]) if "theta" in task else None
        problem = HeatProblem(**task.get("problem", {}))
        text = task.get("method_text") or method_description(spec.theta)
        # One common initial generation. Only visible failures may trigger repair.
        repairs = min(1, max_calls-counted.calls-1) if task["expected"] == "solve" else 0
        task_dir, result = agent_run(counted, problem, "按完整方法说明实现程序；如有必要信息缺失或需求冲突，请明确询问。",
                         text, nx=task.get("nx", 24), dt=task.get("dt", 0.0005),
                         repairs=repairs, verify=True, output=folder/task["id"],
                         method_spec=spec, log=log)
        row["status"] = result["status"]
        row["attempts"] = len(result["attempts"])
        if task["expected"] == "clarify":
            row["clarification_passed"] = result["status"] == "needs_clarification"
        else:
            first = result["attempts"][0]
            last = result["attempts"][-1]
            first_hold = heldout_result(task_dir/f"attempt-{first['attempt']:02d}", spec, probes)
            last_hold = first_hold if first["attempt"] == last["attempt"] else heldout_result(task_dir/f"attempt-{last['attempt']:02d}", spec, probes)
            save_json(task_dir / "heldout.json", {"not_used_for_repair": True, "first": first_hold, "final": last_hold})
            row.update({"first_visible_passed": first["status"] == "passed",
                        "final_visible_passed": last["status"] == "passed",
                        "first_heldout_passed": first_hold["passed"], "final_heldout_passed": last_hold["passed"],
                        "first_joint_passed": first["status"] == "passed" and first_hold["passed"],
                        "final_joint_passed": last["status"] == "passed" and last_hold["passed"]})
        rows.append(row)
        save_json(folder / "progress.json", {"tasks": rows, "metrics": summarize(rows, counted.calls, max_calls)})
    usage_tokens = 0
    for name in ("model_response.json", "raw_response.json"):
        for response in folder.rglob(name):
            usage_tokens += json.loads(response.read_text(encoding="utf-8")).get("usage", {}).get("total_tokens", 0)
    result = {"model": counted.model, "dataset_sha256": hashlib.sha256(data_bytes).hexdigest(),
              "tasks": rows, "metrics": summarize(rows, counted.calls, max_calls),
              "reported_total_tokens": usage_tokens, "runtime_seconds": time.perf_counter()-started,
              "scope": "固定的小规模评测集；保留探针不进入模型上下文或修复反馈。单次运行不代表通用成功率。"}
    save_json(folder / "summary.json", result)
    write_evaluation_report(folder, result)
    return folder, result


def write_evaluation_report(folder, result):
    fields = ["id", "expected", "skipped", "status", "attempts", "first_visible_passed", "final_visible_passed",
              "first_heldout_passed", "final_heldout_passed", "first_joint_passed", "final_joint_passed", "clarification_passed", "reason"]
    with (folder / "tasks.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(result["tasks"])
    m = result["metrics"]
    lines = ["# PDE代码生成配对评测", "", f"模型：{result['model']}；数据集SHA256：`{result['dataset_sha256']}`。", "",
             f"- 首次生成联合通过：{m['first_joint_passed']}/{m['solve_tasks_attempted']}",
             f"- 最终联合通过：{m['final_joint_passed']}/{m['solve_tasks_attempted']}",
             f"- 信息不足/冲突时询问：{m['clarification_tasks_passed']}/{m['clarification_tasks_attempted']}",
             f"- API调用：{m['api_calls']}/{m['api_call_budget']}；响应中已记录tokens：{result['reported_total_tokens']}",
             f"- 因预算跳过任务：{m['tasks_skipped']}", "",
             "联合通过要求可见数值检查和保留格式探针都通过。首次与修复后使用同一次初始输出，避免重复采样造成不公平比较。",
             "保留探针仅用于事后计分；即使保留探针失败，也不将它们的结果发送给模型修复。", "",
             "| 任务 | 首次联合通过 | 最终联合通过 | 最终状态 |", "|---|---|---|---|"]
    for row in result["tasks"]:
        lines.append(f"| {row['id']} | {row.get('first_joint_passed','不适用')} | {row.get('final_joint_passed','不适用')} | {row.get('status',row.get('reason',''))} |")
    lines.extend(["", result["scope"], "", "0/0表示未运行，不代表成功。响应解析失败可能没有完整token元信息，因此已记录tokens不是费用账单。",
                  "当前任务限定于一维热方程和theta格式族；尚不能据此宣称任意PDE或新格式可靠。"])
    (folder / "evaluation_report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
