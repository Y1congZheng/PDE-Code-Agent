import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import numpy as np
from pde_agent.fidelity import ThetaSpec,check_fidelity,MethodFidelityError
from pde_agent.methods import (BDFSpec,GBDFSpec,GalerkinSpec,BDF_COEFFICIENTS,dense_operators,
    semidiscrete_reference,make_spec,spec_from_dict,register_method)
from pde_agent.method_sources import source_for_spec
from pde_agent.problem import HeatProblem
from pde_agent.validation import evaluate
from pde_agent.execution import execute
from pde_agent.exporting import export_solver
from pde_agent.workflow import agent_run


class MethodExpansionTests(unittest.TestCase):
    def test_failed_method_check_stops_misleading_convergence_analysis(self):
        with self.assertRaises(MethodFidelityError) as caught:
            evaluate(source_for_spec(ThetaSpec(.5)),HeatProblem(),method_spec=BDFSpec(2))
        self.assertTrue(any(not check['passed'] for check in caught.exception.checks))

    def test_modified_standard_coefficients_cannot_be_silently_ignored(self):
        data=BDFSpec(2).to_dict()
        data['coefficients_newest_first']=[1.5,-2.,.6]
        with self.assertRaises(ValueError): spec_from_dict(data)
        data=GBDFSpec(3).to_dict(); data['nu']=3
        with self.assertRaises(ValueError): spec_from_dict(data)

    def test_bdf_coefficients_satisfy_polynomial_moments(self):
        for k,coefficients in BDF_COEFFICIENTS.items():
            nodes=-np.arange(k+1,dtype=float)
            for power in range(k+1):
                self.assertAlmostEqual(float(np.dot(coefficients,nodes**power)),float(power==1),delta=1e-9)

    def test_bdf_startup_order_is_explicit(self):
        self.assertEqual(BDFSpec(2).startup,'backward-euler')
        self.assertEqual(BDFSpec(6).startup,'extrapolated-euler')
        self.assertEqual(BDFSpec(6).time_order,6)
        self.assertEqual(BDFSpec(6,'backward-euler').time_order,2)
        for k in (0,7,True):
            with self.assertRaises(ValueError): BDFSpec(k)

    def test_bdf2_and_high_order_sources_match_independent_reference(self):
        for spec in (BDFSpec(2),BDFSpec(6)):
            self.assertTrue(all(c['passed'] for c in check_fidelity(source_for_spec(spec),spec)))

    def test_wrong_history_and_startup_are_detected(self):
        spec=BDFSpec(3)
        code=source_for_spec(spec)
        bad=code.replace('history[-j]','history[-1]')
        self.assertTrue(any(not c['passed'] for c in check_fidelity(bad,spec)))
        bad=code.replace("STARTUP = 'extrapolated-euler'","STARTUP = 'backward-euler'")
        self.assertTrue(any(not c['passed'] for c in check_fidelity(bad,spec)))

    def test_fd_is_not_accepted_as_consistent_mass_fem(self):
        spec=GalerkinSpec('fem-p1',ThetaSpec(.5))
        self.assertTrue(all(c['passed'] for c in check_fidelity(source_for_spec(spec),spec)))
        self.assertTrue(any(not c['passed'] for c in check_fidelity(source_for_spec(ThetaSpec(.5)),spec)))

    def test_spectral_time_discretization_matches_galerkin_reference(self):
        spec=GalerkinSpec('sine-galerkin',BDFSpec(2))
        self.assertTrue(all(c['passed'] for c in check_fidelity(source_for_spec(spec),spec)))

    def test_fem_semidiscrete_reference_against_matrix_exponential(self):
        p=HeatProblem(alpha=.7,length=1.3,final_time=.11,mode=2,source_kind='manufactured')
        nx=12
        mass,stiffness,initial,force=dense_operators(p,nx,'fem-p1')
        generator=-p.alpha*np.linalg.solve(mass,stiffness)
        eigenvalues,vectors=np.linalg.eigh(generator)
        q=vectors.T@np.linalg.solve(mass,force)
        decay=np.exp(eigenvalues*p.final_time)
        exact=vectors@(decay*(vectors.T@initial)+q*(np.exp(-p.final_time)-decay)/(-eigenvalues-1))
        np.testing.assert_allclose(semidiscrete_reference(p,nx,'fem-p1')[1:-1],exact,atol=2e-13)

    def test_gbdf_bvm_reference_and_causal_bdf_are_distinguished(self):
        spec=GBDFSpec(3)
        self.assertTrue(all(c['passed'] for c in check_fidelity(source_for_spec(spec),spec)))
        self.assertTrue(any(not c['passed'] for c in check_fidelity(source_for_spec(BDFSpec(3)),spec)))

    def test_gbdf_invalid_grid_does_not_call_api(self):
        class Client:
            model='fake'
            def generate(self,*args): raise AssertionError('must not call model')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'256'):
                agent_run(Client(),HeatProblem(),'需求','方法',dt=.0001,method_spec=GBDFSpec(3),output=Path(tmp)/'run')
            self.assertFalse((Path(tmp)/'run').exists())

    def test_serialized_specs_and_extension_registration(self):
        for spec in (BDFSpec(5),GBDFSpec(4),GalerkinSpec('fem-p1',BDFSpec(3)),GalerkinSpec('sine-galerkin',GBDFSpec(3))):
            self.assertEqual(spec_from_dict(spec.to_dict()).to_dict(),spec.to_dict())
        family='test-explicit-registration'
        register_method(family,lambda data: ThetaSpec(data['weight']))
        self.assertEqual(spec_from_dict({'family':family,'weight':.7}).theta,.7)
        with self.assertRaises(ValueError): register_method(family,lambda data: None)
        with self.assertRaises(ValueError): spec_from_dict({'family':'WBDF-undefined'})

    def test_spectral_does_not_fabricate_space_order(self):
        spec=GalerkinSpec('sine-galerkin',ThetaSpec(.5))
        result=evaluate(source_for_spec(spec),HeatProblem(),method_spec=spec)
        self.assertTrue(result['passed'])
        self.assertEqual(result['space'],[])
        self.assertAlmostEqual(result['time'][-1]['observed_order'],2,delta=.05)

    def test_bdf4_empirical_order(self):
        spec=BDFSpec(4)
        result=evaluate(source_for_spec(spec),HeatProblem(),method_spec=spec)
        self.assertTrue(result['passed'],result['checks'])
        self.assertAlmostEqual(result['time'][-1]['observed_order'],4,delta=.2)

    def test_exported_fem_uses_same_function_l2_error(self):
        spec=GalerkinSpec('fem-p1',ThetaSpec(.5))
        code=source_for_spec(spec)
        p=HeatProblem()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=root/'run'; run.mkdir()
            result=evaluate(code,p,method_spec=spec,convergence=False)
            (run/'solver.py').write_text(code,encoding='utf-8')
            (run/'results.json').write_text(json.dumps(result),encoding='utf-8')
            target=export_solver(run,root/'export')
            proc=subprocess.run([sys.executable,str(target/'run_solver.py')],capture_output=True,text=True,timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr)
            measured=json.loads((target/'measured_errors.json').read_text())
            self.assertAlmostEqual(measured['l2'],result['single']['l2'],delta=1e-13)
