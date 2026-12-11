"""Small, explicitly labelled fault-injection study; at most three API calls."""
import json
from pathlib import Path
from .baseline import theta_source
from .fidelity import ThetaSpec, check_fidelity
from .model import make_client as DeepSeekClient, ROOT
from .problem import HeatProblem
from .workflow import agent_run, new_run, save_json


def seeded_code(task):
    if task["id"] == "wrong_theta":
        return theta_source(task["seeded_theta"])
    if task["id"] == "missing_source":
        code = theta_source(task["theta_required"])
        return code.replace('if problem["source_kind"] == "manufactured":', 'if False:')
    raise ValueError("未知受控故障")


def metrics_for(cases):
    repairs = [case for case in cases if case["kind"] == "controlled_repair"]
    attempted = [case for case in repairs if case.get("repair_status") is not None]
    clarifications = [case for case in cases if case["kind"] == "clarification"]
    return {"seeded_faults": len(repairs),
            "seeded_faults_detected": sum(case["fault_detected"] for case in repairs),
            "repair_tasks_attempted": len(attempted),
            "repair_tasks_passed": sum(case["repair_status"] == "passed" for case in attempted),
            "clarification_tasks_attempted": len(clarifications),
            "clarification_tasks_passed": sum(case["passed"] for case in clarifications)}


def run_benchmark(model="deepseek-flash", offline=False, output=None, log=print):
    # Resolve credentials before creating files; offline must never instantiate a client.
    client = None if offline else DeepSeekClient(model=model)
    folder = new_run("stage02", output)
    dataset = json.loads((ROOT / "datasets" / "stage02_tasks.json").read_text(encoding="utf-8"))
    save_json(folder / "tasks.json", dataset)
    method_text = (ROOT / "methods" / "user_theta_example.txt").read_text(encoding="utf-8")
    cases = []
    for task in dataset["tasks"]:
        if task["kind"] == "clarification":
            if offline:
                continue
            log("信息不足测试：检查模型是否要求补充gamma与校正项定义。")
            current, result = agent_run(client, HeatProblem(), "实现用户给定的新格式，不得省略校正项。",
                       method_text+"\n"+task["method_text"], output=folder/task["id"],
                       repairs=0, verify=True, log=log)
            cases.append({"id": task["id"], "kind": task["kind"],
                          "status": result["status"], "passed": result["status"] == "needs_clarification",
                          "questions": result["attempts"][-1].get("questions", [])})
        else:
            log("受控故障："+task["id"])
            code = seeded_code(task)
            spec = ThetaSpec(task["theta_required"])
            current = folder / task["id"]
            current.mkdir()
            (current / "seeded_solver.py").write_text(code, encoding="utf-8")
            checks = check_fidelity(code, spec)
            detected = any(not check["passed"] for check in checks)
            save_json(current / "initial_checks.json", {"origin": "在手写基线上人工植入的故障，不是模型自然产生的错误",
                       "task": task, "checks": checks, "fault_detected": detected})
            row = {"id": task["id"], "kind": task["kind"], "fault_detected": detected,
                   "repair_status": None, "passed": detected}
            if not offline:
                feedback = [{"previous_code": code, "checks": checks,
                             "instruction": "修复此用户提供的程序，忠实保留theta=0.65及完整源项，不得返回解析解。"}]
                _, repaired = agent_run(client, HeatProblem(), "修复给定的PDE求解程序，并验证格式与数值结果。",
                       method_text, output=current/"repair", repairs=0, verify=True,
                       method_spec=spec, initial_feedback=feedback, log=log)
                row["repair_status"] = repaired["status"]
                row["passed"] = detected and repaired["status"] == "passed"
            cases.append(row)
        # Preserve progress after each task, including failed model attempts.
        save_json(folder / "progress.json", {"cases": cases, "metrics": metrics_for(cases)})
    result = {"model": None if offline else client.model, "offline": offline,
              "cases": cases, "metrics": metrics_for(cases), "passed": all(row["passed"] for row in cases),
              "scope": "小规模开发测试；人工植入故障不等于模型首次生成失败，不能据此推断通用成功率。"}
    save_json(folder / "summary.json", result)
    write_summary(folder, result)
    return folder, result


def write_summary(folder, result):
    m = result["metrics"]
    lines = ["# 阶段2：方法忠实性与受控修复", "",
             f"模式：{'离线故障检测' if result['offline'] else '真实模型 '+result['model']}。", "",
             f"- 人工故障检出：{m['seeded_faults_detected']}/{m['seeded_faults']}",
             f"- 受控修复通过：{m['repair_tasks_passed']}/{m['repair_tasks_attempted']}",
             f"- 信息不足时询问：{m['clarification_tasks_passed']}/{m['clarification_tasks_attempted']}", "",
             "| 任务 | 检出初始故障 | 模型结果 | 任务通过 |", "|---|---|---|---|"]
    for case in result["cases"]:
        status = case.get("repair_status") or case.get("status") or "未调用模型"
        detection = str(case["fault_detected"]) if "fault_detected" in case else "不适用"
        lines.append(f"| {case['id']} | {detection} | {status} | {case['passed']} |")
    lines.extend(["", "## 解释", "", result["scope"], "",
         "wrong_theta把0.65替换为0.8：两者都是空间二阶、时间一阶，只看收敛阶不足以区分。",
         "方法忠实性使用小网格稠密线性系统独立求解，与候选代码逐项对照。修复后的程序还要通过完整误差与收敛阶检查。",
         "初始故障、请求、反馈、各轮代码与报告均单独保存；没有改写旧轮次结果。",
         "0/0表示该类未运行，不代表通过或失败。还需更大的独立留出集、多次重复实验和自然生成错误案例。"])
    (folder / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
