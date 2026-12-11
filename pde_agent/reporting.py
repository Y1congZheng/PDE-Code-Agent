"""Reproducible CSV/JSON, Markdown reports and plots from measured data."""
import csv
import json
import threading
from pathlib import Path
from .report_tables import write_html_report

PLOT_LOCK=threading.RLock()


def normalize_plot_options(options=None):
    result={'solution':True,'pointwise_error':True,'convergence':True}
    if options is not None:
        if not isinstance(options,dict) or any(key not in result or type(value) is not bool for key,value in options.items()):
            raise ValueError('绘图选项必须使用solution、pointwise_error、convergence及布尔值。')
        result.update(options)
    return result


def write_report(result, output,plot_options=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    result['plot_options']=normalize_plot_options(plot_options if plot_options is not None else result.get('plot_options'))
    plot_result(result,output,result['plot_options'])
    (output / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    for name in ("space", "time"):
        rows = result[name]
        if rows:
            with (output / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    solution=result['solution']
    with (output/'solution.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream); writer.writerow(['x','numerical','analytic','signed_error','absolute_error'])
        writer.writerows((x,u,v,u-v,abs(u-v)) for x,u,v in zip(solution['x'],solution['numerical'],solution['exact']))
    s = result["single"]
    lines = ["# PDE 数值验证报告", "", f"- 来源：{result.get('provenance', '未记录')}",
             f"- 检查结果：{'全部通过' if result['passed'] else '存在未通过检查'}",
             f"- 单次网格：nx={s['nx']}, nt={s['nt']}, h={s['h']:.6g}, dt={s['dt']:.6g}, r={s['r']:.6g}",
             f"- L2 误差：{s['l2']:.8e}；L∞ 误差：{s['linf']:.8e}", "",
             result.get("error_definition","L2 使用含端点半权重的梯形求积；误差在终止时刻计算。"), "", "## 检查项目", ""]
    for check in result["checks"]:
        details = {key: value for key, value in check.items() if key not in ("name", "passed")}
        lines.append(f"- {'通过' if check['passed'] else '未通过'}：{check['name']}；{json.dumps(details, ensure_ascii=False)}")
    for title, key, step in (("空间网格加密", "space", "h"), ("时间网格加密", "time", "dt")):
        lines.extend(["", f"## {title}", ""])
        if not result[key]:
            lines.append("未运行，或当前方法缺少适用的参考解。")
            continue
        lines.extend(["| 步长 | nx | nt | L2 误差 | L∞ 误差 | 经验阶 |", "|---|---|---|---|---|---|"])
        for row in result[key]:
            order = "—" if row["observed_order"] is None else f"{row['observed_order']:.4f}"
            lines.append(f"| {row[step]:.6g} | {row['nx']} | {row['nt']} | {row['l2']:.6e} | {row['linf']:.6e} | {order} |")
    lines.extend(["", "## 解释与适用边界", "", *[f"- {note}" for note in result["notes"]],
                  f"- {result['scope']}", "", "模型提出的预期阶数是待验证声明；数值试验不能替代一致性、稳定性与收敛性证明。",
                  ""])
    for key,title,filename in (('solution','数值解与解析解','solution.png'),('pointwise_error','终止时刻点态误差','pointwise_error.png'),('convergence','L²/L∞收敛曲线','convergence.png')):
        if result['plot_options'][key]: lines.extend(['',f'![{title}]({filename})'])
    (output / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    write_html_report(result,output/'report.html',figure_dir=output)


def plot_result(result, output,options=None):
    with PLOT_LOCK:
        return _plot_result(result,Path(output),normalize_plot_options(options if options is not None else result.get('plot_options')))


def _plot_result(result,output,options):
    import os
    os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / ".cache" / "matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                         "svg.fonttype": "none", "axes.spines.top": False,
                         "axes.spines.right": False, "savefig.dpi": 300})
    solution = result["solution"]
    output.mkdir(parents=True,exist_ok=True)
    if options['solution']:
        plot_solution(plt,solution,output)
    if options['pointwise_error']:
        delta=[u-v for u,v in zip(solution['numerical'],solution['exact'])]
        fig,axes=plt.subplots(1,2,figsize=(7.2,3.3),layout='constrained')
        single=result['single']
        fig.suptitle(f"Final-time nodal error (T={result['problem']['final_time']:g}, nx={single['nx']}, nt={single['nt']})",fontsize=10)
        for ax,values,title,color,marker in ((axes[0],delta,'Signed nodal error','#0072B2','o'),
                     (axes[1],[abs(v) for v in delta],'Absolute nodal error','#D55E00','s')):
            ax.plot(solution['x'],values,marker=marker,color=color,markersize=3,linewidth=1.2)
            ax.set(xlabel='Position x (nondimensional)',ylabel='Error (nondimensional)',title=title)
            ax.grid(alpha=.2)
        axes[0].axhline(0,color='#777777',linewidth=.7,linestyle='--')
        save_figure(fig,output,'pointwise_error')
    if options['convergence']:
        plot_convergence(plt,result,output)


def plot_solution(plt,solution,output):
    fig, ax = plt.subplots(figsize=(7.2, 3.6), layout="constrained")
    ax.plot(solution["x"], solution["exact"], color="#0072B2", label="Analytic", lw=1.8)
    ax.plot(solution["x"], solution["numerical"], "o--", color="#D55E00", label="Numerical", markersize=3, lw=1)
    ax.set(xlabel="Position x (nondimensional)", ylabel="Solution u (nondimensional)", title="Final-time solution")
    ax.legend(frameon=False)
    ax.grid(alpha=0.2)
    save_figure(fig, output, "solution")


def plot_convergence(plt,result,output):
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.3), layout="constrained")
    for ax, key, step, title in zip(axes, ("space", "time"), ("h", "dt"), ("Spatial refinement", "Temporal refinement")):
        rows = result[key]
        if rows:
            valid = [row for row in rows if row["l2"] > 0]
            for metric,style,color,label in (('l2','o-','#0072B2',r'$L^2$'),('linf','s:','#D55E00',r'$L^\infty$')):
                metric_rows=[row for row in rows if row[metric]>0]
                if metric_rows:
                    ax.loglog([row[step] for row in metric_rows],[row[metric] for row in metric_rows],style,color=color,label=label,markersize=4)
            order = result.get("expected_space_order" if key == "space" else "expected_time_order")
            if order and valid:
                anchor = valid[-1]
                ax.loglog([r[step] for r in valid], [anchor["l2"]*(r[step]/anchor[step])**order for r in valid],
                          "--", color="#555555", label=f"Reference slope {order:g}")
            if ax.get_legend_handles_labels()[0]: ax.legend(frameon=False, fontsize=8)
            if valid:
                # Label measured steps only: automatic log minor labels overlap
                # when four temporal levels occupy less than one decade.
                ticks = sorted({row[step] for row in valid})
                ax.set_xticks(ticks)
                ax.set_xticklabels([f"{tick:.2g}" for tick in ticks], fontsize=8)
                from matplotlib.ticker import NullFormatter
                ax.xaxis.set_minor_formatter(NullFormatter())
        else:
            ax.text(0.5, 0.5, "Not evaluated", ha="center", va="center", transform=ax.transAxes)
        ax.set(xlabel=f"{step} (log scale)", ylabel="Error norm (log scale)", title=title)
        ax.grid(which="both", alpha=0.2)
    save_figure(fig, output, "convergence")


def save_figure(fig, output, stem):
    import matplotlib.pyplot as plt
    for extension in ("png", "svg"):
        fig.savefig(Path(output) / f"{stem}.{extension}", dpi=300)
    plt.close(fig)
