import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pde_agent.generated_tests import generate_suite,run_suite
from pde_agent.fidelity import ThetaSpec
from pde_agent.baseline import source
from pde_agent.comparison import BudgetClient,examples_test,human_task
from pde_agent.code_benchmark import execute_code_test


class GeneratedTestsTests(unittest.TestCase):
    def test_independent_oracle_detects_source_and_format_mutants(self):
        cases=[{'name':str(i),'problem':{'alpha':.7,'length':1.2,'final_time':.01 if i else 0,
                 'mode':i+1,'source_kind':'manufactured'},'nx':8,'nt':4} for i in range(3)]
        cases.append({'name':'bad grid','problem':{},'nx':999,'nt':1})
        class Client:
            model='fake'
            def request_completion(self,*args,**kwargs): return json.dumps({'cases':cases}),{}
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            suite=generate_suite(Client(),ThetaSpec(.5),'CN',folder)
            self.assertEqual(len(suite['cases']),3)
            self.assertEqual(len(suite['rejected']),1)
            code=source('crank-nicolson')
            self.assertTrue(run_suite(code,suite)['passed'])
            self.assertFalse(run_suite(code.replace('manufactured','ignored'),suite)['passed'])
            self.assertFalse(run_suite(source('backward-euler'),suite)['passed'])
            (folder/'solver.py').write_text(code,encoding='utf-8')
            run=subprocess.run([sys.executable,str(folder/'test_generated_method.py')],capture_output=True,text=True,timeout=20)
            self.assertEqual(run.returncode,0,run.stderr)

    def test_budget_counts_failed_calls_and_blocks_extra_request(self):
        class Client:
            model='fake'
            def request_completion(self,*args): raise ValueError('transport failed')
        client=BudgetClient(Client(),1)
        with self.assertRaisesRegex(ValueError,'transport'): client.request_completion('a',{})
        self.assertEqual(client.calls,1)
        with self.assertRaisesRegex(ValueError,'预算'): client.request_completion('b',{})

    def test_examples_are_data_not_executable_test_source(self):
        text=examples_test([{'args':["'); open('secret'); #"],'expected':False}])
        task={'entry_point':'f','test':text}
        self.assertTrue(execute_code_test('def f(x):\n return False',task)['passed'])
        self.assertTrue(execute_code_test('def f(x):\n return 0.30000000000000004',
            {'entry_point':'f','test':examples_test([{'args':[0],'expected':.3}])})['passed'])
        self.assertTrue(execute_code_test('def f(x):\n return (1, [0.30000000000000004])',
            {'entry_point':'f','test':examples_test([{'args':[0],'expected':[1,[.3]]}])})['passed'])

    def test_official_tests_and_oracle_do_not_enter_generation_or_repair(self):
        task={'prompt':'def f(x):\n    """Return x plus 1."""\n', 'entry_point':'f',
              'canonical_solution':'    return x+1\n','test':'def check(candidate):\n assert candidate(7)==8 # OFFICIAL_SECRET'}
        class Client:
            model='fake'
            def __init__(self): self.requests=[]
            def request_completion(self,system,data,**kwargs):
                self.requests.append(data)
                if 'previous_code' in data: return json.dumps({'python_code':'def f(x):\n return x+1'}),{}
                if len(self.requests)==1:
                    # This erroneous test must be audited but NOT filtered using the oracle.
                    return json.dumps({'cases':[{'args':[1],'expected':999}]}),{}
                return json.dumps({'python_code':'def f(x):\n return x+1'}),{}
        client=Client()
        with tempfile.TemporaryDirectory() as tmp:
            result=human_task(client,Path(tmp),task)
            self.assertTrue(result['scores']['direct']['passed'])
            self.assertTrue(result['repaired'])
            self.assertEqual(result['tests_rejected'],1)
            self.assertIn('999',client.requests[-1]['generated_tests'])
            self.assertNotIn('OFFICIAL_SECRET',json.dumps(client.requests))
            self.assertNotIn('canonical_solution',json.dumps(client.requests))
