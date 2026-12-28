"""Paired ablations. Held-out scores are never available to repair branches."""
import hashlib
import json
from pathlib import Path
from .model import make_client as DeepSeekClient
from .workflow import new_run,save_json
from .generated_tests import generate_suite,run_suite
from .code_benchmark import CODE_SYSTEM,execute_code_test
from .evaluation import method_description
from .fidelity import ThetaSpec,check_fidelity
from .methods import BDFSpec,GalerkinSpec
from .method_sources import source_for_spec
from .problem import HeatProblem
from .validation import evaluate


class BudgetClient:
    def __init__(self,client,budget):
        self.client=client; self.model=client.model; self.budget=budget; self.calls=0
    def request_completion(self,*args,**kwargs):
        if self.calls>=self.budget: raise ValueError('模型调用预算耗尽')
        self.calls+=1
        return self.client.request_completion(*args,**kwargs)
    def generate(self,*args,**kwargs):
        if self.calls>=self.budget: raise ValueError('模型调用预算耗尽')
        self.calls+=1
        return self.client.generate(*args,**kwargs)


def response(client,folder,system,data):
    folder.mkdir(parents=True,exist_ok=True)
    content,metadata=client.request_completion(system,data,max_tokens=3500)
    save_json(folder/'raw_response.json',{'content':content,**metadata})
    return json.loads(content)


def attempt(folder,action):
    folder.mkdir(parents=True,exist_ok=True)
    try: return action()
    except (ValueError,SyntaxError,TypeError,KeyError,OSError) as exc:
        failure={'passed':False,'error':str(exc),'error_type':type(exc).__name__}
        if hasattr(exc,'raw_response'): save_json(folder/'raw_response.json',exc.raw_response)
        save_json(folder/'failure.json',failure)
        return failure


def score_pde(code,spec):
    problem=HeatProblem(alpha=.6,length=1.3,final_time=.06,mode=2,source_kind='manufactured')
    try:
        result=evaluate(code,problem,20,.0002,method_spec=spec)
        return {'passed':result['passed'],'checks':result['checks'],'space':result['space'],'time':result['time']}
    except (ValueError,SyntaxError,TypeError) as exc:
        return {'passed':False,'error':str(exc),'checks':getattr(exc,'checks',[])}


def heldout_pde(code,spec):
    probes=[(HeatProblem(alpha=.31,length=1.7,final_time=.011,mode=3,source_kind='decay'),11,8),
            (HeatProblem(alpha=.91,length=.8,final_time=.003,mode=2,source_kind='manufactured'),10,9)]
    checks=check_fidelity(code,spec,probes)
    return {'passed':all(c['passed'] for c in checks),'checks':checks}


def mutation_candidates(spec):
    reference = source_for_spec(spec)
    return {'reference': reference,
            'wrong_method':source_for_spec(ThetaSpec(.8 if isinstance(spec,ThetaSpec) and spec.theta==.5 else .5)),
            'missing_source':reference.replace('manufactured','ignored-source'),
            'zero_solution':'import numpy as np\ndef solve(problem,nx,nt):\n return np.zeros(nx+1)\n'}


def pde_task(client,folder,spec):
    folder.mkdir(parents=True,exist_ok=True)
    text=method_description(spec.theta) if isinstance(spec,ThetaSpec) else spec.prompt_instruction()
    suite=generate_suite(client,spec,text,folder/'generated-tests')
    mutants=mutation_candidates(spec)
    reference=mutants.pop('reference')
    quality={'correct_reference':run_suite(reference,suite)}
    quality['mutants']={name:run_suite(code,suite) for name,code in mutants.items()}
    save_json(folder/'test_quality.json',quality)
    save_json(folder/'request.json',{'method_spec':spec.to_dict(),'method_text':text})
    def generate(path,feedback):
        data=client.generate('实现指定数值方法。'+spec.prompt_instruction(),text,HeatProblem().to_dict(),feedback)
        save_json(path/'model_response.json',data)
        if data.get('missing_information'): raise ValueError('模型要求补充信息：'+str(data['missing_information']))
        code=data['python_code']; (path/'solver.py').write_text(code,encoding='utf-8'); return code
    initial=folder/'direct'; initial.mkdir()
    first=generate(initial,[])
    visible=score_pde(first,spec)
    generated=run_suite(first,suite)
    codes={'direct':first,'generated_tests':first,'fixed_verifier':first}
    for branch,feedback in (('generated_tests',generated),('fixed_verifier',visible)):
        path=folder/branch; path.mkdir()
        save_json(path/'visible_feedback.json',feedback)
        if not feedback['passed']:
            outcome=attempt(path,lambda:generate(path,[{'previous_code':first,'feedback':feedback,'instruction':'保留指定方法并修复错误'}]))
            codes[branch]=outcome if isinstance(outcome,str) else None
        else: (path/'solver.py').write_text(first,encoding='utf-8')
    scores={}
    # Scores from independent probes only after both branches have finished.
    for branch,code in codes.items():
        if code is None: scores[branch]={'passed':False,'reason':'修复生成失败'}; continue
        fixed=visible if code==first else score_pde(code,spec)
        hold=heldout_pde(code,spec)
        scores[branch]={'passed':fixed['passed'] and hold['passed'],'fixed':fixed,'heldout':hold,
                        'code_sha256':hashlib.sha256(code.encode()).hexdigest()}
        save_json(folder/branch/'score.json',scores[branch])
    return {'passed':True,'scores':scores,'cases_accepted':len(suite['cases']),'cases_rejected':len(suite['rejected']),
            'supplements':len(suite['supplements']), 'reference_passed':quality['correct_reference']['passed'],
            'mutants_killed':sum(not r['passed'] for r in quality['mutants'].values()),'mutants_total':len(mutants)}


