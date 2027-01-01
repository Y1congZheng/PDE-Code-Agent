"""Matched-grid offline comparison with inspectable per-method results."""

import base64
import csv
from dataclasses import asdict, replace
from html import escape
import json
import math
import os
from pathlib import Path

from .model import ROOT
from .poisson import CASES, SPACES, PoissonProblem, poisson_run
from .poisson_report import COLUMNS, cells
from .reporting import PLOT_LOCK
from .workflow import new_run, save_json

KIND = "poisson-comparison"
DEFAULT = PoissonProblem(nx=8, ny=10, case="smooth")
COLORS = ("#265ec4", "#df7523", "#078370")


def compare_spatial(problem=DEFAULT, output=None, progress=None):
    """Always use the same problem and three refinement factors for each method."""
    params = asdict(problem)
    params.pop("spatial")
    folder = new_run(KIND, output)
    runs = {}
    for space, title in SPACES.items():
        if progress:
            progress(title)
        _, run = poisson_run(replace(problem, spatial=space), output=folder / space)
        runs[space] = run
    result = {
        "kind": KIND,
        "problem": params,
        "runs": runs,
        "api_calls": 0,
        "passed": all(run["passed"] for run in runs.values()),
    }
    validate_summary(result)
    with (folder / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = [
            "spatial",
            "passed",
            "case",
            "lx",
            "ly",
            "nx",
            "ny",
            "hx",
            "hy",
            "l2",
            "order",
            "linf",
            "linf_order",
            "residual",
            "boundary",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for space, run in runs.items():
            for row in run["rows"]:
                writer.writerow({**params, **row, "spatial": space, "passed": run["passed"]})
    with PLOT_LOCK:
        plot_comparison(folder, result)
        if all(runs[key]["passed"] for key in ("finite-difference", "fem-q1")):
            plot_comparison(folder, result, detail=True)
    write_html(folder, result)
    save_json(folder / "summary.json", result)
    return folder, result


def validate_summary(result):
    if (
        not isinstance(result, dict)
        or result.get("kind") != KIND
        or not isinstance(result.get("runs"), dict)
        or set(result["runs"]) != set(SPACES)
    ):
        raise ValueError("请选择包含三种空间方法的对比结果。")
    params = result["problem"]
    problem = PoissonProblem(**params)
    for space in SPACES:
        run = result["runs"][space]
        if (
            not isinstance(run, dict)
            or not isinstance(run.get("rows"), list)
            or type(run.get("passed")) is not bool
        ):
            raise ValueError("无法读取方法对比记录。")
        rows = run["rows"]
        if run["problem"] != asdict(replace(problem, spatial=space)) or len(rows) > 3:
            raise ValueError("对比结果的算例或初始网格不一致。")
        if run["passed"] and len(rows) != 3:
            raise ValueError("通过的实验应包含三层网格。")
        for i, row in enumerate(rows):
            if (row["nx"], row["ny"]) != (problem.nx * 2**i, problem.ny * 2**i):
                raise ValueError("加密网格不匹配。")
            for key, _ in COLUMNS:
                if row[key] is None and key.endswith("order"):
                    continue
                if not math.isfinite(row[key]):
                    raise ValueError("对比结果包含非有限值。")
    if result["passed"] != all(v["passed"] for v in result["runs"].values()):
        raise ValueError("对比结果状态不一致。")
    return problem


def read_summary(folder):
    result = json.loads((Path(folder) / "summary.json").read_text(encoding="utf-8"))
    validate_summary(result)
    return result


def table_rows(result):
    for space, title in SPACES.items():
        run = result["runs"][space]
        state = "通过" if run["passed"] else "未通过"
        for row in run["rows"] or [None]:
            yield (title, state, *(cells(row) if row else ["—"] * len(COLUMNS)))


def plot_comparison(folder, result, detail=False):
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import rc_context, font_manager

    zh = any(f.name == "Microsoft YaHei" for f in font_manager.fontManager.ttflist)
    with rc_context(
        {
            "font.family": "Microsoft YaHei" if zh else "DejaVu Sans",
            "font.size": 10,
            "axes.unicode_minus": False,
        }
    ):
        fig = Figure(figsize=(10.4, 3.1), dpi=160, layout="constrained")
        FigureCanvasAgg(fig)
        ns = [result["problem"]["nx"] * i for i in (1, 2, 4)]
        for ax, key, title in zip(fig.subplots(1, 2), ("l2", "linf"), ("L²", "L∞")):
            for (space, label), color, marker, english in zip(
                SPACES.items(), COLORS, ("o", "s", "^"), ("FD", "Q1 FEM", "Sine")
            ):
                run = result["runs"][space]
                if not run["passed"] or (detail and space == "sine-spectral"):
                    continue
                # Do not invent a positive floor for exact zero errors on log axes.
                values = [r[key] if r[key] > 0 else math.nan for r in run["rows"]]
                if detail:
                    # Display the measured coefficient of h_x², preserving the same x grids.
                    values = [r[key] / r["hx"] ** 2 for r in run["rows"]]
                draw = ax.plot if detail else ax.semilogy
                draw(
                    ns,
                    values,
                    color=color,
                    label=label if zh else english,
                    marker=marker,
                    mfc="white",
                    mew=1.6,
                    lw=2,
                )
            ax.set_xticks(ns)
            ax.set_xlabel("nx")
            ax.set_ylabel(title + (" 误差" if zh else " error") + (r" / $h_x^2$" if detail else ""))
            ax.grid(True, color="#e0e7ef")
            for spine in ax.spines.values():
                spine.set_color("#d0dce7")
            if ax.lines:
                ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.18), fontsize=9)
        fig.savefig(folder / ("scaled.png" if detail else "comparison.png"))


