"""Shared native DPI setup, named fonts and readable desktop styling."""
import ctypes
import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont, ttk

PREFERENCES = Path(__file__).resolve().parents[1]/".cache"/"ui_preferences.json"
COLORS = {"background":"#F1F5F8", "surface":"#FFFFFF", "text":"#182B43",
          "muted":"#50627A", "border":"#CCD7E5", "accent":"#087E78"}


class ChoiceBox(ttk.Combobox):
    """Readable choices in the UI, stable identifiers in the solver configuration."""
    def __init__(self,parent,variable,labels,**kwargs):
        self.value=variable
        self.labels=dict(labels)
        self.display=tk.StringVar(parent,value=self.labels.get(variable.get(),variable.get()))
        super().__init__(parent,textvariable=self.display,values=tuple(self.labels.values()),state='readonly',**kwargs)
        self.bind('<<ComboboxSelected>>',self._select)
        self._trace=variable.trace_add('write',self._refresh)
        self.bind('<Destroy>',self._cleanup,add='+')

    def _select(self,event):
        for value,label in self.labels.items():
            if label==self.display.get():
                self.value.set(value)
                break

    def _refresh(self,*args):
        self.display.set(self.labels.get(self.value.get(),self.value.get()))

    def _cleanup(self,event):
        if event.widget is self:
            self.value.trace_remove('write',self._trace)


def enable_high_dpi():
    """Must run before Tk creates its first native window. Do not change OS settings."""
    if os.name != "nt":
        return "platform-default"
    try:
        user = ctypes.windll.user32
        setter = user.SetProcessDpiAwarenessContext
        setter.argtypes = [ctypes.c_void_p]
        setter.restype = ctypes.c_int
        if setter(ctypes.c_void_p(-4)):
            return "per-monitor-v2"
        # An executable manifest/earlier call may already have configured awareness.
        level = ctypes.c_int(-1)
        if ctypes.windll.shcore.GetProcessDpiAwareness(None,ctypes.byref(level)) == 0 and level.value > 0:
            return "already-aware"
    except (AttributeError,OSError):
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return "per-monitor"
    except (AttributeError,OSError):
        pass
    try:
        return "system-aware" if ctypes.windll.user32.SetProcessDPIAware() else "platform-default"
    except (AttributeError,OSError):
        return "platform-default"


def create_root():
    awareness = enable_high_dpi()
    root = tk.Tk()
    root.dpi_awareness = awareness
    configure_theme(root)
    return root


def place_window(window,width=1180,height=820,min_width=900,min_height=600):
    scale = max(1.,window.winfo_fpixels("1i")/96.)
    screen_w,screen_h = window.winfo_screenwidth(),window.winfo_screenheight()
    w = min(round(width*scale),screen_w-80)
    h = min(round(height*scale),screen_h-100)
    window.geometry(f"{w}x{h}+{max(0,(screen_w-w)//2)}+{max(0,(screen_h-h)//2-15)}")
    window.minsize(min(round(min_width*scale),screen_w-80),min(round(min_height*scale),screen_h-100))