EXAMPLE_PROMPT='''Write 6 independent unit test examples from this function specification.
Return JSON {"cases":[{"args":[positional arguments],"expected":JSON value,"purpose":str}]}.
No Python code. Use finite JSON values, normal cases and boundary cases within the stated domain.
Do not infer unspecified behavior. You cannot see the implementation or official tests.'''


def examples_test(cases):
    if not isinstance(cases,list) or not 1<=len(cases)<=10: raise ValueError('测试算例数量不合法')
    lines=['''def equivalent(actual,expected):
    if isinstance(expected,(list,tuple)):
        return isinstance(actual,(list,tuple)) and len(actual)==len(expected) and all(equivalent(a,b) for a,b in zip(actual,expected))
    if isinstance(expected,dict):
        return isinstance(actual,dict) and actual.keys()==expected.keys() and all(equivalent(actual[k],expected[k]) for k in expected)
    if isinstance(expected,float):
        return isinstance(actual,(int,float)) and abs(actual-expected)<=1e-7*max(1,abs(expected))
    return actual==expected

def check(candidate):''']
    for case in cases:
        args,expected=case['args'],case['expected']
        if not isinstance(args,list): raise ValueError('args必须是位置参数列表')
        # JSON round trip rejects NaN and nonliteral executable content.
        json.dumps(case,allow_nan=False)
        call='candidate('+','.join(repr(a) for a in args)+')'
        lines.append(f'    assert equivalent({call},{expected!r})')
    return '\n'.join(lines)+'\n'


def human_task(client,folder,task):
    folder.mkdir(parents=True,exist_ok=True)
    plan=response(client,folder/'generated-tests',EXAMPLE_PROMPT,{'prompt':task['prompt']})
    cases=plan['cases']; accepted=[]; rejected=[]
    canonical=task['prompt']+task['canonical_solution']
    # Oracle is only used to audit tests; no oracle output is used to fix a test.
    for index,case in enumerate(cases[:10]):
        try:
            check=execute_code_test(canonical,{**task,'test':examples_test([case])})
            if check['passed']: accepted.append(case)
            else: rejected.append({'index':index,**check})
        except (ValueError,SyntaxError,KeyError,TypeError) as exc: rejected.append({'index':index,'error':str(exc)})
    save_json(folder/'test_quality.json',{'accepted':accepted,'rejected':rejected,'raw_count':len(cases)})
    # All raw generated tests drive repair, including any erroneous tests.
    # Official reference auditing does NOT filter tests for the repair policy.
    generated_test=examples_test(cases)
    (folder/'generated-tests'/'generated_assertions.py').write_text(generated_test,encoding='utf-8')
    first=response(client,folder/'direct',CODE_SYSTEM,{'prompt':task['prompt']})['python_code']
    (folder/'direct'/'candidate.py').write_text(first,encoding='utf-8')
    try: visible=execute_code_test(first,{**task,'test':generated_test})
    except (ValueError,SyntaxError) as exc: visible={'passed':False,'error':str(exc)}
    save_json(folder/'generated_feedback.json',visible)
    final=first
    if not visible['passed']:
        data=attempt(folder/'repair',lambda:response(client,folder/'repair',CODE_SYSTEM,
             {'prompt':task['prompt'],'previous_code':first,'generated_tests':generated_test,'feedback':visible,
              'instruction':'Fix the implementation according to the specification; generated tests may be wrong.'}))
        final=data.get('python_code','')
    else: (folder/'repair').mkdir()
    (folder/'repair'/'candidate.py').write_text(final,encoding='utf-8')
    def score(code):
        try: return execute_code_test(code,task)
        except (ValueError,SyntaxError,TypeError) as exc: return {'passed':False,'error':str(exc)}
    scores={'direct':score(first),'generated_tests':score(final)}
    save_json(folder/'score.json',scores)
    return {'passed':True,'scores':scores,'tests_accepted':len(accepted),'tests_rejected':len(rejected),'repaired':not visible['passed']}


