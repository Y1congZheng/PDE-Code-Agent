"""Side-effect-free heat preview. The curves are analytic, not solver output."""

import math
import tkinter as tk
from tkinter import ttk

from .methods import make_spec, validate_method_grid
from .problem import HeatProblem
from .ui import COLORS

SPACES = {
    "finite-difference": "二阶中心差分",
    "fem-p1": "P1 Galerkin 有限元",
    "sine-galerkin": "正弦谱 Galerkin",
}
TIMES = {"theta": "θ 格式", "BDF": "BDF 多步法", "GBDF": "GBDF 时间边值法"}


def heat_plan(app, allow_custom=False):
    def number(var, name, cast=float):
        try:
            value = cast(var.get())
            if not math.isfinite(value):
                raise ValueError
            return value
        except (ValueError, OverflowError):
            raise ValueError(f"请填写有效的{name}。") from None

    fields = app.fields
    p = HeatProblem(
        number(fields["alpha"], "扩散系数"),
        number(fields["length"], "区域长度"),
        number(fields["final_time"], "终止时间"),
        number(app.mode, "初值模态", int),
        app.source_kind.get(),
    )
    nx, dt = number(fields["nx"], "空间区间数", int), number(fields["dt"], "时间步长")
    family = app.time_family.get()
    theta = None
    if family == "theta":
        if app.theta.get().strip():
            theta = number(app.theta, "θ")
        elif not allow_custom or app.spatial.get() != "finite-difference":
            raise ValueError("请指定 θ 或选择其他时间积分方式。")
    order = number(app.bdf_order, "阶数", int) if family != "theta" else None
    startup = app.startup.get() if family == "BDF" and app.startup.get() != "auto" else None
    spec = make_spec(
        theta,
        order if family == "BDF" else None,
        startup,
        app.spatial.get(),
        gbdf_order=order if family == "GBDF" else None,
    )
    nt = validate_method_grid(p, nx, dt, spec)
    try:
        if not math.isfinite(p.alpha * (p.mode * math.pi / p.length) ** 2) or p.length / nx == 0:
            raise OverflowError
    except (OverflowError, ZeroDivisionError):
        raise ValueError("参数超出可计算的浮点范围。") from None
    return p, nx, dt, spec, nt


class HeatPreview(ttk.Frame):
    def __init__(self, parent, root):
        super().__init__(parent, style="Card.TFrame")
        self.root = root
        self.problem = None
        self.fraction = tk.DoubleVar(self, 1.0)
        self.at = tk.StringVar(self, "t = —")
        legend = ttk.Frame(self, style="Card.TFrame")
        legend.pack(fill="x")
        for text, color in (("┄  初值", "#526EAA"), ("━  所选时刻", COLORS["accent"])):
            ttk.Label(legend, text=text, foreground=color, style="Card.TLabel").pack(
                side="left", padx=(0, 15)
            )
        ttk.Label(legend, textvariable=self.at, font=root.pde_fonts["code"], style="Card.TLabel").pack(
            side="right"
        )
        self.canvas = tk.Canvas(
            self, height=round(root.winfo_fpixels("1i") * 2.15), width=50, highlightthickness=0, bg="white"
        )
        self.canvas.pack(fill="both", expand=True, pady=(6, 2))
        self.canvas.bind("<Configure>", self.draw)
        slider = ttk.Frame(self, style="Card.TFrame")
        slider.pack(fill="x")
        ttk.Label(slider, text="0", style="Note.Card.TLabel").pack(side="left")
        ttk.Label(slider, text="T", style="Note.Card.TLabel").pack(side="right")
        ttk.Scale(slider, from_=0, to=1, variable=self.fraction, command=self.draw).pack(fill="x", padx=10)

    def draw(self, event=None):
        c, p = self.canvas, self.problem
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        if p is None:
            self.at.set("t = —")
            c.create_text(
                w / 2, h / 2, text="等待有效参数", fill=COLORS["muted"], font=self.root.pde_fonts["body"]
            )
            return
        t = p.final_time * self.fraction.get()
        self.at.set(f"t = {t:.5g}")
        if w < 130 or h < 70:
            return
        font = self.root.pde_fonts["code"]
        gap = font.metrics("linespace")
        x0, x1 = font.measure("-0.5") + 12, w - gap * 1.55
        top, bottom = gap * 0.7, h - gap * 1.55
        low = 0 if p.mode == 1 else -1

        def y(value):
            return bottom - (bottom - top) * (value - low) / (1 - low)

        for i in range(5):
            x = x0 + (x1 - x0) * i / 4
            tick = low + i * (1 - low) / 4
            c.create_line(x, top, x, bottom, fill="#E7EEF4")
            c.create_line(x0, y(tick), x1, y(tick), fill="#B1C2D2" if tick == 0 else "#E7EEF4")
            c.create_text(x0 - 6, y(tick), text=f"{tick:g}", anchor="e", fill="#557084", font=font)
            c.create_text(
                x, bottom + gap * 0.8, text=f"{p.length * (i / 4):.3g}", fill="#557084", font=font
            )
        samples = [i / 240 for i in range(241)]
        xs = [x0 + (x1 - x0) * a for a in samples]
        for index, (time, color) in enumerate(((0, "#617BB1"), (t, COLORS["accent"]))):
            points = list(zip(xs, map(y, p.exact([a * p.length for a in samples], time))))
            if index == 0:
                c.create_line(*points, fill=color, dash=(5, 4), width=2)
            else:
                c.create_polygon((x0, y(0)), *points, (x1, y(0)), fill="#D7F3EE")
                c.create_line(*points, fill=color, width=3)
                for x, v in points[::30]:
                    c.create_oval(x - 3, v - 3, x + 3, v + 3, outline=color, fill="white", width=2)
