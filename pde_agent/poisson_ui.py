"""Offline Poisson workspace. Opening an old result never executes its code."""
import json
from pathlib import Path
import queue
import re
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from PIL import Image, ImageTk

from .model import ROOT
from .poisson import CASES, SPACES, PoissonProblem, poisson_run, prompt
from .poisson_report import COLUMNS, cells, check_lines
from .ui import ChoiceBox, place_window, text_options


def pasted_source(text):
    """Accept raw source or one fenced Python reply, never splice code blocks."""
    text = text.strip()
    if not text:
        raise ValueError("请先粘贴求解代码。")
    if "```" in text:
        blocks = re.findall(r"^```(?:python|py)?[ \t]*\r?\n(.*?)^```[ \t]*\r?$", text, re.M | re.S | re.I)
        if len(blocks) != 1 or text.count("```") != 2 or not blocks[0].strip():
            raise ValueError("请只保留一个完整的 Python 代码块。")
        text = blocks[0]
    return text.rstrip()+"\n"


class PoissonWindow(tk.Toplevel):
    def __init__(self, parent, folder=None):
        super().__init__(parent)
        self.title("PDE Code Agent · 二维 Poisson 方程")
        place_window(self, width=1110, height=770, min_width=850, min_height=610)
        self.folder = None
        self.messages = queue.Queue()
        self.busy = False
        self.photo = None
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text="二维 Poisson 方程", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="空间离散").pack(side="left", padx=(20, 6))
        self.spatial = tk.StringVar(self, value="finite-difference")
        self.spaces = ChoiceBox(top, self.spatial, SPACES, width=17)
        self.spaces.pack(side="left")
        matlab = ttk.Button(top, text="生成 MATLAB 代码", command=self.matlab)
        matlab.pack(side="left", padx=10)
        form = ttk.Frame(frame, padding=(0, 12))
        form.pack(fill="x")
        self.case = tk.StringVar(self, value="mixed")
        cases = ChoiceBox(form, self.case, CASES, width=21)
        cases.pack(side="left")
        self.fields = {}
        compare = ttk.Button(form, text="空间方法对比", command=self.compare)
        compare.pack(side="right")
        self.inputs = [matlab, compare]
        for key, title, value in (("lx","长度 Lx","1.5"), ("ly","宽度 Ly","1"),
                                  ("nx","区间 nx","12"), ("ny","区间 ny","16")):
            var = tk.StringVar(self, value=value)
            self.fields[key] = var
            ttk.Label(form, text=title).pack(side="left", padx=(14, 5))
            entry = ttk.Entry(form, width=6, textvariable=var)
            entry.pack(side="left")
            self.inputs.append(entry)
        self.cases = cases
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        self.actions = []
        for label, command in (("运行参考方法", self.run), ("验证本地文件", self.choose_file),
                               ("粘贴代码", self.paste_dialog),
                               ("复制生成提示", self.copy_prompt), ("浏览历史结果", self.browse)):
            button = ttk.Button(buttons, text=label, command=command,
                                style="Primary.TButton" if not self.actions else "TButton")
            button.pack(side="left", padx=(0, 8))
            self.actions.append(button)
        self.export = ttk.Button(buttons, text="导出 HTML 报告", state="disabled", command=self.export_report)
        self.export.pack(side="right")
        self.status = tk.StringVar(self, value="就绪")
        ttk.Label(frame, textvariable=self.status, wraplength=860).pack(anchor="w", pady=8)
        self.tabs = ttk.Notebook(frame)
        self.tabs.pack(fill="both", expand=True)
        results = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(results, text="误差与收敛")
        self.table = ttk.Treeview(results, columns=[k for k, _ in COLUMNS], height=3, show="headings")
        for key, label in COLUMNS:
            self.table.heading(key, text=label)
            self.table.column(key, anchor="center", width=65 if key in ("nx","ny") else 125, minwidth=48)
        self.table.pack(fill="x")
        self.plot = ttk.Label(results, anchor="center")
        self.plot.pack(fill="both", expand=True, pady=(8,0))
        self.plot.bind("<Configure>", self.defer_redraw)
        self.panes = {}
        for label in ("检查与诊断", "求解代码", "生成与修复提示"):
            widget = ScrolledText(self.tabs, state="disabled", wrap="word", **text_options(parent, code=label=="求解代码"))
            self.tabs.add(widget.frame, text=label)
            self.panes[label] = widget
        self.copy_feedback = ttk.Button(top, text="复制修复提示", state="disabled", command=self.copy_repair)
        self.copy_feedback.pack(side="right")
        if folder:
            self.load(folder)

    def parameters(self):
        return PoissonProblem(float(self.fields["lx"].get()), float(self.fields["ly"].get()),
                              int(self.fields["nx"].get()), int(self.fields["ny"].get()), self.case.get(), self.spatial.get())

    def compare(self):
        from .spatial_window import ComparisonWindow
        try:
            return ComparisonWindow(self.master, self.parameters())
        except ValueError as exc:
            messagebox.showerror("参数检查", str(exc), parent=self)

    def matlab(self):
        from .matlab import poisson_matlab
        from .matlab_ui import preview
        try:
            problem = self.parameters()
            source = poisson_matlab(problem)
        except ValueError as exc:
            messagebox.showerror("参数检查", str(exc), parent=self)
            return
        return preview(self.master, source, "poisson_"+problem.spatial.replace("-", "_")+".m")

    def copy_prompt(self):
        try:
            text = prompt(self.parameters())
        except ValueError as exc:
            messagebox.showerror("参数检查", str(exc), parent=self)
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set("已复制生成提示")

    def copy_repair(self):
        self.clipboard_clear()
        self.clipboard_append(self.panes["生成与修复提示"].get("1.0", "end-1c"))
        self.status.set("已复制修复提示，求解代码可在相应标签中查看")

    def paste_dialog(self):
        dialog = tk.Toplevel(self)
        dialog.title("粘贴 Python 求解器")
        dialog.transient(self)
        place_window(dialog, width=770, height=540, min_width=550, min_height=350)
        dialog.grab_set()
        box = ScrolledText(dialog, wrap="none", undo=True, **text_options(self.master, code=True))
        def submit():
            try:
                code = pasted_source(box.get("1.0", "end-1c"))
            except ValueError as exc:
                messagebox.showerror("代码检查", str(exc), parent=dialog)
                return
            dialog.destroy()
            self.run(code)
        ttk.Button(dialog, text="运行并验证可信代码", command=submit,
                   style="Primary.TButton").pack(side="bottom", pady=12)
        box.pack(fill="both", expand=True, padx=12, pady=(12,0))
        box.focus_set()
        return dialog

    def choose_file(self):
        name = filedialog.askopenfilename(parent=self, title="选择可信的二维求解器", filetypes=[("Python", "*.py")])
        if name:
            try:
                self.run(Path(name).read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError) as exc:
                messagebox.showerror("读取失败", str(exc), parent=self)

    def set_busy(self, busy):
        self.busy = busy
        for item in self.actions+self.inputs:
            item.configure(state="disabled" if busy else "normal")
        self.spaces.configure(state="disabled" if busy else "readonly")
        self.cases.configure(state="disabled" if busy else "readonly")

    def run(self, code=None):
        if self.busy:
            return
        try:
            problem = self.parameters()
        except ValueError as exc:
            messagebox.showerror("参数检查", str(exc), parent=self)
            return
        self.set_busy(True)
        self.status.set("正在检查非方形网格并计算三层误差…")
        self.copy_feedback.configure(state="disabled")
        self.export.configure(state="disabled")
        def work():
            try:
                folder, _ = poisson_run(problem, code)
                self.messages.put((folder, None))
            except Exception as exc:
                self.messages.put((None, str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self.after(100, self.poll)

    def poll(self):
        try:
            folder, error = self.messages.get_nowait()
        except queue.Empty:
            self.after(100, self.poll)
            return
        self.set_busy(False)
        if error:
            self.status.set("运行失败，"+error)
        else:
            self.load(folder)

    def browse(self):
        folder = filedialog.askdirectory(parent=self, initialdir=ROOT/"outputs", title="选择二维 Poisson 结果目录")
        if folder:
            try:
                self.load(folder)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                messagebox.showerror("载入失败", str(exc), parent=self)

    def load(self, folder):
        folder = Path(folder)
        result = json.loads((folder/"summary.json").read_text(encoding="utf-8"))
        if not isinstance(result, dict) or result.get("kind") != "poisson2d":
            raise ValueError("请选择二维 Poisson 实验目录。")
        p = PoissonProblem(**result["problem"])
        code = (folder/"solver.py").read_text(encoding="utf-8")
        request = (folder/"prompt.txt").read_text(encoding="utf-8")
        self.figure = None
        if result["passed"]:
            with Image.open(folder/"poisson.png") as im:
                self.figure = im.copy()
        self.folder = folder
        self.case.set(p.case)
        self.spatial.set(p.spatial)
        for key, var in self.fields.items():
            var.set(str(getattr(p, key)))
        self.table.delete(*self.table.get_children())
        for row in result["rows"]:
            self.table.insert("", "end", values=cells(row))
        self.redraw()
        diagnosis = result.get("diagnosis", "")
        checks = "\n\n".join(check_lines(result))
        for name, text in (("求解代码", code), ("生成与修复提示", request), ("检查与诊断", (diagnosis+"\n\n"+checks).strip())):
            pane = self.panes[name]
            pane.configure(state="normal")
            pane.delete("1.0", "end")
            pane.insert("1.0", text)
            pane.configure(state="disabled")
        self.tabs.select(0 if result["passed"] else 1)
        self.export.configure(state="normal")
        self.copy_feedback.configure(state="disabled" if result["passed"] else "normal")
        self.status.set(SPACES[p.spatial] + " · " + result["source"] + (" · 验证通过" if result["passed"] else " · 未通过") + "    " + folder.name)

    def defer_redraw(self, event=None):
        if getattr(self, "_resize_task", None):
            self.after_cancel(self._resize_task)
        self._resize_task = self.after(65, self.redraw)

    def redraw(self, event=None):
        if getattr(self, "figure", None) is None:
            self.plot.configure(image="")
            self.photo = None
            return
        thumb = self.figure.copy()
        thumb.thumbnail((max(1, self.plot.winfo_width()-4), max(1, self.plot.winfo_height()-4)), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(thumb, master=self)
        self.plot.configure(image=photo)
        self.photo = photo

    def export_report(self):
        name = filedialog.asksaveasfilename(parent=self, defaultextension=".html",
                                            initialfile="poisson.html", filetypes=[("HTML", "*.html")])
        if name:
            source = self.folder/"report.html"
            if source.resolve() != Path(name).resolve():
                shutil.copyfile(source, name)
