from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
from pde_agent.ui import create_root,change_font
from pde_agent.gui import App
from pde_agent.viewer import ResultViewer

ROOT=Path(__file__).resolve().parents[1]


class ReadableInterfaceTests(unittest.TestCase):
    def test_offline_repair_demo_includes_diagnosis_diff_and_tables(self):
        from pde_agent.workflow import replay_example
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen") as network:
            folder, summary = replay_example("Flash-fem_bdf2", output=Path(tmp)/"demo", log=lambda _: None)
            network.assert_not_called()
            self.assertFalse(summary["original"]["passed"])
            self.assertTrue(summary["corrected"]["passed"])
            view=ResultViewer(self.root, folder)
            self.assertEqual(view.selection.get(), "attempt-02")
            details=view.texts["诊断与修复"].get("1.0","end")
            self.assertIn("首次完整 BDF", details)
            self.assertIn("a0 * diag_M", details)
            self.assertTrue(view.report_panel.tables["time"].get_children())
            view.destroy()

    def test_local_cancel_does_not_access_model(self):
        app=App(self.root)
        with patch("pde_agent.gui.DeepSeekClient") as model, patch("pde_agent.gui.filedialog.askopenfilename",return_value=""):
            app.start("local")
            model.assert_not_called()
        self.assertFalse(app.busy)

    def test_failure_opens_diagnostic_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/"diagnosis.txt").write_text("数组下标越界",encoding="utf-8")
            (folder/"failure.json").write_text('{"checks":[]}',encoding="utf-8")
            view=ResultViewer(self.root,folder)
            self.assertEqual(view.notebook.tab(view.notebook.select(),"text"),"诊断与修复")
            self.assertIn("数组下标越界",view.texts["诊断与修复"].get("1.0","end"))
            view.destroy()

    def setUp(self):
        self.root=create_root()
        self.root.withdraw()
        self.root.update_idletasks()

    def tearDown(self):
        self.root.update_idletasks()
        self.root.destroy()

    def test_font_zoom_keeps_user_method_and_parameters(self):
        app=App(self.root)
        app.preset.set('BDF3')
        app.load_preset()
        app.fields['dt'].set('0.0007')
        before=app.method_text.get('1.0','end')
        with tempfile.TemporaryDirectory() as tmp,patch('pde_agent.ui.PREFERENCES',Path(tmp)/'ui.json'):
            change_font(self.root,1)
            self.assertEqual(app.method_text.get('1.0','end'),before)
            self.assertEqual(app.fields['dt'].get(),'0.0007')
            self.assertEqual(self.root.pde_fonts['body'].actual('size'),self.root.pde_font_size.get())
            self.assertTrue((Path(tmp)/'ui.json').is_file())

    def test_result_images_support_full_resolution_and_resize(self):
        view=ResultViewer(self.root,ROOT/'checkpoints/stage-01/experiments/flash-cn')
        view.withdraw()
        source_width=view.plot_sources[0][1].width
        self.assertLessEqual(view.images[0].width(),source_width)
        view.plot_mode.set('original')
        view.render_plots()
        self.assertEqual(view.images[0].width(),source_width)
        self.assertTrue(view.code_value)
        self.assertTrue(view.checks.get_children())
        view.destroy()

    def test_native_dpi_and_existing_method_presets(self):
        if self.root.tk.call('tk','windowingsystem')=='win32':
            self.assertIn(self.root.dpi_awareness,('per-monitor-v2','per-monitor','system-aware','already-aware'))
        app=App(self.root)
        for name in ('BDF6','GBDF3','P1有限元 + CN','正弦谱 + CN'):
            app.preset.set(name)
            app.load_preset()
            self.assertTrue(app.method_text.get('1.0','end').strip())
        self.assertEqual(app.spatial.get(),'sine-galerkin')

    def test_tex_import_and_save_preserve_original_text(self):
        app=App(self.root)
        raw='  '+r'\[\frac{u^{n+1}-u^n}{\Delta t}=\Delta u^{n+1}\]'+'\n'
        with tempfile.TemporaryDirectory() as tmp:
            original=Path(tmp)/'method.tex'; original.write_text(raw,encoding='utf-8')
            with patch('pde_agent.gui.filedialog.askopenfilename',return_value=str(original)):
                app.load_method()
            self.assertEqual(app.input_format.get(),'tex')
            self.assertEqual(app.method_text.get('1.0','end-1c'),raw)
            saved=Path(tmp)/'saved.tex'
            with patch('pde_agent.gui.filedialog.asksaveasfilename',return_value=str(saved)):
                app.save_method()
            self.assertEqual(saved.read_text(encoding='utf-8'),raw)
        app.preset.set('TeX示例：CN'); app.load_preset()
        self.assertEqual(app.input_format.get(),'tex')

    def test_numeric_tables_and_redraw_do_not_mutate_old_results(self):
        folder=ROOT/'checkpoints/stage-01/experiments/flash-cn'
        original=folder/'attempt-01/results.json'
        before=original.read_bytes()
        result=json.loads(before)
        view=ResultViewer(self.root,folder); view.withdraw()
        table=view.report_panel.tables['space']
        self.assertEqual(len(table.get_children()),len(result['space']))
        self.assertEqual(str(table.column('l2','anchor')),'e')
        self.assertEqual(str(table.item(table.get_children()[0],'values')[4]),f"{result['space'][0]['l2']:.6e}")
        view.pointwise_error.set(True); view.convergence_plot.set(False)
        with tempfile.TemporaryDirectory() as tmp,patch('pde_agent.viewer.ROOT',Path(tmp)):
            view.redraw_plots()
            self.assertTrue((view.figure_dir/'pointwise_error.png').is_file())
            self.assertFalse((view.figure_dir/'convergence.png').exists())
            exported=Path(tmp)/'export.html'
            with patch('pde_agent.viewer.filedialog.asksaveasfilename',return_value=str(exported)):
                view.export_html()
            self.assertIn('data:image/png;base64,',exported.read_text(encoding='utf-8'))
        self.assertEqual(original.read_bytes(),before)
        view.destroy()
