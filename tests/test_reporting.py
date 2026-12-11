import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pde_agent.method_input import prepare_method
from pde_agent.problem import HeatProblem
from pde_agent.reporting import write_report,normalize_plot_options
from pde_agent.report_tables import write_html_report
from pde_agent.workflow import agent_run

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'checkpoints/stage-01/experiments/flash-cn/attempt-01/results.json'


class TeXAndReportTests(unittest.TestCase):
    def test_tex_is_preserved_and_external_content_is_never_read(self):
        raw=r'\newcommand{\A}{\mathcal{A}} $\frac{U^{n+1}-U^n}{\Delta t}=\A U^{n+1}$ \input{missing.tex}'
        prepared=prepare_method(raw)
        self.assertEqual(prepared['format'],'tex')
        self.assertEqual(prepared['raw_text'],raw)
        self.assertIn(raw,prepared['model_text'])
        self.assertEqual(prepared['external_references'],['missing.tex'])
        self.assertIn('必须明确询问',prepared['model_text'])
        self.assertEqual(prepare_method(r'\(u\)')['format'],'tex')
        self.assertEqual(prepare_method('使用三点中心差分')['format'],'plain')
        self.assertEqual(prepare_method(raw,'plain')['model_text'],raw)

    def test_tex_reaches_model_and_missing_operator_stops_execution(self):
        raw=r'  \[\partial_tu=\mathcal{A}u\]  '
        class Client:
            model='test-only'
            def generate(self,description,method,problem,feedback):
                self.method=method
                return {'missing_information':['请提供算子A的定义与离散公式。']}
        client=Client()
        with tempfile.TemporaryDirectory() as tmp,patch('pde_agent.workflow.evaluate') as evaluate:
            folder,summary=agent_run(client,HeatProblem(),'需求',raw,verify=True,output=Path(tmp)/'run')
            request=json.loads((folder/'request.json').read_text(encoding='utf-8'))
            self.assertEqual(request['method_text'],raw)
            self.assertEqual(request['input_format'],'tex')
            self.assertIn(raw,client.method)
            self.assertEqual(summary['status'],'needs_clarification')
            evaluate.assert_not_called()

    def test_reports_keep_raw_values_and_escape_html(self):
        result=json.loads(FIXTURE.read_text(encoding='utf-8'))
        result['provenance']='<script>alert(1)</script>'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            write_report(result,folder,{'solution':False,'pointwise_error':False,'convergence':False})
            html=(folder/'report.html').read_text(encoding='utf-8')
            self.assertIn('<thead><tr><th>',html)
            self.assertIn(f"{result['single']['l2']:.6e}",html)
            self.assertIn('&lt;script&gt;',html)
            self.assertNotIn('<script>',html)
            self.assertFalse(list(folder.glob('*.png')))
            self.assertNotIn('![',(folder/'report.md').read_text(encoding='utf-8'))
            with (folder/'solution.csv').open(encoding='utf-8-sig',newline='') as stream:
                rows=list(csv.DictReader(stream))
            index=16
            delta=result['solution']['numerical'][index]-result['solution']['exact'][index]
            self.assertEqual(float(rows[index]['signed_error']),delta)
            self.assertEqual(float(rows[index]['absolute_error']),abs(delta))
            self.assertTrue((folder/'space.csv').is_file())
            self.assertTrue((folder/'time.csv').is_file())

    def test_optional_pointwise_plot_and_self_contained_html(self):
        result=json.loads(FIXTURE.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            write_report(result,folder,{'solution':False,'pointwise_error':True,'convergence':False})
            self.assertTrue((folder/'pointwise_error.png').is_file())
            self.assertTrue((folder/'pointwise_error.svg').is_file())
            self.assertFalse((folder/'convergence.png').exists())
            self.assertIn('data:image/png;base64,',(folder/'report.html').read_text(encoding='utf-8'))
            result['plot_options']['pointwise_error']=False
            write_html_report(result,folder/'no_images.html',figure_dir=folder)
            self.assertNotIn('data:image',(folder/'no_images.html').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            normalize_plot_options({'convergence':'false'})


if __name__=='__main__':
    unittest.main()
