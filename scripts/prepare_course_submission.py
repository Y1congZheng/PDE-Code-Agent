"""Build a reviewable course draft from existing records; no API calls or publishing."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pde_agent.model import ROOT
from pde_agent.ui import create_root,place_window,text_options
from preview_gui import capture_window

STUDENT='SX2608024'
DEST=ROOT/'submission'
ASSETS=DEST/(STUDENT+'-assets')
EVIDENCE=DEST/(STUDENT+'-evidence')


def read(path): return Path(path).read_text(encoding='utf-8-sig')
def pretty(value): return json.dumps(value,ensure_ascii=False,indent=2)
def brief(value):
    return pretty({'passed':value.get('passed'), 'checks':[
        {k:c[k] for k in ('name','passed','error','max_difference','measured') if k in c}
        for c in value.get('checks',[])]})


def main():
    report=DEST/'SX2608024-郑艺聪-05-Software-Engineering.md'
    if report.exists() and report.read_text(encoding='utf-8').startswith('# 《大模型原理与技术》'):
        raise ValueError('已存在按模板撰写的报告。请使用write_technical_report.py更新，避免用旧简版覆盖。')
    DEST.mkdir(exist_ok=True); ASSETS.mkdir(exist_ok=True); EVIDENCE.mkdir(exist_ok=True)
    bdf=ROOT/'outputs/20261120-215315-method-expansion-2f2204/bdf3'
    human=ROOT/'outputs/20261130-233816-comparison-humaneval-07c74e/HumanEval-18'
    controlled=ROOT/'outputs/20261130-234453-controlled-generated-test-repair-996062/missing_source'
    task=next(t for t in json.loads(read(ROOT/'datasets/humaneval/expanded20.json')) if t['task_id']=='HumanEval/18')
    cases=[('bdf3','BDF3：自然生成错误与数值修复',[
        ('需求',read(bdf/'request.json')),
        ('初始代码',read(bdf/'attempt-01/solver.py')),
        ('失败反馈',read(bdf/'attempt-01/failure.json')),
        ('修复与验证',brief(json.loads(read(bdf/'attempt-02/results.json')))+'\n\n'+read(bdf/'attempt-02/solver.py'))],
        [bdf/'request.json',bdf/'attempt-01/solver.py',bdf/'attempt-01/failure.json',bdf/'attempt-02/solver.py',bdf/'attempt-02/model_response.json',bdf/'attempt-02/results.json']),
       ('humaneval18','HumanEval/18：执行规则兼容修复',[
        ('需求',task['prompt']),('初始代码',read(human/'direct/candidate.py')),
        ('失败反馈',read(human/'generated_feedback.json')),
        ('修复与验证',read(human/'score.json')+'\n\n'+read(human/'repair/candidate.py'))],
        [human/'direct/candidate.py',human/'generated_feedback.json',human/'repair/candidate.py',human/'repair/raw_response.json',human/'score.json']),
       ('source','CN遗漏源项：人工注入错误的受控修复',[
        ('需求','目标方法：Crank–Nicolson，二阶中心空间差分，新旧时刻源项平均。\n这是人工注入错误的受控实验，不计入自然生成成功率。\n\n'+read(controlled/'model_response.json')),
        ('初始代码',read(controlled/'before.py')),('失败反馈',brief(json.loads(read(controlled/'feedback.json')))),
        ('修复与验证',brief(json.loads(read(controlled/'result.json'))['after_fixed'])+'\n\n'+read(controlled/'solver.py'))],
        [controlled/'before.py',controlled/'feedback.json',controlled/'model_response.json',controlled/'solver.py',controlled/'result.json'])]
    manifest=[]
    root=create_root(); root.withdraw()
    for case_id,title,stages,files in cases:
        for source in files:
            target=EVIDENCE/case_id/source.relative_to(ROOT/'outputs')
            target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,target)
            manifest.append({'source':source.relative_to(ROOT).as_posix(),'file':target.relative_to(DEST).as_posix(),
                             'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
        window=tk.Toplevel(root); window.title('PDE Code Agent · 案例证据'); place_window(window,width=1120,height=780)
        ttk.Label(window,text=title,font=root.pde_fonts['strong']).pack(anchor='w',padx=18,pady=(12,4))
        ttk.Label(window,text='历史运行记录重现 · 非新模型采样').pack(anchor='w',padx=18,pady=(0,8))
        notebook=ttk.Notebook(window); notebook.pack(fill='both',expand=True,padx=14,pady=(0,14))
        for label,content in stages:
            widget=ScrolledText(notebook,wrap='word',**text_options(root,code=True))
            widget.insert('1.0',content); widget.configure(state='disabled'); notebook.add(widget,text=label)
        for index,(label,_) in enumerate(stages):
            notebook.select(index); window.update_idletasks(); window.update()
            # Give the native compositor a short opportunity to draw this app's window.
            window.after(180,window.quit); window.mainloop()
            capture_window(window,ASSETS/f'{case_id}-{index+1}.png')
        window.destroy()
    root.destroy()
    (EVIDENCE/'manifest.json').write_text(pretty(manifest),encoding='utf-8')
    results={}
    for key,source in [('humaneval','20261130-233816-comparison-humaneval-07c74e'),('flash-pde','20261130-233817-comparison-pde-f3626b'),('pro-pde','20261130-233817-comparison-pde-fa6976')]:
        data=json.loads(read(ROOT/'outputs'/source/'summary.json')); results[key]=data
        (EVIDENCE/(key+'-summary.json')).write_text(pretty(data),encoding='utf-8')
    lines=['# 面向PDE数值方法的AI软件开发助手','',
       '学号：SX2608024　姓名：郑艺聪　方向：05 Software Engineering','',
       '版本：阶段性初稿。已完成工程实现、真实评测与案例截图；代码专用模型选型和独立公开代码仓库尚待落实，不能作为所有要求已完成的声明。','',
       '课程fork：https://github.com/Y1congZheng/LLM-Course','',
       '独立公开项目仓库：待建立。课程fork用于提交报告，与独立项目代码仓库区分。','',
       '## 需求与系统','',
       '系统根据自然语言或TeX方法说明理解需求，生成solve(problem,nx,nt)程序，调用受限子进程和独立数值参考进行验证，将失败信息反馈给模型并保留修复轮次。提供CLI、桌面GUI、自动方法测试、误差报告、收敛曲线和独立程序导出。','',
       '当前可靠数值参考限定于一维常系数热方程、零边界和正弦初值，支持theta格式、BDF1～6、已定义GBDF-BVM及P1有限元/正弦谱组合。通用PDE支持是扩展目标，识别公式不等于已实现任意方程求解。','',
       '## 模型与测试设计','',
       '实际模型为DeepSeek服务的deepseek-flash及历史对照deepseek-v4-pro，使用API推理、不微调。不能将这些结果改称DeepSeek-Coder结果。README明确要求代码专用LLM；当前已添加独立兼容API接入，但尚无该类模型的真实实验，需补充匹配模型或取得教师对现有模型选型的认可。','',
       '自动测试由模型设计小网格算例，应用用独立离散参考计算期望值并编译unittest；不是模型任意生成并执行Python测试代码。固定检查覆盖初值、边界、源项、独立格式、误差及网格加密。失败检查和旧程序作为反馈，修复后再次验证。保留探针只计分，不进入修复反馈。','',
       '## 真实对比实验','',
       '| 任务 | 直接生成 | 自动测试反馈修复后 | 固定验证器修复后 |','|---|---:|---:|---:|',
       '| HumanEval固定前20题 / Flash | 19/20 | 20/20 | 未运行 |',
       '| PDE六种格式 / Flash | 3/6 | 3/6 | 3/6 |',
       '| PDE六种格式 / Pro | 3/6 | 3/6 | 3/6 |','',
       'HumanEval使用官方固定提交数据和官方测试，但本地执行器有额外限制，不能称作完整官方pass@k。提升任务属于str.find规则兼容修复，而非算法错误修复。PDE每模型有一项被响应/执行规则拦截，完成评分者为3/5，全部计划项为3/6；自然生成样本没有观察到修复增益。','',
       '12套生成测试在正确参考程序上均通过，人工变异检测35/36。HumanEval原比较器误将tuple/list不等判为失败，原审计114/120；修正后仅离线审计为120/120，不覆盖原始成绩。两个人工注入PDE错误受控修复为0/2到2/2，单独统计。修复策略使用额外调用，不是等预算随机重采样对照。','',
       '原始汇总随报告附在证据目录：'+', '.join(f'[{key}]({STUDENT}-evidence/{key}-summary.json)' for key in results)+'。','',
       '## 完整生成—反馈—修复案例','',
       '下列截图由本项目自己的证据窗口显示原始记录后抓取，不是新调用模型的现场结果；记录与文件哈希位于证据目录。']
    for case_id,title,stages,_ in cases:
        lines+=['',f'### {title}','']
        for index,(label,_) in enumerate(stages): lines += [f'**{index+1}. {label}**','',f'![{title}：{label}]({STUDENT}-assets/{case_id}-{index+1}.png)','']
    lines+=['## 复现与限制','',
       '项目根目录运行：','', '```powershell','python -m pip install -r requirements.txt','python -m pde_agent baseline','python -m pde_agent gui','python -m unittest discover -s tests -v','python -m pde_agent compare --kind humaneval --model deepseek-flash --budget 60','```','',
       'API密钥仅在本地.env或环境变量配置。数值经验验证不等于收敛性证明；静态规则和子进程超时不是操作系统安全沙箱。本报告保留失败和协议变化，不声明任意PDE可靠性、模型排名或完整HumanEval成绩。','',
       '## 贡献与AI使用','',
       '主要工程工作是将需求、生成、独立方法验证、自动测试和受限修复组成可追溯闭环。经典数值方法不是本项目新算法。开发与文档使用AI辅助；提交者需要核对代码、结果和引用，并按课程规定披露辅助使用情况。','',
       '## 来源','',
       '- 官方HumanEval：https://github.com/openai/human-eval ，固定提交b9453e8f1865df0a0057a1383767caa400acfbcf，MIT许可。',
       '- DeepSeek API：https://api-docs.deepseek.com/ ，接口模型名按真实响应记录。',
       '- 课程要求以用户提供的方向05 README为准。','',
       '## 提交前待办','',
       '- 建立独立公开代码仓库并在本报告填写可访问链接，提供源码、依赖、运行示例与必要实验依据。',
       '- 代码专用模型要求尚未完成；接入并补充真实实验，或取得教师对现有模型选型的明确认可。',
       '- 报告及同名前缀的图片、证据目录一并放入课程2026方向05的submissions，保证相对链接可访问。',
       '- 按指定PR标题提交，初稿版本在PR正文说明。']
    report=DEST/'SX2608024-郑艺聪-05-Software-Engineering.md'
    report.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (DEST/'PR_DESCRIPTION.md').write_text('''PR标题：[作业05-SWE] SX2608024 郑艺聪 - AI软件开发助手

本次提交为阶段性初稿。

项目：面向PDE数值方法的AI软件开发助手
课程fork：https://github.com/Y1congZheng/LLM-Course
独立公开代码仓库：待建立并填写，当前不以课程fork冒充独立项目仓库。

已完成：需求与TeX说明、代码生成、自动方法测试、独立数值验证、失败反馈修复、CLI/GUI、HumanEval20题及PDE配对实验、3个完整案例截图。
待办：落实代码专用模型选型与实测、独立公开代码仓库。当前模型按真实deepseek-flash/Pro记录。
范围：一维热方程及已注册离散方法，不声明任意PDE支持。失败记录、比较器诊断和人工错误实验分别报告。
''',encoding='utf-8')
    print(report)


if __name__=='__main__': main()
