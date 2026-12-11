"""Actual numeric tables instead of displaying Markdown table source."""
import csv
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from tkinter.scrolledtext import ScrolledText
from .report_tables import numeric_tables,format_cell
from .ui import text_options


class NumericReportPanel(ttk.Frame):
    def __init__(self,parent,root):
        super().__init__(parent,padding=12)
        self.tables={}; self.table_data={}; self.root=root
        self.status=tk.StringVar(value='本轮尚无数值报告。')
        ttk.Label(self,textvariable=self.status,font=root.pde_fonts['strong']).pack(anchor='w',pady=(0,8))
        tools=ttk.Frame(self); tools.pack(fill='x',pady=(0,8))
        ttk.Button(tools,text='复制当前表格',command=self.copy_table).pack(side='right',padx=6)
        ttk.Button(tools,text='导出当前表格 CSV',command=self.export_table).pack(side='right')
        self.notebook=ttk.Notebook(self); self.notebook.pack(fill='both',expand=True)
        for key,title in (('single','单次误差'),('space','空间收敛'),('time','时间收敛')):
            frame=ttk.Frame(self.notebook); self.notebook.add(frame,text=title)
            frame.rowconfigure(0,weight=1); frame.columnconfigure(0,weight=1)
            tree=ttk.Treeview(frame,show='headings',height=6)
            tree.grid(row=0,column=0,sticky='nsew')
            vertical=ttk.Scrollbar(frame,orient='vertical',command=tree.yview); vertical.grid(row=0,column=1,sticky='ns')
            horizontal=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview); horizontal.grid(row=1,column=0,sticky='ew')
            tree.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
            tree.tag_configure('alternate',background='#F0F5FC')
            self.tables[key]=tree
        self.notes=ScrolledText(self,height=5,wrap='word',state='disabled',**text_options(root))
        self.notes_button=ttk.Button(self,text='误差定义与计算备注 ▸',command=self.toggle_notes)
        self.notes_button.pack(anchor='w',pady=(10,0))

    def toggle_notes(self):
        if self.notes.frame.winfo_manager():
            self.notes.pack_forget()
            self.notes_button.configure(text='误差定义与计算备注 ▸')
        else:
            self.notes.pack(fill='x',pady=(8,0))
            self.notes_button.configure(text='误差定义与计算备注 ▾')

    def load(self,result):
        self.table_data={}
        for tree in self.tables.values(): tree.delete(*tree.get_children())
        if result is None:
            self.status.set('本轮暂无数值报告')
            content='未执行、执行失败或方法校验未通过时，不填写虚构误差。'
        else:
            spatial=result.get('spatial_discretization','finite-difference')
            spatial={'finite-difference':'有限差分','fem-p1':'P1 Galerkin 有限元','sine-galerkin':'正弦谱 Galerkin'}.get(spatial,spatial)
            self.status.set(('检查通过' if result['passed'] else '存在未通过检查')+'  ·  '+spatial)
            for table in numeric_tables(result):
                self.table_data[table['key']]=table
                tree=self.tables[table['key']]
                tree.configure(columns=tuple(key for key,_ in table['columns']))
                for key,title in table['columns']:
                    tree.heading(key,text=title)
                    tree.column(key,anchor='center' if key in ('nx','nt') else 'e',width=95 if key in ('nx','nt','observed_order') else 165,minwidth=85)
                for index,row in enumerate(table['rows']):
                    tree.insert('', 'end',values=tuple(format_cell(key,row.get(key)) for key,_ in table['columns']),tags=('alternate',) if index%2 else ())
            content=result.get('error_definition','')+'\n\n'+'\n'.join(result.get('notes',[]))+'\n'+result['scope']
        self.notes.configure(state='normal'); self.notes.delete('1.0','end'); self.notes.insert('1.0',content); self.notes.configure(state='disabled')

    def current_table(self):
        keys=('single','space','time')
        return self.table_data.get(keys[self.notebook.index('current')])

    def copy_table(self):
        table=self.current_table()
        if not table or not table['rows']:
            messagebox.showinfo('复制表格','当前表格没有数据。',parent=self); return
        lines=['\t'.join(title for _,title in table['columns'])]
        lines.extend('\t'.join(format_cell(key,row.get(key)) for key,_ in table['columns']) for row in table['rows'])
        self.clipboard_clear(); self.clipboard_append('\n'.join(lines))

    def export_table(self):
        table=self.current_table()
        if not table or not table['rows']:
            messagebox.showinfo('导出表格','当前表格没有数据。',parent=self); return
        filename=filedialog.asksaveasfilename(parent=self,defaultextension='.csv',initialfile=table['key']+'.csv',filetypes=[('CSV表格','*.csv')])
        if filename:
            with open(filename,'w',encoding='utf-8-sig',newline='') as stream:
                writer=csv.writer(stream); writer.writerow([title for _,title in table['columns']])
                writer.writerows([row.get(key) for key,_ in table['columns']] for row in table['rows'])
