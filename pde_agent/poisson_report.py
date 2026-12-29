"""Tables shared by the offline Poisson window and the HTML report."""
import base64
import csv
from html import escape
import os
from pathlib import Path

from .reporting import PLOT_LOCK
from .poisson import SPACES, CASES

COLUMNS = (("nx", "nx"), ("ny", "ny"), ("l2", "L² 误差"), ("order", "L² 阶"),
           ("linf", "L∞ 误差"), ("linf_order", "L∞ 阶"), ("residual", "归一化残差"))


def cells(row):
    def fmt(key, value):
        if value is None:
            return "—"
        if key in ("nx", "ny"):
            return str(value)
        return f"{value:.4f}" if key.endswith("order") else f"{value:.5e}"
    return [fmt(key, row[key]) for key, _ in COLUMNS]


def check_lines(result):
    for check in result["checks"]:
        value = check["value"]
        text = f"{value:.4e}" if isinstance(value, float) else str(value)
        yield ("通过" if check["passed"] else "失败") + "　" + check["name"] + "　" + text


def draw(folder, result, field):
    os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1]/".cache"/"matplotlib"))
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import rc_context, font_manager
    import numpy as np
    chinese = any(f.name == "Microsoft YaHei" for f in font_manager.fontManager.ttflist)
    font = ["Microsoft YaHei", "DejaVu Sans"] if chinese else ["DejaVu Sans"]
    with rc_context({"font.family": font, "font.size": 10, "axes.unicode_minus": False}):
        fig = Figure(figsize=(11, 3.45), dpi=160, layout="constrained")
        FigureCanvasAgg(fig)
        fig.get_layout_engine().set(wspace=.12)
        axes = fig.subplots(1, 3)
        p, rows = result["problem"], result["rows"]
        u, exact = field
        titles = ("数值解", "绝对误差", "网格加密") if chinese else ("Numerical solution", "Absolute error", "Refinement")
        for ax, data, name, cmap in zip(axes[:2], (u, np.abs(u-exact)), titles, ("viridis", "magma")):
            x, y = np.linspace(0, p["lx"], data.shape[1]), np.linspace(0, p["ly"], data.shape[0])
            im = ax.pcolormesh(x, y, data, shading="nearest", cmap=cmap)
            ax.set(xlabel="x", ylabel="y", xlim=(0,p["lx"]), ylim=(0,p["ly"]))
            ax.set_title(name, pad=10, loc="left")
            fig.colorbar(im, ax=ax, fraction=.05, pad=.04)
        ax = axes[2]
        ns = [r["nx"] for r in rows]
        for key, color, label, marker in (("l2", "#2162b4", "L²", "o"), ("linf", "#c25312", "L∞", "s")):
            ax.loglog(ns, [r[key] for r in rows], marker=marker, color=color, label=label)
        if p.get("spatial") != "sine-spectral":
            guide = [rows[0]["l2"]*.5*(ns[0]/n)**2 for n in ns]
            ax.loglog(ns, guide, "--", color="#677889", label="O(h²)")
        ax.set_xticks(ns, [str(n) for n in ns])
        ax.minorticks_off()
        ax.set_xlabel("nx")
        ax.grid(True, alpha=.2)
        ax.set_title(titles[2], loc="left", pad=10)
        ax.legend(frameon=False, fontsize=9, loc="best")
        fig.savefig(folder/"poisson.png")


def write_poisson_report(folder, result, field):
    rows = result["rows"]
    p = result["problem"]
    image = table = ""
    if rows:
        with (folder/"convergence.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        header = "".join(f"<th>{label}</th>" for _, label in COLUMNS)
        body = "".join("<tr>"+"".join(f"<td>{v}</td>" for v in cells(row))+"</tr>" for row in rows)
        table = f"<table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table>"
    if result["passed"]:
        u, exact = field
        with (folder/"field.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["x", "y", "numerical", "exact", "absolute_error"])
            for j in range(u.shape[0]):
                for i in range(u.shape[1]):
                    writer.writerow([i*rows[-1]["hx"], j*rows[-1]["hy"], u[j,i], exact[j,i], abs(u[j,i]-exact[j,i])])
        with PLOT_LOCK:
            draw(folder, result, field)
        png = base64.b64encode((folder/"poisson.png").read_bytes()).decode()
        image = f'<img alt="细网格数值解、绝对误差和收敛曲线" src="data:image/png;base64,{png}">'
    state = "通过" if result["passed"] else "未通过"
    checks = "".join(f"<li>{escape(line)}</li>" for line in check_lines(result))
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>二维 Poisson 方程验证报告</title>
<style>body{margin:3em auto;max-width:1060px;padding:0 4%;font:16px/1.7 system-ui;color:#16314b}
h1{font-size:26px}h2{font-size:18px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:8px;text-align:right;border-bottom:1px solid #d2dfe8}th{background:#edf4fb}
img{width:100%;margin-top:14px}div{overflow:auto}strong{color:#136781}p{overflow-wrap:anywhere}</style>"""
    case = CASES[p["case"]]
    space = p.get("spatial", "finite-difference")
    criterion = ("双正弦伪谱法按细网格最大误差 ≤ 1e-9 验收，表中不拟合代数阶。"
                 if space == "sine-spectral" else "两个方向同步加密，末两层实测阶与 2 相差不超过 0.25。")
    residual = {"finite-difference": "五点离散残差", "fem-q1": "Q1 弱形式残差除以 hx·hy",
                "sine-spectral": "扣除双线性提升后的正弦配点残差"}[space]
    html += f"""<h1>二维 Poisson 方程 · {SPACES[space]}</h1>
<strong>{state}　{result['source']}　{case}</strong>
<p>−Δu = f　矩形 {p['lx']} × {p['ly']}　初始网格 {p['nx']} × {p['ny']}　Dirichlet 边界</p>
<p>{escape(result.get('diagnosis', ''))}</p><div>{table}</div>{image}
<h2>验证依据</h2><ul>{checks}</ul>
<p>L² 使用二维梯形求积，L∞ 取节点最大误差。{criterion}
归一化残差为{residual}的最大绝对值 / max(1, max|f|)，限值 1e-8。有限算例只提供经验证据。</p></html>"""
    (folder/"report.html").write_text(html, encoding="utf-8")