def write_html(folder, result):
    p = result["problem"]
    image = base64.b64encode((folder / "comparison.png").read_bytes()).decode("ascii")
    scaled = ""
    if (folder / "scaled.png").is_file():
        zoom = base64.b64encode((folder / "scaled.png").read_bytes()).decode("ascii")
        scaled = f'<details><summary>差分与有限元细看 · 误差除以 hₓ²</summary><img alt="两种二阶方法的缩放误差" src="data:image/png;base64,{zoom}"></details>'
    cols = ["空间离散", "验证", *(name for _, name in COLUMNS)]
    head = "".join(f"<th>{name}</th>" for name in cols)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in table_rows(result)
    )
    failures = "".join(
        f"<p>{SPACES[s]} · {escape(run.get('diagnosis', '未通过'))}</p>"
        for s, run in result["runs"].items()
        if not run["passed"]
    )
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>二维 Poisson · 空间方法对比</title>
<style>body{{background:#f1f6fa;color:#17314a;font:15px/1.65 system-ui;margin:4% auto;max-width:1100px}}
main{{background:white;padding:3%;border:1px solid #dae6ef}}b{{color:#087968}}h1{{margin:4px 0}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}div{{overflow:auto}}
td,th{{white-space:nowrap;text-align:right;padding:7px;border-bottom:1px solid #e2ebf2}}
th{{background:#eef5f8}}td:first-child,th:first-child{{text-align:left}}img{{width:100%}}summary{{cursor:pointer;color:#076b6a;font-weight:bold;padding:10px 0}}</style>
<main><b>PDE Code Agent　 /　离线参考方法</b><h1>二维 Poisson · 空间方法对比</h1>
<p>{CASES[p["case"]]}　 |　区域 {p["lx"]} × {p["ly"]}　 |　初始网格 {p["nx"]} × {p["ny"]}</p>
{failures}<img alt="三种方法的 L² 和 L∞ 误差" src="data:image/png;base64,{image}">
{scaled}<div><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<p>图中仅展示通过验证的方法，零误差不在对数轴绘制。L² 为节点误差的梯形求积估计。
双正弦伪谱法不拟合代数阶。各方法按自身离散方程检查残差，残差大小不能直接用于精度排名。</p></main></html>"""
    (folder / "report.html").write_text(html, encoding="utf-8")
