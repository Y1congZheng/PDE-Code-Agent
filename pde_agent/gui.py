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
from .heat_preview import HeatPreview, SPACES, TIMES, heat_plan
from .workflow import agent_run, baseline_run, verify_run, replay_example
from .ui import create_root,configure_theme,place_window,change_font,text_options,ScrollableBody,ChoiceBox


class App(ttk.Frame):
    def __init__(self, root):
        configure_theme(root)
        super().__init__(root)
        self.pack(fill="both", expand=True)
        self.root = root
        self.messages = queue.Queue()
        self.output = None
        self.busy = False
        self.actions = []
        self.fonts = root.pde_fonts
        root.title("PDE Code Agent · 数值实验与代码验证")
        place_window(root, width=1210, height=855)
        self.columnconfigure(0,weight=1)
        self.rowconfigure(1,weight=1)
        load_env()
        self.make_header()
        self.scroll_body = ScrollableBody(self)
        self.scroll_body.grid(row=1,column=0,sticky="nsew",padx=(22,5),pady=(8,0))
        self.pages = {k:ttk.Frame(self.scroll_body.inner) for k in self.navigation}
        self.build_heat(self.pages["heat"])
        self.build_editor(self.pages["editor"])
        self.build_history(self.pages["history"])
        self.make_footer()
        self.select_page("heat")
        for var in (*self.fields.values(),self.mode,self.source_kind,self.spatial,self.time_family,
                    self.bdf_order,self.theta,self.startup):
            var.trace_add("write",self.refresh)
        self.refresh()
        self.root.after(100,self.poll)

    def make_header(self):
        navy = "#102A40"
        bar = tk.Frame(self,bg=navy,padx=20)
        bar.grid(row=0,column=0,sticky="ew")
        unit = round(self.root.winfo_fpixels("1i")*.4)
        mark = tk.Canvas(bar,width=unit,height=unit,highlightthickness=0,bg=navy)
        mark.pack(side="left",padx=(0,9),pady=11)
        for i,color in enumerate(("#48D9C3","#94E7E0","#C5DDFF")):
            mark.create_line(*[(a*unit,b*unit+i*unit*.18) for a,b in
                               ((.03,.46),(.23,.46),(.4,-.03),(.63,.58),(.82,.18),(.97,.18))],
                             fill=color,width=2.5,smooth=True)
        tk.Label(bar,text="PDE Code Agent",fg="white",bg=navy,font=self.fonts["strong"]).pack(side="left",padx=(0,22))
        self.navigation={}
        for key,label in (("heat","数值实验"),("editor","AI 编程"),("history","实验记录")):
            holder = tk.Frame(bar,bg=navy)
            holder.pack(side="left",fill="y")
            b=tk.Button(holder,text=label,command=lambda k=key:self.select_page(k),font=self.fonts["strong"],
                        relief="flat",bd=0,padx=17,bg=navy,fg="white",cursor="hand2",
                        activebackground="#203D58",activeforeground="#79F2DB")
            b.pack(fill="both",expand=True)
            self.navigation[key]=b
            tk.Frame(holder,bg=navy,height=3).pack(fill="x")
        for char, delta in (("＋",1),("−",-1)):
            tk.Button(bar,text=char,bg="#213F58",fg="white",relief="flat",bd=0,width=3,
                      font=self.fonts["strong"],command=lambda step=delta:change_font(self.root,step)).pack(side="right",padx=2)
        tk.Label(bar,text="字号",bg=navy,fg="#C7D6E3",font=self.fonts["body"]).pack(side="right",padx=8)

    def select_page(self,key):
        for name,widget in self.navigation.items():
            active=name==key
            widget.configure(bg="#1A3B52" if active else "#102A40", fg="#80EDDB" if active else "#CDDFED")
            widget.master.winfo_children()[1].configure(bg="#56DCC5" if active else "#102A40")
            self.pages[name].pack_forget()
            self.commands[name].pack_forget()
        self.pages[key].pack(fill="both",expand=True)
        self.commands[key].pack(fill="x")
        self.scroll_body.canvas.yview_moveto(0)
        self.page=key
        if key=="history":
            self.refresh_history()

    def card(self,parent,title):
        box = tk.Frame(parent,bg="white",highlightthickness=1,highlightbackground="#D8E3EC",padx=16,pady=13)
        cap = tk.Frame(box,bg="white")
        cap.pack(fill="x",pady=(0,10))
        tk.Frame(cap,bg="#089987",width=4,height=17).pack(side="left",padx=(0,9))
        tk.Label(cap,text=title,bg="white",fg="#12334E",font=self.fonts["strong"]).pack(side="left")
        return box

    def field(self,parent,title,index,columns=2,span=1):
        row,col=divmod(index,columns)
        cell=ttk.Frame(parent,style="Card.TFrame")
        cell.grid(row=row,column=col,columnspan=span,padx=(0,10) if col+span<columns else 0,pady=4,sticky="ew")
        for n in range(columns):
            parent.columnconfigure(n,weight=1,uniform="inputs")
        ttk.Label(cell,text=title,style="Note.Card.TLabel").pack(anchor="w",pady=(0,4))
        return cell

    def button(self,parent,title,callback,primary=False):
        b=ttk.Button(parent,text=title,style="Primary.TButton" if primary else "TButton",command=callback)
        b.pack(side="left",padx=(0,8))
        self.actions.append(b)
        return b

    def build_heat(self,page):
        row=ttk.Frame(page)
        row.pack(fill="x",pady=(5,13))
        ttk.Label(row,text="数值实验",style="Title.TLabel").pack(side="left")
        ttk.Label(row,text="一维热方程    uₜ = α uₓₓ + f",style="Muted.TLabel").pack(side="left",padx=14)
        self.poisson_button=ttk.Button(row,text="二维 Poisson",command=self.open_poisson)
        self.poisson_button.pack(side="right")
        ttk.Button(row,text="空间方法对比",command=self.open_comparison).pack(side="right",padx=8)
        panel=ttk.Frame(page)
        panel.pack(fill="x")
        left,right=ttk.Frame(panel),ttk.Frame(panel)
        def arrange(event=None):
            narrow=(event.width if event else 1000) < self.fonts["body"].measure("一")*48
            if getattr(self,"stacked",None)==narrow:
                return
            self.stacked=narrow
            left.grid(row=0,column=0,sticky="nsew",padx=(0,0 if narrow else 14))
            right.grid(row=int(narrow),column=int(not narrow),sticky="nsew",pady=(12 if narrow else 0,0))
            panel.columnconfigure(0,weight=46,uniform="panels")
            panel.columnconfigure(1,weight=0 if narrow else 54,uniform="panels" if not narrow else "")
        panel.bind("<Configure>",arrange)
        arrange()
        setup=self.card(left,"方程与网格")
        setup.pack(fill="x")
        fields=ttk.Frame(setup,style="Card.TFrame")
        fields.pack(fill="x")
        self.source_kind=tk.StringVar(value="decay")
        ChoiceBox(self.field(fields,"算例",0,3,2),self.source_kind,
                  {"decay":"无源衰减","manufactured":"制造解（含源项）"},width=10).pack(fill="x")
        self.mode=tk.StringVar(value="1")
        ttk.Spinbox(self.field(fields,"初值模态",2,3),from_=1,to=4,textvariable=self.mode,width=4).pack(fill="x")
        self.fields={}
        for i,(key,label,value) in enumerate((("alpha","扩散系数 α","1"),("length","区域长度 L","1"),
                ("final_time","终止时间 T","0.1"),("nx","区间数 nx","32"),("dt","请求步长 Δt","0.001")),3):
            var=self.fields[key]=tk.StringVar(value=value)
            ttk.Entry(self.field(fields,label,i,3,2 if key=="dt" else 1),textvariable=var,width=5).pack(fill="x")
        methods=self.card(left,"离散方法")
        methods.pack(fill="both",expand=True,pady=(12,0))
        grid=ttk.Frame(methods,style="Card.TFrame")
        grid.pack(fill="x")
        self.spatial=tk.StringVar(value="finite-difference")
        self.time_family=tk.StringVar(value="theta")
        ChoiceBox(self.field(grid,"空间离散",0),self.spatial,SPACES,width=12).pack(fill="x")
        ChoiceBox(self.field(grid,"时间积分",1),self.time_family,TIMES,width=12).pack(fill="x")
        self.theta,self.bdf_order,self.startup=[tk.StringVar(value=v) for v in ("0.5","2","auto")]
        self.theta_box=self.field(grid,"θ",2)
        self.theta_entry=ttk.Entry(self.theta_box,textvariable=self.theta,width=6)
        self.theta_entry.pack(fill="x")
        self.order_box=self.field(grid,"阶数",2)
        self.order_combo=ttk.Combobox(self.order_box,textvariable=self.bdf_order,
                                      values=tuple(range(1,7)),state="readonly",width=4)
        self.order_combo.pack(fill="x")
        self.start_box=self.field(grid,"启动方式",3)
        self.startup_combo=ChoiceBox(self.start_box,self.startup,{"auto":"自动选择","backward-euler":"后向 Euler",
                                     "extrapolated-euler":"外推隐式 Euler"},width=10)
        self.startup_combo.pack(fill="x")
        self.shortcut_box=self.field(grid,"快速选择",3)
        fast=ttk.Frame(self.shortcut_box,style="Card.TFrame")
        fast.pack(fill="x")
        for title,value in (("显式","0"),("CN","0.5"),("隐式","1")):
            ttk.Button(fast,text=title,width=4,command=lambda v=value:self.theta.set(v),
                       style="Mini.TButton").pack(side="left",expand=True,fill="x")
        self.pointwise_error=tk.BooleanVar(value=True)
        self.convergence_plot=tk.BooleanVar(value=True)
        plots=ttk.Frame(methods,style="Card.TFrame")
        plots.pack(fill="x",pady=(11,0))
        for name,var in (("点态误差",self.pointwise_error),("收敛曲线",self.convergence_plot)):
            ttk.Checkbutton(plots,text=name,variable=var,style="Card.TCheckbutton").pack(side="left",padx=(0,15))
        preview=self.card(right,"解析解预览")
        preview.pack(fill="both",expand=True)
        self.curve=HeatPreview(preview,self.root)
        self.curve.pack(fill="both",expand=True)
        check=self.card(right,"网格检查")
        check.pack(fill="x",pady=(12,0))
        self.stats=[]
        tiles=ttk.Frame(check,style="Card.TFrame")
        tiles.pack(fill="x")
        for j,title in enumerate(("空间步长 h","实际步长 Δt","时间步数")):
            tile=tk.Frame(tiles,bg="#F2F7FA",pady=6)
            tile.grid(row=0,column=j,sticky="ew",padx=(0,6 if j<2 else 0))
            tiles.columnconfigure(j,weight=1,uniform="values")
            tk.Label(tile,text=title,bg="#F2F7FA",fg="#526980",font=self.fonts["body"]).pack()
            var=tk.StringVar(value="—")
            self.stats.append(var)
            tk.Label(tile,textvariable=var,bg="#F2F7FA",fg="#133B55",font=self.fonts["strong"]).pack()
        self.notice=ttk.Label(check,style="Card.TLabel",wraplength=420)
        self.notice.pack(anchor="w",pady=(8,0))

    def build_editor(self,page):
        title=ttk.Frame(page)
        title.pack(fill="x",pady=(5,12))
        ttk.Label(title,text="AI 编程",style="Title.TLabel").pack(side="left")
        self.selection=tk.StringVar()
        ttk.Label(title,textvariable=self.selection,style="Muted.TLabel").pack(side="left",padx=14)
        ttk.Button(title,text="调整计算参数",command=lambda:self.select_page("heat")).pack(side="right")
        model=self.card(page,"模型与测试")
        model.pack(fill="x")
        grid=ttk.Frame(model,style="Card.TFrame")
        grid.pack(fill="x")
        self.backend=tk.StringVar(value=os.getenv("LLM_BACKEND","deepseek"))
        provider=ChoiceBox(self.field(grid,"模型服务",0),self.backend,
                           {"deepseek":"DeepSeek","code-model":"代码专用模型（兼容 API）"},width=12)
        provider.pack(fill="x")
        self.model=tk.StringVar()
        self.model_combo=ttk.Combobox(self.field(grid,"模型",1),textvariable=self.model,width=14)
        self.model_combo.pack(fill="x")
        provider.bind("<<ComboboxSelected>>",lambda _:self.switch_backend(),add="+")
        self.switch_backend()
        self.auto_repair=tk.BooleanVar(value=True)
        ttk.Checkbutton(model,text="失败后最多修复 1 次",variable=self.auto_repair,
                        style="Card.TCheckbutton").pack(side="left",pady=(8,0))
        evaluation=ttk.Button(model,text="批量评测（最多 8 次）",command=lambda:self.start("evaluation"))
        evaluation.pack(side="right",pady=(8,0))
        self.actions.append(evaluation)
        editor=self.card(page,"任务与方法")
        editor.pack(fill="x",pady=(12,0))
        self.input_card=editor
        self.description=tk.Text(editor,height=2,wrap="word",undo=True,**text_options(self.root))
        self.description.pack(fill="x")
        self.description.insert("1.0","按所选离散方法求解一维热方程，生成 Python 程序并验证误差和收敛性。")
        bar=ttk.Frame(editor,style="Card.TFrame")
        bar.pack(fill="x",pady=9)
        self.preset=tk.StringVar(value="Crank–Nicolson")
        presets=ttk.Combobox(bar,textvariable=self.preset,state="readonly",width=18,
                values=("Crank–Nicolson","TeX示例：CN","FTCS","theta=0.65",
                        *(f"BDF{i}" for i in range(1,7)),*(f"GBDF{i}" for i in range(1,7)),
                        "P1有限元 + CN","正弦谱 + CN","自定义方法模板"))
        presets.pack(side="left",padx=(0,6))
        presets.bind("<<ComboboxSelected>>",lambda _:self.load_preset())
        self.input_format=tk.StringVar(value="auto")
        ChoiceBox(bar,self.input_format,{"auto":"自动识别","plain":"普通文本","tex":"TeX / LaTeX"},width=12).pack(side="left")
        for caption,cmd in (("保存",self.save_method),("导入",self.load_method),("填入当前方法",self.fill_method)):
            ttk.Button(bar,text=caption,command=cmd).pack(side="right",padx=(6,0))
        self.method_text=ScrolledText(editor,height=8,wrap="word",undo=True,**text_options(self.root))
        self.method_text.pack(fill="both",expand=True)
        self.method_text.insert("1.0",(ROOT/"methods"/"crank_nicolson.txt").read_text(encoding="utf-8"))
        self.auto_formula=self.method_text.get("1.0","end-1c")

    def build_history(self,page):
        top=ttk.Frame(page)
        top.pack(fill="x",pady=(5,12))
        ttk.Label(top,text="实验记录",style="Title.TLabel").pack(side="left")
        ttk.Button(top,text="打开其他目录",command=self.load_output).pack(side="right")
        ttk.Button(top,text="刷新",command=self.refresh_history).pack(side="right",padx=8)
        panel=self.card(page,"本地结果")
        panel.pack(fill="x")
        self.records=ttk.Treeview(panel,columns=("date","type","name"),show="headings",height=12,selectmode="browse")
        for key,label,width in (("date","修改时间",180),("type","实验类型",160),("name","目录",410)):
            self.records.heading(key,text=label)
            self.records.column(key,width=width,anchor="w",minwidth=70)
        bar=ttk.Scrollbar(panel,command=self.records.yview)
        self.records.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        self.records.pack(fill="both",expand=True)
        self.empty=ttk.Label(panel,style="Note.Card.TLabel",text="暂无实验记录")
        self.records.bind("<Double-1>",lambda _:self.view_record())
        self.records.bind("<Return>",lambda _:self.view_record())

    def refresh_history(self):
        from datetime import datetime
        self.records.delete(*self.records.get_children())
        for folder in sorted((ROOT/"outputs").glob("*"),reverse=True):
            if not folder.is_dir():
                continue
            try:
                if (folder/"comparison.csv").is_file():
                    kind="空间方法对比"
                elif (folder/"prompt.txt").is_file() and (folder/"solver.py").is_file():
                    kind="二维 Poisson"
                elif (folder/"results.json").is_file() or (folder/"failure.json").is_file():
                    kind="数值验证"
                elif (folder/"attempt-01").is_dir():
                    kind="修复演示" if "repair-demo" in folder.name else "代码生成"
                else:
                    continue
                stamp=datetime.fromtimestamp(folder.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                self.records.insert("","end",iid=folder.name,values=(stamp,kind,folder.name))
            except OSError:
                continue
        for index, item in enumerate(sorted(self.records.get_children(),key=lambda name:self.records.set(name,"date"),reverse=True)):
            self.records.move(item,"",index)
        items=self.records.get_children()
        if items:
            self.empty.place_forget()
            self.records.selection_set(items[0])
        else:
            self.empty.place(relx=.5,rely=.5,anchor="center")

    def view_record(self):
        chosen=self.records.selection()
        if chosen:
            self.output=ROOT/"outputs"/chosen[0]
            self.show_output()
        else:
            self.load_output()

    def make_footer(self):
        footer=ttk.Frame(self,padding=(20,9,20,10))
        footer.grid(row=2,column=0,sticky="ew")
        area=ttk.Frame(footer)
        area.pack(fill="x")
        self.commands={name:ttk.Frame(area) for name in self.navigation}
        heat=self.commands["heat"]
        self.primary=self.button(heat,"运行参考方法",lambda:self.start("baseline"),True)
        self.button(heat,"生成 MATLAB 代码",lambda:self.start("matlab"))
        self.button(heat,"验证本地代码",lambda:self.start("local"))
        editor=self.commands["editor"]
        for title,action in (("AI 生成并验证","verify"),("AI 生成代码","generate"),("AI 生成方法测试","tests")):
            self.button(editor,title,lambda mode=action:self.start(mode),action=="verify")
        self.button(self.commands["history"],"查看选中结果",self.view_record,True)
        self.button(self.commands["history"],"打开结果文件夹",self.open_record)
        demo_button=ttk.Menubutton(heat,text="离线修复演示")
        demo_menu=tk.Menu(demo_button,tearoff=False)
        for key,label in (("Flash-fem_bdf2","P1 有限元 + BDF2 · 递推矩阵"),("Pro-bdf3","BDF3 · 启动与历史项"),
                          ("Flash-bdf3","BDF3 · 下标与主对角线"),("Pro-cn","Crank–Nicolson · 数组越界"),
                          ("Flash-theta020","θ = 0.2 · Flash 报错文本"),("Pro-theta020","θ = 0.2 · Pro 稳定性检查")):
            demo_menu.add_command(label=label,command=lambda case=key:self.start_demo(case))
        demo_button.configure(menu=demo_menu)
        demo_button.pack(side="right")
        self.actions.append(demo_button)
        self.status=tk.StringVar(value="就绪")
        row=ttk.Frame(footer)
        row.pack(fill="x",pady=(6,0))
        self.log_button=ttk.Button(row,text="运行日志 ▸",style="Mini.TButton",command=self.toggle_log)
        self.log_button.pack(side="right")
        ttk.Button(row,text="查看本次结果",style="Mini.TButton",command=self.show_output).pack(side="right",padx=6)
        ttk.Label(row,textvariable=self.status,style="Muted.TLabel",wraplength=540).pack(side="left")
        self.progress=ttk.Progressbar(row,mode="indeterminate",length=130)
        self.log=ScrolledText(footer,height=2,state="disabled",wrap="word",**text_options(self.root))

    def open_record(self):
        chosen=self.records.selection()
        if chosen:
            self.output=ROOT/"outputs"/chosen[0]
            self.open_output()

    def open_comparison(self,folder=None):
        from .spatial_window import ComparisonWindow
        return ComparisonWindow(self.root,folder=folder)

    def fill_method(self):
        try:
            spec=heat_plan(self)[3]
        except ValueError as exc:
            messagebox.showerror("方法参数",str(exc),parent=self.root)
            return
        self.set_method_text(spec.prompt_instruction())
        self.auto_formula=self.method_text.get("1.0","end-1c")
        self.preset.set("当前数值设置")

    def refresh(self,*_):
        family=self.time_family.get()
        for widget,visible in ((self.order_box,family!="theta"),(self.theta_box,family=="theta"),
                               (self.start_box,family=="BDF"),(self.shortcut_box,family=="theta")):
            if visible:
                widget.grid()
            else:
                widget.grid_remove()
        self.update_method_controls()
        self.selection.set(SPACES[self.spatial.get()]+"   /   "+
                           ("θ = "+self.theta.get() if family=="theta" else family+self.bdf_order.get()))
        try:
            p,nx,dt,spec,nt=heat_plan(self)
        except ValueError as exc:
            self.notice.configure(text=str(exc),foreground="#B33C20")
            self.curve.problem=None
            for var in self.stats:
                var.set("—")
        else:
            self.curve.problem=p
            for var,value in zip(self.stats,(f"{p.length/nx:.6g}",f"{p.final_time/nt:.6g}",str(nt))):
                var.set(value)
            self.notice.configure(text="✓  网格与时间步检查通过",foreground="#087E78")
            if self.method_text.get("1.0","end-1c")==self.auto_formula and self.auto_formula!=spec.prompt_instruction():
                self.set_method_text(spec.prompt_instruction())
                self.auto_formula=self.method_text.get("1.0","end-1c")
                self.preset.set("当前数值设置")
        self.curve.draw()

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
                self.auto_formula=None
                self.method_text.delete("1.0", "end")
                self.method_text.insert("1.0", content)
                self.input_format.set("tex" if Path(path).suffix.lower()==".tex" else "auto")
            except (OSError, UnicodeError) as exc:
                messagebox.showerror("读取失败", str(exc))

    def focus_method_editor(self):
        self.select_page("editor")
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
            if action!="evaluation":
                problem,nx,dt,spec,nt=heat_plan(self,allow_custom=action in ("generate","verify","local"))
            model = self.model.get()
            description = self.description.get("1.0", "end").strip()
            method_text = self.method_text.get("1.0", "end-1c")
            input_format=self.input_format.get()
            plot_options={'pointwise_error':self.pointwise_error.get(),'convergence':self.convergence_plot.get()}
            repairs = 1 if self.auto_repair.get() else 0
            client = None if action in ("baseline", "local", "matlab") else DeepSeekClient(model=model or None,backend=self.backend.get())
            if action == "matlab":
                from .matlab import heat_matlab
                from .matlab_ui import preview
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
                    path, result = baseline_run(problem, nx=nx, dt=dt,method_spec=spec,plot_options=plot_options)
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
                        if self.page=="history":
                            self.refresh_history()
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
            if (self.output/"comparison.csv").is_file():
                return self.open_comparison(self.output)
            if (self.output/"prompt.txt").is_file():
                import json
                summary = self.output/"summary.json"
                data = json.loads(summary.read_text(encoding="utf-8")) if summary.is_file() else {}
                if isinstance(data, dict) and data.get("kind") == "poisson2d":
                    self.open_poisson(self.output)
                    return
            ResultViewer(self.root, self.output)
        except (OSError, ValueError, KeyError, TypeError, tk.TclError) as exc:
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
        self._apply_preset()
        if name not in ("TeX示例：CN","自定义方法模板"):
            self.auto_formula=self.method_text.get("1.0","end-1c")

    def _apply_preset(self):
        name = self.preset.get()
        self.auto_formula=None
        if name=="TeX示例：CN":
            self.time_family.set("theta")
            self.theta.set("0.5")
            self.spatial.set("finite-difference")
            self.set_method_text((ROOT/"methods"/"crank_nicolson.tex").read_text(encoding="utf-8"))
            self.input_format.set("tex")
            return
        if name.startswith("GBDF"):
            self.time_family.set("GBDF")
            self.bdf_order.set(name[4:])
            self.spatial.set("finite-difference")
            self.set_method_text((ROOT/"methods"/(name.lower()+".txt")).read_text(encoding="utf-8"))
            return
        if name.startswith("BDF"):
            self.time_family.set("BDF")
            self.bdf_order.set(name[3:])
            self.startup.set("auto")
            self.spatial.set("finite-difference")
            self.set_method_text((ROOT/"methods"/("bdf"+name[3:]+".txt")).read_text(encoding="utf-8"))
            return
        if name in ("P1有限元 + CN","正弦谱 + CN"):
            spatial = "fem-p1" if name == "P1有限元 + CN" else "sine-galerkin"
            self.time_family.set("theta")
            self.theta.set("0.5")
            self.spatial.set(spatial)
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

def launch():
    root = create_root()
    App(root)
    root.mainloop()
