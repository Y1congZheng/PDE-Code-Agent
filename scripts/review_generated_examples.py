"""Offline audit of JSON sequence comparison; never changes the original run."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pde_agent.comparison import examples_test
from pde_agent.code_benchmark import execute_code_test
from pde_agent.workflow import new_run,save_json


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('original',type=Path)
    original=parser.parse_args().original.resolve()
    folder=new_run('test-comparator-audit')
    rows=[]
    for task in json.loads((original/'dataset.json').read_text(encoding='utf-8')):
        task_id=task['task_id'].replace('/','-')
        response=original/task_id/'generated-tests/raw_response.json'
        if not response.exists(): continue
        cases=json.loads(json.loads(response.read_text(encoding='utf-8'))['content'])['cases']
        old=json.loads((original/task_id/'test_quality.json').read_text(encoding='utf-8'))
        checks=[]
        for index,case in enumerate(cases):
            try:
                checked=execute_code_test(task['prompt']+task['canonical_solution'],{**task,'test':examples_test([case])})
            except (ValueError,TypeError,KeyError,SyntaxError) as exc:
                checked={'passed':False,'error':str(exc)}
            checks.append({'index':index,**checked})
        rows.append({'id':task_id,'original_accepted':len(old['accepted']),'original_rejected':len(old['rejected']),
                     'new_accepted':sum(c['passed'] for c in checks),'total':len(cases),'checks':checks})
    result={'original_run':str(original),'new_api_calls':0,'policy':'JSON lists and Python tuples are compared structurally; float tolerance recursively applied.',
            'tasks':rows,'original_accepted':sum(r['original_accepted'] for r in rows),
            'new_accepted':sum(r['new_accepted'] for r in rows),'total':sum(r['total'] for r in rows)}
    save_json(folder/'summary.json',result)
    (folder/'report.md').write_text('# 自动测试比较器离线复核\n\n'
       f"原始测试正确数：{result['original_accepted']}/{result['total']}；JSON序列兼容后：{result['new_accepted']}/{result['total']}。\n\n"
       '仅审计原有测试，不调用模型、不重新修复代码、不覆盖原始批次成功率。\n',encoding='utf-8')
    print(folder); print(json.dumps({k:v for k,v in result.items() if k!='tasks'},ensure_ascii=False))


if __name__=='__main__': main()
