"""Read-only local experiment browser for code, questions, checks and plots."""
import json
from copy import deepcopy
import uuid
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from PIL import Image,ImageTk
from .ui import configure_theme,place_window,font_controls,text_options
from .report_panel import NumericReportPanel
from .reporting import normalize_plot_options,plot_result
from .report_tables import write_html_report
from .model import ROOT


def read_text(path):
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


class ResultViewer(tk.Toplevel):
    def __init__(self, parent, folder):
        self.app_root=parent.winfo_toplevel()
        configure_theme(self.app_root)
        super().__init__(parent)
        self.folder = Path(folder)
        self.title("PDE Code Agent · 实验结果")
        place_window(self,width=1100,height=780,min_width=850,min_height=580)
        self.images = []
        self.plot_sources=[]
        self._plot_job=None
        self.code_value = ""
        self.current_result=None
        self.figure_dir=None
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        heading=ttk.Frame(frame)
        heading.pack(fill="x",pady=(0,8))
        ttk.Label(heading,text="实验结果",font=self.app_root.pde_fonts['strong']).pack(side="left")
        font_controls(heading,self.app_root).pack(side="right")
        ttk.Label(frame, text=str(self.folder), wraplength=1200,style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(0, 8))
        paths = {path.parent for name in ("solver.py", "candidate.py", "model_response.json", "results.json", "result.json", "failure.json", "generated_suite.json", "test_quality.json")
                 for path in self.folder.rglob(name)}
        self.items = {str(path.relative_to(self.folder)) or ".": path for path in sorted(paths)}
        if not self.items:
            self.items = {".": self.folder}
        self.selection = tk.StringVar(value=list(self.items)[-1])
        ttk.Label(row,text="实验轮次").pack(side="left",padx=(0,8))
        combo = ttk.Combobox(row, textvariable=self.selection, values=list(self.items), state="readonly", width=42)
        combo.pack(side="left", fill="x", expand=True)
        combo.bind("<<ComboboxSelected>>", lambda _: self.load())
        ttk.Button(row, text="导出当前代码", command=self.export_code).pack(side="right", padx=(8, 0))
        ttk.Button(row, text="导出可运行项目", command=self.export_project).pack(side="right", padx=(8, 0))
        self.html_button=ttk.Button(row,text="导出 HTML 报告",command=self.export_html)
        self.html_button.pack(side="right",padx=(8,0))
        notebook = ttk.Notebook(frame)
        self.notebook=notebook
        notebook.pack(fill="both", expand=True)
        self.texts = {}
        for name in ("总览", "方法理解与待补充信息", "生成代码", "自动测试", "诊断与修复"):
            widget = ScrolledText(notebook, wrap="none" if name == "生成代码" else "word",
                                  **text_options(self.app_root,code=name=="生成代码"))
            notebook.add(widget, text=name)
            self.texts[name] = widget
        self.report_panel=NumericReportPanel(notebook,self.app_root)
        notebook.add(self.report_panel,text="数值报告")
        raw=ScrolledText(notebook,wrap="none",**text_options(self.app_root,code=True))
        notebook.add(raw,text="报告原文")
        self.texts['报告原文']=raw
        checks_frame = ttk.Frame(notebook)
        notebook.add(checks_frame, text="检查明细")
        self.checks = ttk.Treeview(checks_frame, columns=("status", "details"), show="tree headings")
        self.checks.heading("#0", text="检查项目")
        self.checks.heading("status", text="结果")
        self.checks.heading("details", text="依据")
        self.checks.column("#0", width=300)
        self.checks.column("status", width=70, stretch=False)
        self.checks.column("details", width=600)
        checks_frame.rowconfigure(0,weight=1)
        checks_frame.columnconfigure(0,weight=1)
        self.checks.grid(row=0,column=0,sticky="nsew")
        checks_vertical=ttk.Scrollbar(checks_frame,orient="vertical",command=self.checks.yview)
        checks_vertical.grid(row=0,column=1,sticky="ns")
        checks_horizontal=ttk.Scrollbar(checks_frame,orient="horizontal",command=self.checks.xview)
        checks_horizontal.grid(row=1,column=0,sticky="ew")
        self.checks.configure(xscrollcommand=checks_horizontal.set,yscrollcommand=checks_vertical.set)
        self.checks.tag_configure("passed",foreground="#166349")
        self.checks.tag_configure("failed",foreground="#A62234",background="#FFF1F2")
        plot_frame = ttk.Frame(notebook)
        notebook.add(plot_frame, text="图表")
        plot_tools=ttk.Frame(plot_frame,padding=(8,8))
        plot_tools.pack(fill="x")
        self.plot_mode=tk.StringVar(value="fit")
        ttk.Label(plot_tools,text="图表显示").pack(side="left",padx=(0,10))
        ttk.Radiobutton(plot_tools,text="适应窗口",variable=self.plot_mode,value="fit",command=self.render_plots).pack(side="left",padx=6)
        ttk.Radiobutton(plot_tools,text="原图 100%",variable=self.plot_mode,value="original",command=self.render_plots).pack(side="left",padx=6)
        choices=ttk.Frame(plot_frame,padding=(8,0,8,8)); choices.pack(fill="x")
        self.pointwise_error=tk.BooleanVar(value=True)
        self.convergence_plot=tk.BooleanVar(value=True)
        ttk.Checkbutton(choices,text="终止时刻点态误差",variable=self.pointwise_error).pack(side="left",padx=6)
        ttk.Checkbutton(choices,text="L² / L∞ 收敛曲线",variable=self.convergence_plot).pack(side="left",padx=6)
        self.redraw_button=ttk.Button(choices,text="重绘已有数据",command=self.redraw_plots)
        self.redraw_button.pack(side="left",padx=10)
        plot_area=ttk.Frame(plot_frame)
        plot_area.pack(fill="both",expand=True)
        plot_area.rowconfigure(0,weight=1)
        plot_area.columnconfigure(0,weight=1)
        self.canvas = tk.Canvas(plot_area, highlightthickness=0, bg="white")
        scrollbar = ttk.Scrollbar(plot_area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.grid(row=0,column=1,sticky="ns")
        self.canvas.grid(row=0,column=0,sticky="nsew")
        horizontal=ttk.Scrollbar(plot_area,orient="horizontal",command=self.canvas.xview)
        horizontal.grid(row=1,column=0,sticky="ew")
        self.canvas.configure(xscrollcommand=horizontal.set)
        self.plot_container = ttk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.plot_container, anchor="nw")
        self.plot_container.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",self.schedule_plot_render)
        overview = read_text(self.folder/"evaluation_report.md") or read_text(self.folder/"report.md")
        if not overview:
            overview = read_text(self.folder/"summary.json") or "本次实验未产生总览，请选择具体轮次。"
        if (self.folder/"summary.json").is_file() and not (self.folder/"report.md").is_file():
            summary = json.loads(read_text(self.folder/"summary.json"))
            if isinstance(summary,dict) and isinstance(summary.get("attempts"),list) and summary.get("requested_model"):
                labels = {"passed":"通过", "checks_failed":"数值检查未通过",
                          "execution_or_generation_failed":"生成或执行失败",
                          "generated_not_executed":"已生成，未执行", "needs_clarification":"等待补充信息"}
                lines = ["请求模型  "+str(summary["requested_model"]), ""]
                for item in summary["attempts"]:
                    status = labels.get(item["status"],item["status"])
                    lines.append(f"第 {item['attempt']} 轮    {status}    {item.get('diagnosis','')}")
                    lines.extend(item.get("questions", []))
                overview = "\n".join(lines+["",summary.get("scope","")])
        self.set_text("总览", overview)
        self.load()
        if (self.items[self.selection.get()]/"diagnosis.txt").is_file():
            notebook.select(self.texts["诊断与修复"].frame)

    def set_text(self, name, text):
        widget = self.texts[name]
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def load(self):
        path = self.items[self.selection.get()]
        diagnosis = read_text(path/"diagnosis.txt")
        changes = read_text(path/"changes.diff")
        prior = ""
        if changes and path.name.startswith("attempt-") and path.name[8:].isdigit() and path != self.folder:
            prior = read_text(path.parent/f"attempt-{int(path.name[8:])-1:02d}"/"diagnosis.txt")
        sections = [s for s in (("上一轮诊断\n"+prior if prior else ""),
                    ("本轮诊断\n"+diagnosis if diagnosis else ""),
                    ("代码改动（− 删除，+ 新增）\n"+changes if changes else "")) if s]
        self.set_text("诊断与修复", "\n\n".join(sections) or "本轮没有诊断或代码改动记录。")
        self.code_value = read_text(path/"solver.py") or read_text(path/"candidate.py")
        self.set_text("生成代码", self.code_value or "本轮没有生成可执行代码。请查看待补充信息或失败原因。")
        tests=read_text(path/'test_generated_method.py') or read_text(path/'generated_assertions.py')
        plan=read_text(path/'generated_suite.json') or read_text(path/'test_quality.json')
        self.set_text('自动测试',(tests+'\n\n'+plan).strip() or '本轮未生成自动测试。')
        model = path/"model_response.json"
        if model.is_file():
            data = json.loads(read_text(model))
            fields = ("interpretation", "method_summary", "assumptions", "missing_information",
                      "raw_missing_information", "response_normalizations", "response_warnings", "requested_model", "returned_model", "usage")
            explanation = json.dumps({key: data[key] for key in fields if key in data}, ensure_ascii=False, indent=2)
        else:
            explanation = read_text(path/"raw_response.json") or "手写基线或用户选择的代码，没有模型理解记录。"
        self.set_text("方法理解与待补充信息", explanation)
        report = read_text(path/"report.md") or read_text(path/"failure.json") or read_text(path/"result.json")
        self.set_text("报告原文", report or "本轮尚未执行数值验证。")
        self.checks.delete(*self.checks.get_children())
        self.current_result=None
        self.figure_dir=path
        results = path/"results.json"
        if results.is_file():
            result = json.loads(read_text(results))
            self.current_result=result
            for check in result["checks"]:
                details = {key: value for key, value in check.items() if key not in ("name", "passed", "problem")}
                self.checks.insert("", "end", text=check["name"], values=("通过" if check["passed"] else "未通过", json.dumps(details, ensure_ascii=False)),tags=("passed" if check['passed'] else "failed",))
        elif (path/"result.json").is_file():
            result = json.loads(read_text(path/"result.json"))
            if 'checks' in result:
                for check in result['checks']:
                    self.checks.insert('', 'end',text=check['name'],values=('通过' if check['passed'] else '未通过',str(check.get('error',check.get('max_difference','')))))
            else:
                self.checks.insert("", "end", text="官方HumanEval测试断言", values=("通过" if result["passed"] else "未通过", result.get("error", "全部断言通过")))
        elif (path/"failure.json").is_file():
            failure=json.loads(read_text(path/"failure.json"))
            for check in failure.get('checks',[]):
                self.checks.insert('', 'end', text=check['name'], values=('通过' if check['passed'] else '未通过',str(check.get('max_difference',check.get('error','')))))
        self.report_panel.load(self.current_result)
        state='normal' if self.current_result is not None else 'disabled'
        self.html_button.configure(state=state)
        self.redraw_button.configure(state=state)
        options=normalize_plot_options(self.current_result.get('plot_options') if self.current_result else None)
        self.pointwise_error.set(options['pointwise_error'])
        self.convergence_plot.set(options['convergence'])
        self.load_plot_images()

    def load_plot_images(self):
        self.plot_sources.clear()
        options=normalize_plot_options(self.current_result.get('plot_options') if self.current_result else None)
        for stem,title,key in (("solution","终止时刻：数值解与解析解","solution"),
                               ("pointwise_error","终止时刻：节点有符号误差与绝对误差","pointwise_error"),
                               ("convergence","空间与时间网格加密：L² / L∞ 误差","convergence")):
            path=self.figure_dir/(stem+'.png')
            if options[key] and path.is_file():
                with Image.open(path) as source:
                    self.plot_sources.append((title,source.copy()))
        self.render_plots()

    def redraw_plots(self):
        if self.current_result is None:
            return
        # Rendering is a view operation: preserve the original experiment files.
        result=deepcopy(self.current_result)
        result['plot_options']=normalize_plot_options({'solution':True,'pointwise_error':self.pointwise_error.get(),
                                                      'convergence':self.convergence_plot.get()})
        directory=ROOT/'.cache'/('render-'+uuid.uuid4().hex[:12])
        self.configure(cursor='watch')
        self.redraw_button.configure(state='disabled')
        self.update_idletasks()
        try:
            plot_result(result,directory)
            self.current_result=result
            self.figure_dir=directory
            self.load_plot_images()
        except (ValueError,OSError,KeyError) as exc:
            messagebox.showerror('绘图失败',str(exc),parent=self)
        finally:
            self.configure(cursor='')
            self.redraw_button.configure(state='normal')

    def export_html(self):
        if self.current_result is None:
            return
        filename=filedialog.asksaveasfilename(parent=self,defaultextension='.html',initialfile='PDE数值报告.html',filetypes=[('HTML报告','*.html')])
        if filename:
            try:
                write_html_report(self.current_result,filename,figure_dir=self.figure_dir)
            except (ValueError,OSError) as exc:
                messagebox.showerror('导出报告失败',str(exc),parent=self)

    def schedule_plot_render(self,event=None):
        if self._plot_job is not None:
            self.after_cancel(self._plot_job)
        self._plot_job=self.after(120,self.render_plots)

    def render_plots(self):
        if self._plot_job is not None:
            self.after_cancel(self._plot_job)
            self._plot_job=None
        for child in self.plot_container.winfo_children():
            child.destroy()
        self.images.clear()
        available=self.canvas.winfo_width()-30
        if available < 200:
            available=min(1150,self.winfo_screenwidth()-200)
        for title,source in self.plot_sources:
            ratio=1.0 if self.plot_mode.get()=="original" else min(1.,available/source.width)
            size=(max(1,round(source.width*ratio)),max(1,round(source.height*ratio)))
            rendered=source if size==source.size else source.resize(size,Image.Resampling.LANCZOS)
            photo=ImageTk.PhotoImage(rendered,master=self)
            self.images.append(photo)
            ttk.Label(self.plot_container,text=title,font=self.app_root.pde_fonts['strong']).pack(anchor="w",padx=10,pady=(14,6))
            ttk.Label(self.plot_container,image=photo).pack(anchor="w",padx=10)
        if not self.images:
            ttk.Label(self.plot_container, text="本轮暂无图表").pack(padx=20, pady=20)

    def destroy(self):
        if self._plot_job is not None:
            self.after_cancel(self._plot_job)
            self._plot_job=None
        super().destroy()

    def export_code(self):
        if not self.code_value:
            messagebox.showinfo("导出代码", "本轮没有代码可导出。", parent=self)
            return
        filename = filedialog.asksaveasfilename(parent=self, defaultextension=".py", initialfile="pde_solver.py", filetypes=[("Python", "*.py")])
        if filename:
            Path(filename).write_text(self.code_value, encoding="utf-8")

    def export_project(self):
        from datetime import datetime
        from .exporting import export_solver
        parent = filedialog.askdirectory(parent=self, title="选择导出项目所在目录（将新建子文件夹）")
        if parent:
            try:
                destination = Path(parent)/f"pde_solver_{datetime.now():%Y%m%d_%H%M%S}"
                export_solver(self.items[self.selection.get()], destination)
                messagebox.showinfo("导出完成", f"已导出到：{destination}\n进入该目录运行 python run_solver.py。", parent=self)
            except (ValueError, OSError, SyntaxError) as exc:
                messagebox.showerror("导出失败", str(exc), parent=self)
