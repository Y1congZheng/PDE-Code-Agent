"""Read-only preview for offline generation. No MATLAB process is launched."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .matlab import save_matlab
from .ui import place_window, text_options


def preview(parent, source, filename):
    window = tk.Toplevel(parent)
    window.title("MATLAB · 内置方法")
    place_window(window, width=900, height=665, min_width=550, min_height=350)
    bar = ttk.Frame(window, padding=12)
    bar.pack(fill="x")
    status = tk.StringVar(window, value=filename)
    box = ScrolledText(window, wrap="none", **text_options(parent, code=True))
    box.insert("1.0", source)
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def copy():
        window.clipboard_clear()
        window.clipboard_append(source)
        status.set("已复制完整脚本")

    def save():
        name = filedialog.asksaveasfilename(parent=window, initialfile=filename,
                                           defaultextension=".m", filetypes=[("MATLAB", "*.m")])
        if not name:
            return
        try:
            path = save_matlab(name, source)
        except FileExistsError:
            messagebox.showerror("保存失败", "文件已存在，请换一个文件名。", parent=window)
        except (OSError, ValueError) as exc:
            messagebox.showerror("保存失败", str(exc), parent=window)
        else:
            status.set("已保存 " + path.name)

    ttk.Button(bar, text="保存 .m 文件", command=save, style="Primary.TButton").pack(side="right")
    ttk.Button(bar, text="复制代码", command=copy).pack(side="right", padx=8)
    ttk.Label(bar, textvariable=status).pack(side="left")
    return window
