"""Save every attempt separately, including failures, without publishing anything."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import uuid
from .baseline import METHOD_THETA, source
from .model import ROOT
from .reporting import write_report,normalize_plot_options
from .validation import evaluate
from .fidelity import ThetaSpec
from .problem import validate_discretization


def new_run(prefix="run", output=None):
    path = Path(output) if output else ROOT / "outputs" / f"{datetime.now():%Y%m%d-%H%M%S}-{prefix}-{uuid.uuid4().hex[:6]}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def baseline_run(problem, method="crank-nicolson", nx=32, dt=0.001, output=None, convergence=True, method_spec=None,plot_options=None):
    plot_options=normalize_plot_options(plot_options)
    validate_discretization(problem, nx, dt)
    folder = new_run("baseline", output)
    from .methods import BDFSpec, GBDFSpec, GalerkinSpec, validate_method_grid
    from .method_sources import source_for_spec
    if method_spec is None:
        if method.startswith("gbdf") and method[4:].isdigit():
            method_spec = GBDFSpec(int(method[4:]))
        elif method.startswith("bdf") and method[3:].isdigit():
            method_spec = BDFSpec(int(method[3:]))
        elif method in ("fem-p1", "sine-galerkin"):
            method_spec = GalerkinSpec(method,ThetaSpec(0.5))
        else:
            method_spec = ThetaSpec(METHOD_THETA[method])
    code = source_for_spec(method_spec)
    validate_method_grid(problem,nx,dt,method_spec)
    (folder / "solver.py").write_text(code, encoding="utf-8")
    time_order = method_spec.time_order
    result = evaluate(code, problem, nx, dt, 2, time_order, convergence=convergence,
                      method_spec=method_spec)
    result.update({"provenance": f"手写离线基线 / {method_spec.to_dict()} / 未调用大模型",
                   "expected_space_order": method_spec.to_dict()["expected_space_order"], "expected_time_order": time_order,
                   "code_sha256": hashlib.sha256(code.encode()).hexdigest()})
    write_report(result, folder,plot_options=plot_options)
    return folder, result


def agent_run(client, problem, description, method_text, nx=32, dt=0.001,
              repairs=1, verify=False, output=None, convergence=True, log=lambda message: None,
              method_spec=None, initial_feedback=None,input_format='auto',plot_options=None):
    if not 0 <= repairs <= 3:
        raise ValueError("自动修复次数范围为 0 到 3。")
    if not description.strip() or not method_text.strip():
        raise ValueError("请填写需求和方法说明。")
    validate_discretization(problem, nx, dt)
    from .methods import validate_method_grid
    validate_method_grid(problem,nx,dt,method_spec)
    from .method_input import prepare_method
    prepared=prepare_method(method_text,input_format)
    plot_options=normalize_plot_options(plot_options)
    folder = new_run("agent", output)
    save_json(folder / "request.json", {"description": description, "method_text": method_text,
              "problem": problem.to_dict(), "nx": nx, "requested_dt": dt,
              "requested_model": client.model, "verify": verify,
              "method_spec": method_spec.to_dict() if method_spec else None,
              "initial_feedback": initial_feedback or [],'input_format':prepared['format'],
              'external_tex_references':prepared['external_references'],'plot_options':plot_options})
    feedback, attempts = list(initial_feedback or []), []
    status = "generation_failed"
    for attempt in range(1, (repairs + 2) if verify else 2):
        current = folder / f"attempt-{attempt:02d}"
        current.mkdir()
        log(f"第 {attempt} 次生成：{client.model}")
        try:
            independent_instruction = ""
            if method_spec is not None:
                independent_instruction = "\n"+method_spec.prompt_instruction()
            answer = client.generate(description+independent_instruction, prepared['model_text'], problem.to_dict(), feedback)
            save_json(current / "model_response.json", answer)
            if answer["missing_information"]:
                status = "needs_clarification"
                attempts.append({"attempt": attempt, "status": status, "questions": answer["missing_information"]})
                log("方法信息不足：" + "；".join(answer["missing_information"]))
                break
            code = answer["python_code"]
            (current / "solver.py").write_text(code, encoding="utf-8")
            if not verify:
                status = "generated_not_executed"
                attempts.append({"attempt": attempt, "status": status})
                log("代码已生成，可先查看方法理解和 solver.py，再进行验证。")
                break
            log("正在运行边界、初值、独立算例与网格加密检查……")
            result = evaluate(code, problem, nx, dt, answer.get("expected_space_order"),
                              answer.get("expected_time_order"), answer["spatial_operator"], convergence,
                              method_spec=method_spec)
            result.update({"provenance": f"模型生成 / 请求 {client.model} / 返回 {answer.get('returned_model')}",
                           "expected_space_order": method_spec.to_dict()["expected_space_order"] if method_spec else answer.get("expected_space_order"),
                           "expected_time_order": method_spec.time_order if method_spec else answer.get("expected_time_order"),
                           "code_sha256": hashlib.sha256(code.encode()).hexdigest()})
            write_report(result, current,plot_options=plot_options)
            status = "passed" if result["passed"] else "checks_failed"
            attempts.append({"attempt": attempt, "status": status, "checks": result["checks"]})
            if result["passed"]:
                log("当前数值检查通过。仍需人工核对方法说明与代码是否一致。")
                break
            feedback = [{"previous_code": code, "checks": result["checks"], "notes": result["notes"],
                         "instruction": "根据失败检查修复，保留原方法。不得用解析解代替数值演化。"}]
            log("存在未通过检查，将在次数上限内尝试修复。")
        except (ValueError, KeyError, TypeError, SyntaxError) as exc:
            # Generated content is not allowed to include credentials; transport
            # errors are sanitized by model.py before they reach this log.
            status = "execution_or_generation_failed"
            detail = str(exc)[:2000]
            failure = {"error":detail}
            if hasattr(exc,"checks"):
                failure['checks'] = exc.checks
            save_json(current / "failure.json", failure)
            if hasattr(exc, "raw_response"):
                save_json(current / "raw_response.json", exc.raw_response)
            attempts.append({"attempt": attempt, "status": status, "error": detail})
            feedback = [{"error": detail, "instruction": "修复上一轮问题，忠实保留用户数值方法。"}]
            if hasattr(exc,"checks"):
                feedback[0]['checks'] = exc.checks
            if (current / "solver.py").exists():
                feedback[0]["previous_code"] = (current / "solver.py").read_text(encoding="utf-8")
            log("本轮失败：" + detail)
    summary = {"status": status, "attempts": attempts, "requested_model": client.model,
               "scope": "测试通过仅表示当前内置算例通过，不代表任意 PDE 可解或已有收敛性证明。"}
    save_json(folder / "summary.json", summary)
    return folder, summary