def write_comparison(folder,result):
    rows=result['tasks']; protocol=result['protocol']
    branches=('direct','generated_tests','fixed_verifier') if result['kind']=='pde' else ('direct','generated_tests')
    completed=[r for r in rows if r.get('passed')]
    metrics={b:{'passed':sum(r['scores'][b]['passed'] for r in completed),'completed':len(completed),
                'total_planned':result['planned_tasks'],
                'improved':sum(not r['scores']['direct']['passed'] and r['scores'][b]['passed'] for r in completed),
                'regressed':sum(r['scores']['direct']['passed'] and not r['scores'][b]['passed'] for r in completed)} for b in branches}
    result['metrics']=metrics
    result['flow_failures']=sum(not r.get('passed') for r in rows)
    save_json(folder/'summary.json',result)
    lines=['# 代码生成与测试反馈修复对比','',protocol,'',f"模型：{result['model']}；调用：{result['api_calls']}/{result['budget']}。",'',
           '| 策略 | 通过 / 已完成 | 通过 / 计划任务 | 相对直接生成改善 | 退步 |','|---|---:|---:|---:|---:|']
    labels={'direct':'直接生成','generated_tests':'自动生成测试反馈，最多修复1次','fixed_verifier':'固定验证器反馈，最多修复1次'}
    if result['kind']=='pde':
        labels['generated_tests']='模型测试与规则补充，最多修复1次'
    lines.extend(f"| {labels[b]} | {metrics[b]['passed']}/{metrics[b]['completed']} | {metrics[b]['passed']}/{result['planned_tasks']} | {metrics[b]['improved']} | {metrics[b]['regressed']} |" for b in branches)
    lines+=['','| 任务 | '+ ' | '.join(labels[b] for b in branches)+' |','|---|'+'---|'*len(branches)]
    for row in rows:
        lines.append('| '+row['id']+' | '+' | '.join(str(row.get('scores',{}).get(b,{}).get('passed','流程失败')) for b in branches)+' |')
    lines+=['',f"流程失败：{result['flow_failures']}；尚未完成：{result['planned_tasks']-len(rows)}。",'流程失败/预算跳过另行记录，不能当作模型代码错误，也不能当作成功。',
            '这是固定任务的一次配对采样，额外修复使用额外调用预算；不是相同调用数下的重采样比较，也不是完整官方pass@k。',
            '自动测试可能错误或覆盖不足，测试质量单独记录。有限测试通过不是任意输入的正确性或收敛性证明。']
    (folder/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def run_comparison(kind='pde',model='deepseek-flash',budget=40,output=None,client=None,limit=None,log=print):
    from .model import ROOT
    if kind not in ('pde','humaneval') or type(budget) is not int or not 1<=budget<=100:
        raise ValueError('kind必须为pde/humaneval，调用预算范围1..100')
    counted=BudgetClient(client or DeepSeekClient(model=model),budget)
    folder=new_run('comparison-'+kind,output)
    if kind=='pde':
        tasks=[('theta020',ThetaSpec(.2)),('cn',ThetaSpec(.5)),('theta073',ThetaSpec(.73)),
               ('bdf3',BDFSpec(3)),('fem_bdf2',GalerkinSpec('fem-p1',BDFSpec(2))),('spectral_cn',GalerkinSpec('sine-galerkin',ThetaSpec(.5)))]
        protocol='同一次初始生成，比较直接生成、自动测试反馈及固定验证器反馈。独立保留探针仅用于事后计分。模型设计算例，规则补齐初值、有源、无源和适用的启动算例，应用用独立离散参考计算标准答案并编译为unittest。'
    else:
        data=(ROOT/'datasets/humaneval/expanded20.json').read_bytes()
        tasks=[(t['task_id'].replace('/','-'),t) for t in json.loads(data)]
        save_json(folder/'dataset.json',json.loads(data))
        protocol='官方HumanEval固定前20题；同一初始程序比较直接生成与自动测试反馈修复。测试生成器仅见题目，修复使用原始模型测试；官方测试/参考实现不发送给模型，参考实现仅独立审计测试质量。额外执行规则可能限制代码，不能当作完整官方基准成绩。'
    if limit is not None: tasks=tasks[:limit]
    result={'kind':kind,'model':counted.model,'protocol':protocol,'planned_tasks':len(tasks),'tasks':[],'budget':budget,'api_calls':0}
    if kind=='humaneval': result['dataset_sha256']=hashlib.sha256(data).hexdigest()
    for task_id,task in tasks:
        log(f'{kind} / {counted.model} / {task_id}，已调用{counted.calls}/{budget}')
        outcome=attempt(folder/task_id,lambda:pde_task(counted,folder/task_id,task) if kind=='pde' else human_task(counted,folder/task_id,task))
        result['tasks'].append({'id':task_id,**outcome})
        result['api_calls']=counted.calls
        write_comparison(folder,result)
    return folder,result