def configure_theme(root):
    if getattr(root,"pde_fonts",None):
        return root.pde_fonts
    families = set(tkfont.families(root))
    family = next((name for name in ("Microsoft YaHei UI","Microsoft YaHei","Noto Sans CJK SC","Segoe UI") if name in families),"TkDefaultFont")
    code_family = "Consolas" if "Consolas" in families else "Courier"
    size = 11
    try:
        saved = json.loads(PREFERENCES.read_text(encoding="utf-8"))
        size = max(10,min(16,int(saved.get("font_size",size))))
    except (OSError,ValueError,TypeError):
        pass
    fonts = {}
    for key,offset,weight in (("body",0,"normal"),("strong",0,"bold"),("title",11,"bold"),("code",0,"normal")):
        fonts[key] = tkfont.Font(root=root,name="PDE"+key.title()+"Font",family=code_family if key=="code" else family,size=size+offset,weight=weight)
    root.pde_fonts = fonts
    root.pde_font_size = tk.IntVar(root,value=size)
    root.configure(background=COLORS["background"])
    for name in ("TkDefaultFont","TkTextFont","TkMenuFont","TkHeadingFont","TkCaptionFont"):
        tkfont.nametofont(name,root=root).configure(family=family,size=size)
    root.option_add("*Listbox.font",fonts["body"])
    root.option_add("*TCombobox*Listbox.font",fonts["body"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",font=fonts["body"],foreground=COLORS["text"])
    style.configure("TFrame",background=COLORS["background"])
    style.configure("TLabel",background=COLORS["background"],foreground=COLORS["text"])
    style.configure("Muted.TLabel",foreground=COLORS["muted"])
    style.configure("Title.TLabel",font=fonts["title"],foreground="#123455")
    style.configure("TLabelframe",background=COLORS["background"],bordercolor=COLORS["border"])
    style.configure("TLabelframe.Label",font=fonts["strong"],foreground="#193F66",background=COLORS["background"])
    style.configure("Card.TFrame", background="white")
    style.configure("Card.TLabel", background="white")
    style.configure("Note.Card.TLabel", foreground="#526980")
    style.configure("Card.TCheckbutton", background="white")
    style.map("Card.TCheckbutton",background=[("active","#ECF7F5")])
    style.configure("TEntry",font=fonts["body"],padding=(7,6),fieldbackground="white",bordercolor=COLORS["border"])
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, lightcolor="white", darkcolor="white", bordercolor=COLORS["border"], background="white")
        style.map(name, bordercolor=[("focus",COLORS["accent"])])
    style.configure("TCombobox",font=fonts["body"],padding=(6,5),fieldbackground="white",arrowsize=18)
    style.map("TCombobox",fieldbackground=[("disabled","#E8ECF2"),("readonly","white")],foreground=[("disabled","#8793A3"),("readonly",COLORS["text"])])
    style.map("TEntry",fieldbackground=[("disabled","#E8ECF2")],foreground=[("disabled","#8793A3")])
    style.configure("TSpinbox",font=fonts["body"],padding=(6,5),arrowsize=16)
    style.configure("TButton",font=fonts["body"],padding=(11,8),background="#E6EFF5",
                    bordercolor=COLORS["border"],lightcolor="#E6EFF5",darkcolor="#E6EFF5",relief="flat")
    style.map("TButton",background=[("active","#D8E5F8")])
    style.configure("Mini.TButton",padding=(5,4))
    style.configure("TMenubutton",background="#E6EFF5",bordercolor="#D4E1EA",
                    lightcolor="#E6EFF5",darkcolor="#E6EFF5",padding=(10,8))
    style.configure("Horizontal.TScale",troughcolor="#DDE9EF",background="#087E78",
                    lightcolor="#087E78",darkcolor="#087E78",bordercolor="white",sliderlength=22)
    style.configure("Vertical.TScrollbar",background="#D0DFE9",troughcolor="#F1F5F8",bordercolor="#F1F5F8",
                    lightcolor="#D0DFE9",darkcolor="#D0DFE9",arrowsize=13)
    style.configure("Horizontal.TScrollbar",background="#D0DFE9",troughcolor="#F1F5F8",bordercolor="#F1F5F8",
                    lightcolor="#D0DFE9",darkcolor="#D0DFE9",arrowsize=13)
    style.configure("Primary.TButton",lightcolor=COLORS["accent"],darkcolor=COLORS["accent"],foreground="white",background=COLORS["accent"],bordercolor=COLORS["accent"],font=fonts["strong"])
    style.map("Primary.TButton",background=[("disabled","#9CAED0"),("active","#04665F")],foreground=[("disabled","#F4F6FA")])
    style.configure("TCheckbutton",background=COLORS["background"],font=fonts["body"],indicatorsize=round(13*root.winfo_fpixels('1i')/96))
    style.configure("TRadiobutton",background=COLORS["background"],font=fonts["body"],indicatorsize=round(13*root.winfo_fpixels('1i')/96))
    style.configure("TNotebook",background=COLORS["background"],borderwidth=0)
    style.configure("TNotebook.Tab",font=fonts["body"],padding=(12,9))
    style.map("TNotebook.Tab",background=[("selected","white")],foreground=[("selected",COLORS["accent"])])
    style.configure("Treeview",font=fonts["body"],background="white",fieldbackground="white")
    style.configure("Treeview.Heading",font=fonts["strong"],padding=(5,8),background="#E7EFF5",
                    relief="flat",bordercolor="#E7EFF5")
    style.map("Treeview",background=[("selected","#C7EBE6")],foreground=[("selected","#103D49")])
    root.bind_all("<Control-plus>",lambda _: change_font(root,1),add="+")
    root.bind_all("<Control-equal>",lambda _: change_font(root,1),add="+")
    root.bind_all("<Control-minus>",lambda _: change_font(root,-1),add="+")
    _update_row_height(root)
    return fonts


def _update_row_height(root):
    ttk.Style(root).configure("Treeview",rowheight=root.pde_fonts["body"].metrics("linespace")+14)


def change_font(root,delta):
    size = max(10,min(16,root.pde_font_size.get()+delta))
    root.pde_font_size.set(size)
    for name,font in root.pde_fonts.items():
        font.configure(size=size+(11 if name=="title" else 0))
    _update_row_height(root)
    try:
        PREFERENCES.parent.mkdir(parents=True,exist_ok=True)
        PREFERENCES.write_text(json.dumps({"font_size":size}),encoding="utf-8")
    except OSError:
        pass
    return "break"


def font_controls(parent,root):
    frame=ttk.Frame(parent)
    ttk.Label(frame,text="字号",style="Muted.TLabel").pack(side="left",padx=(0,6))
    ttk.Button(frame,text="−",width=3,command=lambda: change_font(root,-1)).pack(side="left")
    ttk.Label(frame,textvariable=root.pde_font_size,width=3,anchor="center").pack(side="left")
    ttk.Button(frame,text="+",width=3,command=lambda: change_font(root,1)).pack(side="left")
    return frame


def text_options(root,code=False):
    return {"font":root.pde_fonts["code" if code else "body"],"bg":"white","fg":COLORS["text"],
            "insertbackground":COLORS["accent"],"selectbackground":"#CCDFFF","selectforeground":"#11263D",
            "padx":12,"pady":10,"relief":"flat","highlightthickness":1,
            "highlightbackground":COLORS["border"],"highlightcolor":COLORS["accent"],"spacing1":2,"spacing3":3}


class ScrollableBody(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent)
        self.canvas=tk.Canvas(self,highlightthickness=0,bg=COLORS["background"])
        bar=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left",fill="both",expand=True)
        bar.pack(side="right",fill="y")
        self.inner=ttk.Frame(self.canvas,padding=(0,0,12,12))
        item=self.canvas.create_window((0,0),window=self.inner,anchor="nw")
        self.inner.bind("<Configure>",lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",lambda event: self.canvas.itemconfigure(item,width=event.width))
        self.bind_all("<MouseWheel>",self._wheel,add="+")

    def _wheel(self,event):
        widget=event.widget
        if isinstance(widget,(tk.Text,ttk.Combobox,ttk.Spinbox)):
            return
        while widget is not None:
            if widget==self.inner:
                self.canvas.yview_scroll(-int(event.delta/120),"units")
                return
            widget=getattr(widget,"master",None)
