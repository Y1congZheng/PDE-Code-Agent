"""One numeric table schema shared by the GUI and standalone HTML reports."""
import base64
from html import escape
import json
from pathlib import Path

COLUMNS=(('nx','空间区间 nx'),('nt','时间步 nt'),('h','空间步长 h'),('dt','时间步长 Δt'),
         ('l2','L² 误差'),('linf','L∞ 误差'),('observed_order','L² 实测阶'))


def format_cell(key,value):
    if value is None:
        return '—'
    if key in ('nx','nt'):
        return str(int(value))
    if isinstance(value,(int,float)):
        return f'{value:.4f}' if key=='observed_order' else f'{value:.6e}'
    return str(value)


def numeric_tables(result):
    return [{'key':'single','title':'单次求解误差','columns':COLUMNS,'rows':[result['single']]},
            {'key':'space','title':'空间网格加密','columns':COLUMNS,'rows':result.get('space',[])},
            {'key':'time','title':'时间步长加密','columns':COLUMNS,'rows':result.get('time',[])}]


def html_table(columns,rows):
    head=''.join('<th>'+escape(title)+'</th>' for _,title in columns)
    body=''.join('<tr>'+''.join('<td>'+escape(format_cell(key,row.get(key)))+'</td>' for key,_ in columns)+'</tr>' for row in rows)
    if not rows:
        body=f'<tr><td colspan="{len(columns)}" class="empty">未运行或本问题没有适用的非零截断误差；不填写虚构数值。</td></tr>'
    return '<div class="table-wrap"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def write_html_report(result,destination,figure_dir=None):
    destination=Path(destination)
    figures=Path(figure_dir) if figure_dir else destination.parent
    status='检查通过' if result['passed'] else '存在未通过检查'
    spec=result.get('method_spec')
    sections=['<h1>PDE 数值验证报告</h1>',f'<p class="status">{escape(status)}</p>',
              '<p class="muted">来源：'+escape(result.get('provenance','未记录'))+'</p>',
              '<p>'+escape(result.get('error_definition','L²使用梯形求积，L∞为节点最大绝对误差。'))+'</p>']
    if spec:
        sections.append('<details><summary>方法规格</summary><pre>'+escape(json.dumps(spec,ensure_ascii=False,indent=2))+'</pre></details>')
    for table in numeric_tables(result):
        sections.extend(['<h2>'+table['title']+'</h2>',html_table(table['columns'],table['rows'])])
    check_rows=[]
    for check in result['checks']:
        details={key:value for key,value in check.items() if key not in ('name','passed','problem')}
        check_rows.append({'name':check['name'],'status':'通过' if check['passed'] else '未通过',
                           'detail':json.dumps(details,ensure_ascii=False) if details else '—'})
    sections.extend(['<h2>检查明细</h2>',html_table((('name','项目'),('status','结果'),('detail','依据')),check_rows)])
    sections.append('<h2>说明与适用范围</h2><ul>'+''.join('<li>'+escape(note)+'</li>' for note in result.get('notes',[]))+'</ul>')
    sections.append('<p>'+escape(result['scope'])+'</p>')
    options=result.get('plot_options',{})
    for stem,title,key in (('solution','数值解与解析解','solution'),('pointwise_error','终止时刻点态误差','pointwise_error'),('convergence','L² / L∞ 收敛曲线','convergence')):
        path=figures/(stem+'.png')
        if path.is_file() and options.get(key,True):
            data=base64.b64encode(path.read_bytes()).decode('ascii')
            sections.append('<h2>'+title+'</h2><img alt="'+title+'" src="data:image/png;base64,'+data+'">')
    css='''body{font:16px/1.65 "Microsoft YaHei UI","Microsoft YaHei",sans-serif;color:#182b43;background:#f2f5fa;margin:0;padding:30px}main{max-width:1180px;margin:auto;background:white;padding:32px;border:1px solid #d7e0ec;border-radius:12px}h1{margin:0;color:#173754}h2{margin-top:30px;font-size:20px}.muted{color:#53657a;overflow-wrap:anywhere}.status{font-weight:bold}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;margin:12px 0;font-variant-numeric:tabular-nums}th{background:#eaf0f9;text-align:center;white-space:nowrap}th,td{border:1px solid #cdd8e6;padding:10px 12px}td{text-align:right;white-space:nowrap}tr:nth-child(even){background:#f7f9fc}td:first-child{text-align:left}td:last-child{white-space:normal;overflow-wrap:anywhere}.empty{color:#63748a;text-align:left}pre{white-space:pre-wrap;background:#f6f8fb;padding:14px}img{max-width:100%;height:auto}@media print{body{padding:0;background:white}main{border:0;padding:0}h2{break-after:avoid}tr,img{break-inside:avoid}table{font-size:11px}}'''
    document='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PDE 数值验证报告</title><style>'+css+'</style></head><body><main>'+''.join(sections)+'</main></body></html>'
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(document,encoding='utf-8')
    return destination
