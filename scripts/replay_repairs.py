"""Recheck fixed before/after pairs. This script never creates an LLM client."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pde_agent.comparison import score_pde, heldout_pde
from pde_agent.methods import spec_from_dict
from pde_agent.reflection import reflect, describe
from pde_agent.workflow import new_run, save_json


def replay(output=None):
    dataset = (ROOT / "datasets/repair_cases.json").read_bytes()
    folder = new_run("offline-repairs", output)
    rows = []
    summary = {"dataset_sha256": hashlib.sha256(dataset).hexdigest(), "api_calls": 0,
               "protocol": "Codex 辅助修复历史失败代码，固定前后版本离线重放。保留算例沿用旧评测，非新盲测。",
               "cases": rows}
    lines = ["# 历史失败样例回归验证", "", summary["protocol"], "",
             "| 原始样例 | 原版 | 修订版 | 原版诊断 |", "|---|---|---|---|"]
    for case in json.loads(dataset):
        spec = spec_from_dict(case["method_spec"])
        row = {"id": case["id"], "change": case["change"]}
        for stage in ("original", "corrected"):
            code = case[stage]
            path = folder / case["id"] / stage
            path.mkdir(parents=True)
            (path/"solver.py").write_text(code, encoding="utf-8")
            fixed = score_pde(code, spec)
            hold = heldout_pde(code, spec)
            passed = fixed["passed"] and hold["passed"]
            row[stage] = {"passed": passed, "fixed": fixed["passed"], "heldout": hold["passed"],
                          "sha256": hashlib.sha256(code.encode()).hexdigest()}
            save_json(path/"score.json", {"fixed": fixed, "heldout": hold})
            save_json(path/"result.json", {"passed": passed, "checks": fixed["checks"]})
            if not fixed["passed"]:
                report = reflect(code, spec, fixed["checks"], fixed.get("error", ""))
                save_json(path/"reflection.json", report)
                (path/"diagnosis.txt").write_text(describe(report), encoding="utf-8")
                row[stage]["diagnosis"] = report["title"]
            if stage == "corrected":
                diff = difflib.unified_diff(case["original"].splitlines(), code.splitlines(),
                                            fromfile="original", tofile="corrected", lineterm="")
                (path/"changes.diff").write_text(case["change"]+"\n\n"+"\n".join(diff)+"\n", encoding="utf-8")
        rows.append(row)
        status = ["通过" if row[key]["passed"] else "未通过" for key in ("original", "corrected")]
        lines.append(f"| {case['id']} | {status[0]} | {status[1]} | {row['original'].get('diagnosis','')} |")
        print(lines[-1], flush=True)
    for key in ("original", "corrected"):
        summary[key+"_passed"] = sum(row[key]["passed"] for row in rows)
    lines += ["", "仅包含首轮失败的样例。修订代码已预先写入数据集，这个结果不能用来估计模型自动修复成功率。"]
    save_json(folder/"summary.json", summary)
    (folder/"report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(folder)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output")
    result = replay(parser.parse_args().output)
    sys.exit(0 if result["original_passed"] == 0 and result["corrected_passed"] == len(result["cases"]) else 2)
