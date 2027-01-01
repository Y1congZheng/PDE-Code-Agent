"""Compare three Poisson discretizations without sending code to a model."""

from pathlib import Path
import queue
import shutil
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

from .poisson import CASES, SPACES, PoissonProblem
from .poisson_report import COLUMNS
from .spatial_comparison import DEFAULT, compare_spatial, read_summary, table_rows
from .ui import ChoiceBox, place_window


class ComparisonWindow(tk.Toplevel):
    def __init__(self, parent, problem=DEFAULT, folder=None):
        super().__init__(parent)
        self.title("PDE Code Agent · 空间方法对比")
        place_window(self, 1130, 830, 860, 630)
        self.folder = self.figure = None
        self.messages = queue.Queue()
        self.busy = False
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body)
        head.pack(fill="x")
        ttk.Label(head, text="空间方法对比", style="Title.TLabel").pack(side="left")
        self.run_button = ttk.Button(head, text="运行三种方法", command=self.run, style="Primary.TButton")
        self.run_button.pack(side="right")
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=10)
        self.case = tk.StringVar(self, problem.case)
        self.cases = ChoiceBox(bar, self.case, CASES, width=20)
        self.cases.pack(side="left")
        self.fields, self.inputs = {}, []
        for key, label in (("lx", "Lx"), ("ly", "Ly"), ("nx", "nx"), ("ny", "ny")):
            ttk.Label(bar, text=label).pack(side="left", padx=(12, 4))
            var = self.fields[key] = tk.StringVar(self, str(getattr(problem, key)))
            entry = ttk.Entry(bar, textvariable=var, width=6)
            entry.pack(side="left")
            self.inputs.append(entry)
        self.status = tk.StringVar(self, "五点差分    /    Q1 矩形有限元    /    双正弦伪谱法")
        ttk.Label(body, textvariable=self.status, style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        bottom = ttk.Frame(body)
        bottom.pack(side="bottom", fill="x", pady=(10, 0))
        self.exports = []
        for label, filename in (("导出 HTML", "report.html"), ("导出 CSV", "comparison.csv")):
            button = ttk.Button(
                bottom, text=label, command=lambda f=filename: self.export(f), state="disabled"
            )
            button.pack(side="right", padx=(8, 0))
            self.exports.append(button)
        self.details = ttk.Button(bottom, text="查看选中方法", command=self.inspect, state="disabled")
        self.details.pack(side="left")
        self.exports.append(self.details)
        self.scaled = tk.BooleanVar(self, False)
        self.zoom = ttk.Checkbutton(
            bottom,
            text="差分与有限元 · 误差 / hₓ²",
            variable=self.scaled,
            command=self.toggle_scale,
            state="disabled",
        )
        self.zoom.pack(side="left", padx=12)
        self.split = ttk.Panedwindow(body, orient="vertical")
        self.split.pack(fill="both", expand=True)
        upper = ttk.Frame(self.split, height=round(self.winfo_fpixels("1i") * 2.65), style="Card.TFrame")
        self.plot = ttk.Label(
            upper, text="选择算例和网格，运行后查看 L² 与 L∞ 误差曲线", anchor="center", style="Card.TLabel"
        )
        self.plot.bind("<Configure>", self.defer_redraw)
        self.plot.place(relwidth=1, relheight=1)
        self.split.add(upper, weight=3)
        pane = ttk.Frame(self.split)
        self.split.add(pane, weight=2)
        cols = [("method", "空间方法"), ("state", "验证"), *COLUMNS]
        self.table = ttk.Treeview(
            pane, columns=[k for k, _ in cols], show="headings", height=9, selectmode="browse"
        )
        for (k, label), width in zip(cols, (148, 70, 55, 55, 132, 85, 132, 85, 142)):
            self.table.heading(k, text=label)
            self.table.column(k, width=width, minwidth=width - 12, anchor="w" if k == "method" else "e")
        for i, color in enumerate(("#edf4ff", "#fff6ec", "#eaf8f4")):
            self.table.tag_configure(str(i), background=color)
        self.table.bind("<Double-1>", lambda _: self.inspect())
        self.table.bind("<Return>", lambda _: self.inspect())
        for orient, axis, view in (
            ("horizontal", "x", self.table.xview),
            ("vertical", "y", self.table.yview),
        ):
            bar = ttk.Scrollbar(pane, orient=orient, command=view)
            bar.pack(
                side="bottom" if orient == "horizontal" else "right",
                fill="x" if orient == "horizontal" else "y",
            )
            self.table.configure(**{axis + "scrollcommand": bar.set})
        self.table.pack(fill="both", expand=True)
        if folder:
            try:
                self.load(folder)
            except Exception:
                self.destroy()
                raise

    def parameters(self):
        return PoissonProblem(
            *(
                cast(self.fields[key].get())
                for key, cast in (("lx", float), ("ly", float), ("nx", int), ("ny", int))
            ),
            case=self.case.get(),
        )

    def run(self):
        if self.busy:
            return
        try:
            p = self.parameters()
        except ValueError as exc:
            messagebox.showerror("输入检查", str(exc), parent=self)
            return
        self.busy = True
        self.zoom.configure(state="disabled")
        self.scaled.set(False)
        self.status.set("正在准备三层网格…")
        for item in [self.run_button, self.cases, *self.inputs, *self.exports]:
            item.configure(state="disabled")
        self.table.delete(*self.table.get_children())
        self.folder = self.figure = None
        self.plot.configure(image="", text="正在计算…")

        def work():
            try:
                folder, _ = compare_spatial(p, progress=lambda title: self.messages.put(("step", title)))
                self.messages.put(("done", folder))
            except Exception as exc:
                self.messages.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()
        self.after(100, self.poll)

    def poll(self):
        try:
            kind, value = self.messages.get_nowait()
        except queue.Empty:
            self.after(100, self.poll)
            return
        if kind == "step":
            self.status.set("正在验证　" + value)
            self.after(100, self.poll)
            return
        self.busy = False
        for item in [self.run_button, *self.inputs]:
            item.configure(state="normal")
        self.cases.configure(state="readonly")
        try:
            if kind == "error":
                raise ValueError(value)
            self.load(value)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.status.set("运行失败　" + str(exc))
            self.plot.configure(text="未生成可用图表")

    def load(self, folder):
        result = read_summary(folder)
        p = result["problem"]
        with Image.open(Path(folder) / "comparison.png") as picture:
            self.figure = picture.copy()
        self.folder = Path(folder)
        self.scaled.set(False)
        self.full_figure = self.figure
        self.zoom.configure(state="normal" if (self.folder / "scaled.png").is_file() else "disabled")
        self.case.set(p["case"])
        for key, var in self.fields.items():
            var.set(str(p[key]))
        self.table.delete(*self.table.get_children())
        for row in table_rows(result):
            i = list(SPACES.values()).index(row[0])
            self.table.insert("", "end", values=row, tags=(str(i),))
        self.table.selection_set(self.table.get_children()[0])
        self.status.set(
            f"已通过 {sum(r['passed'] for r in result['runs'].values())} / 3　 ·　"
            f"{CASES[p['case']]}　 ·　{p['lx']} × {p['ly']}　 ·　初始网格 {p['nx']} × {p['ny']}"
        )
        for button in self.exports:
            button.configure(state="normal")
        self.redraw()

    def toggle_scale(self):
        self.figure = self.full_figure
        if self.scaled.get():
            try:
                with Image.open(self.folder / "scaled.png") as image:
                    self.figure = image.copy()
            except OSError as exc:
                self.scaled.set(False)
                messagebox.showerror("读取图表失败", str(exc), parent=self)
        self.redraw()

    def defer_redraw(self, event=None):
        if getattr(self, "_resize_task", None):
            self.after_cancel(self._resize_task)
        self._resize_task = self.after(65, self.redraw)

    def redraw(self, event=None):
        if self.figure is not None:
            im = self.figure.copy()
            im.thumbnail(
                (max(1, self.plot.winfo_width() - 6), max(1, self.plot.winfo_height() - 6)),
                Image.Resampling.LANCZOS,
            )
            photo = ImageTk.PhotoImage(im, master=self)
            self.plot.configure(image=photo, text="")
            self.photo = photo

    def inspect(self):
        selected = self.table.selection()
        if self.folder and selected:
            from .poisson_ui import PoissonWindow

            space = tuple(SPACES)[int(self.table.item(selected[0], "tags")[0])]
            PoissonWindow(self.master, self.folder / space)

    def export(self, filename):
        src = self.folder / filename
        dst = filedialog.asksaveasfilename(
            parent=self, initialfile="spatial" + src.suffix, defaultextension=src.suffix
        )
        if dst and src.resolve() != Path(dst).resolve():
            try:
                shutil.copyfile(src, dst)
            except OSError as exc:
                messagebox.showerror("导出失败", str(exc), parent=self)
