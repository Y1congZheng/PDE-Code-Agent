"""Render only this app's own Windows window for visual QA."""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from pde_agent.ui import create_root
from pde_agent.gui import App


def capture_window(window,path):
    user,gdi=ctypes.windll.user32,ctypes.windll.gdi32
    handle=ctypes.c_void_p
    user.GetAncestor.argtypes=[handle,wintypes.UINT]; user.GetAncestor.restype=handle
    user.GetWindowDC.argtypes=[handle]; user.GetWindowDC.restype=handle
    user.GetWindowRect.argtypes=[handle,ctypes.POINTER(wintypes.RECT)]
    user.ReleaseDC.argtypes=[handle,handle]
    user.PrintWindow.argtypes=[handle,handle,wintypes.UINT]
    gdi.CreateCompatibleDC.argtypes=[handle]; gdi.CreateCompatibleDC.restype=handle
    gdi.CreateCompatibleBitmap.argtypes=[handle,ctypes.c_int,ctypes.c_int]; gdi.CreateCompatibleBitmap.restype=handle
    gdi.SelectObject.argtypes=[handle,handle]; gdi.SelectObject.restype=handle
    gdi.DeleteObject.argtypes=[handle]; gdi.DeleteDC.argtypes=[handle]
    gdi.GetDIBits.argtypes=[handle,handle,wintypes.UINT,wintypes.UINT,handle,handle,wintypes.UINT]
    hwnd=user.GetAncestor(window.winfo_id(),2)
    rect=wintypes.RECT(); user.GetWindowRect(hwnd,ctypes.byref(rect))
    width,height=rect.right-rect.left,rect.bottom-rect.top
    dc=user.GetWindowDC(hwnd); memory=gdi.CreateCompatibleDC(dc)
    bitmap=gdi.CreateCompatibleBitmap(dc,width,height); old=gdi.SelectObject(memory,bitmap)
    class Header(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('width',wintypes.LONG),('height',wintypes.LONG),
                  ('planes',wintypes.WORD),('bits',wintypes.WORD),('compression',wintypes.DWORD),
                  ('image_size',wintypes.DWORD),('xppm',wintypes.LONG),('yppm',wintypes.LONG),
                  ('used',wintypes.DWORD),('important',wintypes.DWORD)]
    try:
        if not user.PrintWindow(hwnd,memory,2):
            raise RuntimeError('PrintWindow failed; no screen capture fallback used')
        gdi.SelectObject(memory,old)
        header=Header(ctypes.sizeof(Header),width,-height,1,32,0,0,0,0,0,0)
        buffer=ctypes.create_string_buffer(width*height*4)
        if not gdi.GetDIBits(dc,bitmap,0,height,buffer,ctypes.byref(header),0):
            raise RuntimeError('GetDIBits failed')
        image=Image.frombuffer('RGB',(width,height),buffer,'raw','BGRX',0,1)
        path.parent.mkdir(parents=True,exist_ok=True)
        image.save(path)
    finally:
        gdi.SelectObject(memory,old)
        gdi.DeleteObject(bitmap); gdi.DeleteDC(memory); user.ReleaseDC(hwnd,dc)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--visible',action='store_true')
    parser.add_argument('--results',type=Path)
    parser.add_argument('--tab',default='图表',help='结果预览的选项卡名称')
    parser.add_argument('--editor',action='store_true',help='预览方法编辑区域')
    args=parser.parse_args()
    root=create_root()
    root.withdraw()
    if args.results:
        from pde_agent.viewer import ResultViewer
        window=ResultViewer(root,args.results)
        window.withdraw()
        for tab in window.notebook.tabs():
            if window.notebook.tab(tab,'text')==args.tab:
                window.notebook.select(tab)
    else:
        window=root
        app=App(root)
        if args.editor:
            app.preset.set('TeX示例：CN'); app.load_preset()
            root.update_idletasks()
            app.focus_method_editor()
    root.update_idletasks()
    width,height=map(int,window.geometry().split('+')[0].split('x'))
    if not args.visible:
        window.geometry(f'{width}x{height}+{-width-300}+0')
    window.deiconify()
    root.after(450,root.quit)
    root.mainloop()
    print('Window layout:',window.winfo_width(),window.winfo_height())
    filename='gui_tables_preview.png' if args.results and args.tab=='数值报告' else 'gui_results_preview.png' if args.results else 'gui_editor_preview.png' if args.editor else 'gui_preview.png'
    path=Path(__file__).resolve().parents[1]/'.cache'/filename
    try:
        capture_window(window,path)
        print(path)
        print('DPI',root.winfo_fpixels('1i'),'awareness',root.dpi_awareness,'font size',root.pde_font_size.get())
    finally:
        root.destroy()


if __name__=='__main__':
    main()
