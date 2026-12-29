"""Local Tkinter interface. No web hosting or extra GUI dependencies required."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from .model import make_client as DeepSeekClient, ROOT,load_env
from .problem import HeatProblem, validate_discretization
from .workflow import agent_run, baseline_run, verify_run, replay_example
from .fidelity import ThetaSpec
from .methods import BDFSpec, GalerkinSpec, make_spec
from .ui import create_root,configure_theme,place_window,font_controls,text_options,ScrollableBody,ChoiceBox


class App(ttk.Frame):
    def __init__(self, root):
        configure_theme(root)
        super().__init__(root, padding=(20,16))
        self.pack(fill="both", expand=True)
        self.root = root
        self.messages = queue.Queue()
        self.output = None
        self.busy = False
        root.title("PDE Code Agent · 数值代码生成与验证")
        place_window(root)
        self.columnconfigure(0,weight=1)
        self.rowconfigure(1,weight=1)
        header=ttk.Frame(self)
        header.grid(row=0,column=0,sticky="ew",pady=(0,12))
        title_row=ttk.Frame(header)
        title_row.pack(fill="x")
        ttk.Label(title_row,text="PDE Code Agent",style="Title.TLabel").pack(side="left")
        font_controls(title_row,root).pack(side="right")
        ttk.Button(title_row,text="编辑方法 ↓",command=self.focus_method_editor).pack(side="right",padx=18)
        self.scroll_body=ScrollableBody(self)
        self.scroll_body.grid(row=1,column=0,sticky="nsew")
        body=self.scroll_body.inner
        footer=ttk.Frame(self,padding=(0,10,0,0))
        footer.grid(row=2,column=0,sticky="ew")
        settings = ttk.LabelFrame(body,text="方程与网格",padding=12)
        settings.pack(fill="x",pady=(0,12))
        self.fields = {}
        for index, (name, label, value) in enumerate((("alpha", "扩散系数 α", "1"), ("length", "区域长度 L", "1"),
                            ("final_time", "终止时间 T", "0.1"), ("nx", "空间区间数 nx", "32"), ("dt", "请求时间步长", "0.001"))):
            cell = ttk.Frame(settings)
            cell.grid(row=0, column=index, sticky="ew", padx=(0, 12))
            settings.columnconfigure(index, weight=1)
            ttk.Label(cell, text=label).pack(anchor="w")
            variable = tk.StringVar(value=value)
            self.fields[name] = variable
            ttk.Entry(cell, textvariable=variable, width=13).pack(fill="x", pady=4)
        load_env()
        model_card=ttk.LabelFrame(body,text="AI 模型与参考方法",padding=12)
        model_card.pack(fill='x',pady=(0,12))
        provider_row=ttk.Frame(model_card); provider_row.pack(fill='x',pady=(0,6))
        ttk.Label(provider_row,text='模型服务').pack(side='left')
        self.backend=tk.StringVar(value=os.getenv('LLM_BACKEND','deepseek'))
        provider=ChoiceBox(provider_row,self.backend,{'deepseek':'DeepSeek','code-model':'代码专用模型（兼容API）'},width=27)
        provider.pack(side='left',padx=8)
        bar=ttk.Frame(model_card); bar.pack(fill='x')
        ttk.Label(bar, text="模型").pack(side="left")
        self.model = tk.StringVar(value=os.getenv('CODE_LLM_MODEL','') if self.backend.get()=='code-model' else os.getenv('DEEPSEEK_MODEL','deepseek-flash'))
        self.model_combo=ttk.Combobox(bar,textvariable=self.model,width=23)
        self.model_combo.pack(side='left',padx=(8,20))
        provider.bind('<<ComboboxSelected>>',lambda _: self.switch_backend(),add='+')
        self.switch_backend()
        ttk.Label(bar, text="参考方法").pack(side="left")
        self.method = tk.StringVar(value="crank-nicolson")
        baseline_combo = ChoiceBox(bar,self.method,{'crank-nicolson':'Crank–Nicolson','backward-euler':'后向 Euler','ftcs':'FTCS',**{f'bdf{k}':f'BDF{k}' for k in range(1,7)},**{f'gbdf{k}':f'GBDF{k}' for k in range(3,7)},'fem-p1':'P1 Galerkin 有限元','sine-galerkin':'正弦谱 Galerkin'},width=22)
        baseline_combo.pack(side="left", padx=8)
        baseline_combo.bind("<<ComboboxSelected>>",lambda _: self.load_baseline_selection(),add='+')
        self.auto_repair = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="失败后最多修复 1 次", variable=self.auto_repair).pack(side="left", padx=10)
        eval_button = ttk.Button(bar, text="批量评测（最多8次）", command=lambda: self.start("evaluation"))
        eval_button.pack(side="right")
        specs=ttk.LabelFrame(body,text="数值方法",padding=12)
        specs.pack(fill="x",pady=(0,12))
        spec_bar = ttk.Frame(specs)
        spec_bar.pack(fill="x", pady=4)
        ttk.Label(spec_bar, text="时间积分").pack(side="left")
        self.time_family = tk.StringVar(value="theta")
        ChoiceBox(spec_bar,self.time_family,{'theta':'θ 格式','BDF':'BDF 多步法','GBDF':'GBDF 时间边值法'},width=17).pack(side="left",padx=8)
        ttk.Label(spec_bar,text="θ").pack(side="left")
        self.theta = tk.StringVar(value="0.5")
        self.theta_entry=ttk.Entry(spec_bar, textvariable=self.theta, width=6)
        self.theta_entry.pack(side="left", padx=8)
        ttk.Label(spec_bar,text="BDF/GBDF阶数").pack(side="left",padx=(12,0))
        self.bdf_order = tk.StringVar(value="2")
        self.order_combo=ttk.Combobox(spec_bar,textvariable=self.bdf_order,values=tuple(str(k) for k in range(1,7)),state="readonly",width=4)
        self.order_combo.pack(side="left",padx=8)
        ttk.Label(spec_bar,text="BDF启动").pack(side="left")
        self.startup = tk.StringVar(value="auto")
        self.startup_combo=ChoiceBox(spec_bar,self.startup,{'auto':'自动选择','backward-euler':'后向 Euler','extrapolated-euler':'外推隐式 Euler'},width=17)
        self.startup_combo.pack(side="left",padx=8)
        self.time_family.trace_add('write',lambda *_: self.update_method_controls())
        self.update_method_controls()
        spatial_bar = ttk.Frame(specs)
        spatial_bar.pack(fill="x",pady=4)
        ttk.Label(spatial_bar,text="空间离散").pack(side="left")
        self.spatial = tk.StringVar(value="finite-difference")
        ChoiceBox(spatial_bar,self.spatial,{'finite-difference':'有限差分','fem-p1':'P1 Galerkin 有限元','sine-galerkin':'正弦谱 Galerkin'},width=24).pack(side="left",padx=8)
        ttk.Button(spatial_bar, text="生成 MATLAB 代码", command=lambda: self.start("matlab")).pack(side="left", padx=12)
        case_bar = ttk.Frame(specs)
        case_bar.pack(fill="x", pady=4)
        ttk.Label(case_bar, text="初值模态 mode").pack(side="left")
        self.mode = tk.StringVar(value="1")
        ttk.Spinbox(case_bar, from_=1, to=4, textvariable=self.mode, width=5).pack(side="left", padx=8)
        ttk.Label(case_bar, text="算例").pack(side="left", padx=(12, 0))
        self.source_kind = tk.StringVar(value="decay")
        ChoiceBox(case_bar,self.source_kind,{'decay':'无源衰减','manufactured':'制造解（含源项）'},width=24).pack(side="left",padx=8)
        input_card=ttk.LabelFrame(body,text="任务与方法说明",padding=12)
        self.input_card=input_card
        input_card.pack(fill="both",expand=True)
        ttk.Label(input_card, text="求解任务").pack(anchor="w", pady=(0,6))
        self.description = tk.Text(input_card, height=2,wrap="word",undo=True,**text_options(root))
        self.description.pack(fill="x")
        self.description.insert("1.0", "请按下面的方法说明求解一维热方程，生成完整 Python 代码，并检查误差、空间与时间收敛阶。")
        methods_header = ttk.Frame(input_card)
        methods_header.pack(fill="x", pady=(10, 4))
        ttk.Label(methods_header, text="方法公式与步骤").pack(side="left")
        ttk.Button(methods_header, text="导入方法文件", command=self.load_method).pack(side="right")
        ttk.Button(methods_header, text="保存方法说明", command=self.save_method).pack(side="right", padx=8)
        self.preset = tk.StringVar(value="Crank–Nicolson")
        presets = ttk.Combobox(methods_header, textvariable=self.preset,
                              values=("Crank–Nicolson", "TeX示例：CN", "FTCS", "theta=0.65", "BDF1", "BDF2", "BDF3", "BDF4", "BDF5", "BDF6", "GBDF3", "GBDF4", "GBDF5", "GBDF6", "P1有限元 + CN", "正弦谱 + CN", "自定义方法模板"), state="readonly", width=20)
        presets.pack(side="right", padx=8)
        ttk.Label(methods_header,text="方法示例").pack(side="right")
        presets.bind("<<ComboboxSelected>>", lambda _: self.load_preset())
        format_bar=ttk.Frame(input_card)
        format_bar.pack(fill="x",pady=(2,6))
        ttk.Label(format_bar,text="说明格式").pack(side="left")
        self.input_format=tk.StringVar(value="auto")
        ChoiceBox(format_bar,self.input_format,{'auto':'自动识别','plain':'普通文本','tex':'TeX / LaTeX'},width=16).pack(side="left",padx=8)
        self.method_text = ScrolledText(input_card,height=8,wrap="word",undo=True,**text_options(root))
        self.method_text.pack(fill="both", expand=True)
        self.method_text.insert("1.0", (ROOT / "methods" / "crank_nicolson.txt").read_text(encoding="utf-8"))
        plot_bar=ttk.Frame(input_card)
        plot_bar.pack(fill="x",pady=(10,0))
        ttk.Label(plot_bar,text="绘图选项").pack(side="left",padx=(0,8))
        self.pointwise_error=tk.BooleanVar(value=True)
        self.convergence_plot=tk.BooleanVar(value=True)
        ttk.Checkbutton(plot_bar,text="终止时刻点态误差",variable=self.pointwise_error).pack(side="left",padx=6)
        ttk.Checkbutton(plot_bar,text="L² / L∞ 收敛曲线",variable=self.convergence_plot).pack(side="left",padx=6)
        buttons = ttk.Frame(footer)
        buttons.pack(fill="x", pady=(0,8))
        self.actions = [eval_button]
        self.poisson_button = ttk.Button(title_row, text="二维 Poisson", command=self.open_poisson)
        self.poisson_button.pack(side="left", padx=18)
        local_button = ttk.Button(title_row, text="验证本地代码", command=lambda: self.start("local"))
        local_button.pack(side="right")
        self.actions.append(local_button)
        demo_button = ttk.Menubutton(provider_row, text="离线修复演示")
        demo_menu = tk.Menu(demo_button, tearoff=False)
        for key, label in (("Flash-fem_bdf2", "P1 有限元 + BDF2 · 递推矩阵"),
                           ("Pro-bdf3", "BDF3 · 启动与历史项"),
                           ("Flash-bdf3", "BDF3 · 下标与主对角线"),
                           ("Pro-cn", "Crank–Nicolson · 数组越界"),
                           ("Flash-theta020", "θ = 0.2 · Flash 报错文本"),
                           ("Pro-theta020", "θ = 0.2 · Pro 稳定性检查")):
            demo_menu.add_command(label=label, command=lambda case=key: self.start_demo(case))
        demo_button.configure(menu=demo_menu)
        demo_button.pack(side="right")
        self.actions.append(demo_button)
        for title, action in (("运行参考方法", "baseline"), ("AI 生成代码", "generate"), ("AI 生成并验证", "verify"), ("AI 生成方法测试", "tests")):
            button = ttk.Button(buttons, text=title, style="Primary.TButton" if action=="verify" else "TButton",command=lambda mode=action: self.start(mode))
            button.pack(side="left", padx=(0, 10))
            self.actions.append(button)
        ttk.Button(buttons, text="打开结果文件夹", command=self.open_output).pack(side="right")
        ttk.Button(buttons, text="查看本次结果", command=self.show_output).pack(side="right", padx=8)
        ttk.Button(buttons, text="浏览历史结果", command=self.load_output).pack(side="right")
        self.status = tk.StringVar(value="就绪")
        status_row=ttk.Frame(footer)
        status_row.pack(fill='x')
        self.log_button=ttk.Button(status_row,text='运行日志 ▸',command=self.toggle_log)
        self.log_button.pack(side='right')
        ttk.Label(status_row, textvariable=self.status, wraplength=1000).pack(side='left')
        self.progress=ttk.Progressbar(status_row,mode="indeterminate",length=160)
        self.log = ScrolledText(footer,height=2,state="disabled",wrap="word",**text_options(root))
        self.root.after(100, self.poll)

    def toggle_log(self):
        if self.log.frame.winfo_manager():
            self.log.pack_forget()
            self.log_button.configure(text='运行日志 ▸')
        else:
            self.log.pack(fill='x',pady=(8,0))
            self.log_button.configure(text='运行日志 ▾')

    def update_method_controls(self):
        family=self.time_family.get()
        self.theta_entry.configure(state='normal' if family=='theta' else 'disabled')
        self.order_combo.configure(state='readonly' if family in ('BDF','GBDF') else 'disabled')
        self.startup_combo.configure(state='readonly' if family=='BDF' else 'disabled')

    def switch_backend(self):
        if self.backend.get()=='code-model':
            name=os.getenv('CODE_LLM_MODEL','')
            self.model_combo.configure(values=(name,) if name else ())
            self.model.set(name)
        else:
            self.model_combo.configure(values=('deepseek-flash','deepseek-v4-pro','deepseek-v4-flash'))
            self.model.set(os.getenv('DEEPSEEK_MODEL','deepseek-flash'))

    def load_method(self):
        path = filedialog.askopenfilename(initialdir=ROOT / "methods", filetypes=[("方法说明", "*.txt *.md *.tex"), ("TeX / LaTeX", "*.tex"), ("所有文件", "*.*")])
        if path:
            try:
                content = Path(path).read_text(encoding="utf-8-sig")
                self.method_text.delete("1.0", "end")
                self.method_text.insert("1.0", content)
                self.input_format.set("tex" if Path(path).suffix.lower()==".tex" else "auto")
            except (OSError, UnicodeError) as exc:
                messagebox.showerror("读取失败", str(exc))

    def focus_method_editor(self):
        self.update_idletasks()
        height=max(1,self.scroll_body.inner.winfo_height())
        self.scroll_body.canvas.yview_moveto(self.input_card.winfo_y()/height)
        self.method_text.focus_set()

    def open_poisson(self, folder=None):
        from .poisson_ui import PoissonWindow
        return PoissonWindow(self.root, folder)

    def start_demo(self, case):
        if self.busy:
            return
        plots = {"pointwise_error":self.pointwise_error.get(), "convergence":self.convergence_plot.get()}

        def work():
            try:
                folder, summary = replay_example(case, plot_options=plots,
                                    log=lambda message: self.messages.put(("log", message)))
                text = "离线演示完成，修订版" + ("通过" if summary["corrected"]["passed"] else "未通过")
                self.messages.put(("done", (folder, text)))
            except Exception as exc:
                self.messages.put(("error", str(exc)))
        self.run_background(work)

    def run_background(self, work):
        self.busy = True
        for button in self.actions:
            button.configure(state="disabled")
        self.status.set("正在运行，请稍候……")
        self.progress.pack(side='right',padx=12)
        self.progress.start(12)
        threading.Thread(target=work, daemon=True).start()

    def start(self, action):
        if self.busy:
            return
        try:
            params = {key: variable.get() for key, variable in self.fields.items()}
            problem = HeatProblem(float(params["alpha"]), float(params["length"]), float(params["final_time"]),
                                  mode=int(self.mode.get()), source_kind=self.source_kind.get())
            nx, dt = int(params["nx"]), float(params["dt"])
            if action != "evaluation":
                validate_discretization(problem, nx, dt)
            model, method = self.model.get(), self.method.get()
            description = self.description.get("1.0", "end").strip()
            method_text = self.method_text.get("1.0", "end-1c")
            input_format=self.input_format.get()
            plot_options={'pointwise_error':self.pointwise_error.get(),'convergence':self.convergence_plot.get()}
            repairs = 1 if self.auto_repair.get() else 0
            client = None if action in ("baseline", "local", "matlab") else DeepSeekClient(model=model or None,backend=self.backend.get())
            bdf_order = int(self.bdf_order.get()) if self.time_family.get() == "BDF" else None
            theta = float(self.theta.get()) if self.time_family.get() == "theta" and self.theta.get().strip() else None
            startup = None if self.startup.get() == "auto" or bdf_order is None else self.startup.get()
            gbdf_order = int(self.bdf_order.get()) if self.time_family.get() == "GBDF" else None
            spec = make_spec(theta,bdf_order,startup,self.spatial.get(),gbdf_order=gbdf_order)
            if action == "matlab":
                from .matlab import heat_matlab
                from .matlab_ui import preview
                if self.time_family.get() == "theta" and theta is None:
                    raise ValueError("请指定 θ。MATLAB 生成使用选定的内置方法和参数。")
                source = heat_matlab(problem, nx, dt, spec, plots=self.pointwise_error.get())
                return preview(self.root, source, "heat_"+self.spatial.get().replace("-", "_")+".m")
            if action == "local":
                path = filedialog.askopenfilename(title="选择要运行的可信 Python 求解器", initialdir=ROOT/"outputs",
                                                   filetypes=[("Python 求解器", "*.py")])
                if not path:
                    return
                local_code = Path(path).read_text(encoding="utf-8-sig")
        except (ValueError, OSError) as exc:
            messagebox.showerror("配置检查", str(exc))
            return
        def work():
            try:
                if action == "local":
                    path, result = verify_run(local_code, problem, nx, dt, method_spec=spec, plot_options=plot_options)
                    text = "本地验证通过" if result["passed"] else result["diagnosis"]
                elif action == "evaluation":
                    from .evaluation import run_evaluation
                    path, result = run_evaluation(model=model, max_calls=8, client=client,
                                 log=lambda message: self.messages.put(("log", message)))
                    text = "批量评测完成：" + str(result["metrics"])
                elif action=='tests':
                    from .generated_tests import generate_test_run
                    path,result=generate_test_run(client,spec,method_text)
                    text=f"模型设计 {result['accepted_cases']} 例，规则补充 {result['supplement_count']} 例，"+('参考程序通过' if result['passed'] else '参考程序未通过')
                elif action == "baseline":
                    path, result = baseline_run(problem, method, nx, dt,method_spec=spec,plot_options=plot_options)
                    text = "离线基线完成（未调用大模型）：" + ("检查通过" if result["passed"] else "存在未通过检查")
                else:
                    path, result = agent_run(client, problem, description, method_text, nx, dt,
                           repairs, action == "verify", log=lambda message: self.messages.put(("log", message)),
                           method_spec=spec,input_format=input_format,plot_options=plot_options)
                    text = "模型实验完成：" + result["status"]
                self.messages.put(("done", (path, text)))
            except Exception as exc:
                self.messages.put(("error", str(exc)))
        self.run_background(work)

    def poll(self):
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                if kind == "log":
                    self.append_log(payload)
                else:
                    self.busy = False
                    self.progress.stop()
                    self.progress.pack_forget()
                    for button in self.actions:
                        button.configure(state="normal")
                    if kind == "done":
                        self.output, text = payload
                        self.status.set(text)
                        self.append_log(text + "\n结果目录：" + str(self.output))
                        self.show_output()
                    else:
                        self.status.set("本次运行失败，详情见下方。")
                        self.append_log(payload)
                        if not self.log.frame.winfo_manager():
                            self.toggle_log()
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def open_output(self):
        if not self.output:
            messagebox.showinfo("结果目录", "请先运行一个实验。")
        elif os.name == "nt":
            os.startfile(str(self.output))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(self.output)])

    def show_output(self):
        if not self.output:
            messagebox.showinfo("查看结果", "请先运行实验或载入旧结果。")
            return
        from .viewer import ResultViewer
        try:
            if (self.output/"prompt.txt").is_file():
                import json
                summary = self.output/"summary.json"
                data = json.loads(summary.read_text(encoding="utf-8")) if summary.is_file() else {}
                if isinstance(data, dict) and data.get("kind") == "poisson2d":
                    self.open_poisson(self.output)
                    return
            ResultViewer(self.root, self.output)
        except (OSError, ValueError, tk.TclError) as exc:
            messagebox.showerror("载入结果失败", str(exc))

    def load_output(self):
        folder = filedialog.askdirectory(initialdir=ROOT/"outputs", title="选择一次实验的结果目录")
        if folder:
            self.output = Path(folder)
            self.show_output()

    def save_method(self):
        suffix=".tex" if self.input_format.get()=="tex" else ".txt"
        filename = filedialog.asksaveasfilename(initialdir=ROOT/"methods", initialfile="my_method"+suffix, defaultextension=suffix, filetypes=[("TeX / LaTeX", "*.tex"), ("文本说明", "*.txt"), ("Markdown", "*.md")])
        if filename:
            Path(filename).write_text(self.method_text.get("1.0", "end-1c"), encoding="utf-8")

    def load_preset(self):
        name = self.preset.get()
        if name=="TeX示例：CN":
            self.time_family.set("theta")
            self.theta.set("0.5")
            self.spatial.set("finite-difference")
            self.method.set("crank-nicolson")
            self.set_method_text((ROOT/"methods"/"crank_nicolson.tex").read_text(encoding="utf-8"))
            self.input_format.set("tex")
            return
        if name.startswith("GBDF"):
            self.time_family.set("GBDF")
            self.bdf_order.set(name[4:])
            self.spatial.set("finite-difference")
            self.method.set(name.lower())
            self.set_method_text((ROOT/"methods"/(name.lower()+".txt")).read_text(encoding="utf-8"))
            return
        if name.startswith("BDF"):
            self.time_family.set("BDF")
            self.bdf_order.set(name[3:])
            self.startup.set("auto")
            self.spatial.set("finite-difference")
            self.method.set("bdf"+name[3:])
            self.set_method_text((ROOT/"methods"/("bdf"+name[3:]+".txt")).read_text(encoding="utf-8"))
            return
        if name in ("P1有限元 + CN","正弦谱 + CN"):
            spatial = "fem-p1" if name == "P1有限元 + CN" else "sine-galerkin"
            self.time_family.set("theta")
            self.theta.set("0.5")
            self.spatial.set(spatial)
            self.method.set(spatial)
            self.set_method_text((ROOT/"methods"/(spatial+".txt")).read_text(encoding="utf-8"))
            return
        presets = {"Crank–Nicolson": ("crank_nicolson.txt", "0.5", "0.001"),
                   "FTCS": ("ftcs.txt", "0", "0.0002"),
                   "theta=0.65": ("user_theta_example.txt", "0.65", "0.001"),
                   "自定义方法模板": ("my_method_template.txt", "", None)}
        filename, theta, dt = presets[self.preset.get()]
        self.time_family.set("theta")
        self.spatial.set("finite-difference")
        self.set_method_text((ROOT/"methods"/filename).read_text(encoding="utf-8"))
        self.theta.set(theta)
        if dt:
            self.fields["dt"].set(dt)

    def set_method_text(self,text):
        self.input_format.set("auto")
        self.method_text.delete("1.0","end")
        self.method_text.insert("1.0",text)

    def load_baseline_selection(self):
        method = self.method.get()
        mapping = {"crank-nicolson":"Crank–Nicolson","ftcs":"FTCS","fem-p1":"P1有限元 + CN","sine-galerkin":"正弦谱 + CN"}
        if method.startswith(("bdf","gbdf")):
            self.preset.set(method.upper())
            self.load_preset()
        elif method in mapping:
            self.preset.set(mapping[method])
            self.load_preset()
        else:
            self.time_family.set("theta")
            self.theta.set("1")
            self.spatial.set("finite-difference")
            self.set_method_text("后向Euler时间积分，二阶三点中心空间差分。"+ThetaSpec(1).prompt_instruction())


def launch():
    root = create_root()
    App(root)
    root.mainloop()
