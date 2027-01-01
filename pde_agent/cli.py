import argparse
import json
from pathlib import Path
import sys
from .baseline import METHOD_THETA
from .model import make_client as DeepSeekClient
from .problem import HeatProblem
from .workflow import agent_run, baseline_run, verify_run
from .methods import make_spec


def main(argv=None):
    parser = argparse.ArgumentParser(description="PDE 代码生成与数值验证助手（独立课程项目）")
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("gui", help="打开本地桌面界面")
    from .poisson import CASES, SPACES
    poisson = subs.add_parser("poisson", help="二维 Poisson 空间离散与离线验证")
    poisson.add_argument("--spatial", choices=tuple(SPACES), default="finite-difference")
    poisson.add_argument("--matlab", type=Path, help="仅生成内置参考方法的 .m 文件")
    poisson.add_argument("--case", choices=tuple(CASES), default="mixed")
    poisson.add_argument("--nx", type=int, default=12)
    poisson.add_argument("--ny", type=int, default=16)
    poisson.add_argument("--lx", type=float, default=1.5)
    poisson.add_argument("--ly", type=float, default=1.)
    poisson.add_argument("--code", type=Path, help="可信的本地 Python 求解器")
    poisson.add_argument("--output", help="新实验目录")
    spatial = subs.add_parser("compare-spatial", help="离线对比三种二维空间方法")
    spatial.add_argument("--case", choices=tuple(CASES), default="smooth")
    spatial.add_argument("--nx", type=int, default=8)
    spatial.add_argument("--ny", type=int, default=10)
    spatial.add_argument("--lx", type=float, default=1.5)
    spatial.add_argument("--ly", type=float, default=1.)
    spatial.add_argument("--output", help="新实验目录")
    comparison=subs.add_parser('compare',help='配对比较直接生成与测试反馈修复')
    comparison.add_argument('--kind',choices=('pde','humaneval'),default='pde')
    comparison.add_argument('--model',default=None)
    comparison.add_argument('--budget',type=int,default=40)
    comparison.add_argument('--limit',type=int)
    comparison.add_argument('--output')
    testgen=subs.add_parser('generate-tests',help='生成独立方法单元测试，并检验参考或用户程序')
    testgen.add_argument('--method-file',type=Path,required=True)
    testgen.add_argument('--spec-file',type=Path,required=True)
    testgen.add_argument('--code',type=Path)
    testgen.add_argument('--model',default=None)
    testgen.add_argument('--output')
    benchmark = subs.add_parser("benchmark", help="运行阶段2方法忠实性/受控修复小测试集")
    benchmark.add_argument("--model", default=None)
    benchmark.add_argument("--offline", action="store_true", help="仅检测人工植入错误，不调用模型")
    benchmark.add_argument("--output")
    evaluation = subs.add_parser("evaluate", help="批量评测首次生成/反馈修复与保留探针")
    evaluation.add_argument("--model", default=None)
    evaluation.add_argument("--max-calls", type=int, default=8)
    evaluation.add_argument("--output")
    export = subs.add_parser("export", help="导出不依赖本项目的数值求解程序")
    export.add_argument("--run", type=Path, required=True)
    export.add_argument("--destination", type=Path, required=True, help="新的导出目录，不覆盖现有文件夹")
    code_bench = subs.add_parser("code-benchmark", help="运行固定3题官方HumanEval抽样")
    code_bench.add_argument("--model", default=None)
    code_bench.add_argument("--output")
    code_bench.add_argument("--replay", type=Path, help="重放已有抽样结果，不调用模型")
    for command in ("baseline", "generate", "verify", "matlab"):
        sub = subs.add_parser(command)
        sub.add_argument("--alpha", type=float, default=1.0)
        sub.add_argument("--length", type=float, default=1.0)
        sub.add_argument("--final-time", type=float, default=0.1)
        sub.add_argument("--mode", type=int, default=1)
        sub.add_argument("--source-kind", choices=("decay", "manufactured"), default="decay")
        sub.add_argument("--nx", type=int, default=32)
        sub.add_argument("--dt", type=float, default=0.001)
        if command == "matlab":
            sub.add_argument("--output", required=True, type=Path, help="新建的热方程 .m 文件")
            sub.add_argument("--no-plots", action="store_true")
        else:
            sub.add_argument("--output", help="新的输出目录，已存在的目录不会被覆盖")
            sub.add_argument("--quick", action="store_true", help="跳过收敛阶实验，仅运行基本数值检查")
            sub.add_argument("--no-pointwise-error",action="store_true",help="不绘制终止时刻点态误差图")
            sub.add_argument("--no-convergence-plot",action="store_true",help="不绘制收敛曲线，仍执行收敛试验并保存表格")
        time_group = sub.add_mutually_exclusive_group()
        time_group.add_argument("--theta", type=float, help="独立指定theta时间格式")
        time_group.add_argument("--bdf-order", type=int, choices=range(1,7), help="独立指定固定步长BDF阶数1..6")
        time_group.add_argument("--gbdf-order", type=int, choices=range(1,7), help="独立指定GBDF-BVM阶数，时间步数上限256")
        sub.add_argument("--startup", choices=("backward-euler","extrapolated-euler"), help="BDF启动方式；高阶默认外推隐式Euler")
        sub.add_argument("--spatial", choices=("finite-difference","fem-p1","sine-galerkin"), default="finite-difference")
        sub.add_argument("--spec-file",type=Path,help="读取已注册方法的JSON规格，与时间/空间参数不能混用")
        if command == "baseline":
            sub.add_argument("--method", choices=list(METHOD_THETA)+[f"bdf{k}" for k in range(1,7)]+[f"gbdf{k}" for k in range(1,7)]+["fem-p1","sine-galerkin"], default="crank-nicolson")
        if command == "generate":
            sub.add_argument("--description", default="求解一维热方程，并验证指定方法的误差和收敛阶。")
            sub.add_argument("--method-file", type=Path, required=True, help="UTF-8 方法说明文件")
            sub.add_argument("--input-format",choices=("auto","plain","tex"),default="auto",help="方法说明格式，支持TeX原文")
            sub.add_argument("--model", help="例如 deepseek-flash 或 deepseek-v4-pro")
            sub.add_argument("--verify", action="store_true", help="对生成代码执行本地数值验证")
            sub.add_argument("--repairs", type=int, default=1)
        if command == "verify":
            sub.add_argument("--code", type=Path, required=True)
            sub.add_argument("--space-order", type=float, default=None)
            sub.add_argument("--time-order", type=float, default=None)
            sub.add_argument("--spatial-operator", choices=("centered-second", "other", "unknown"), default="unknown")
    args = parser.parse_args(argv)
    if args.command == "gui":
        from .gui import launch
        launch()
        return 0
    try:
        if args.command == "compare-spatial":
            from .poisson import PoissonProblem
            from .spatial_comparison import compare_spatial
            folder, result = compare_spatial(PoissonProblem(args.lx, args.ly, args.nx, args.ny, args.case), args.output)
            print(json.dumps({"output": str(folder.resolve()), "passed": result["passed"],
                              "api_calls": 0, "methods": {k: v["passed"] for k,v in result["runs"].items()}}))
            return 0 if result["passed"] else 2
        if args.command == "poisson":
            from .poisson import PoissonProblem, poisson_run
            problem = PoissonProblem(args.lx, args.ly, args.nx, args.ny, args.case, args.spatial)
            if args.matlab:
                if args.code or args.output:
                    raise ValueError("--matlab 仅生成内置方法脚本，不能与 --code 或 --output 混用。")
                from .matlab import poisson_matlab, save_matlab
                print(save_matlab(args.matlab, poisson_matlab(problem)).resolve())
                return 0
            code = args.code.read_text(encoding="utf-8-sig") if args.code else None
            folder, result = poisson_run(problem, code, args.output)
            print(json.dumps({"output": str(folder.resolve()), "passed": result["passed"],
                              "diagnosis": result.get("diagnosis"), "rows": result["rows"]}, ensure_ascii=False))
            return 0 if result["passed"] else 2
        if args.command=='generate-tests':
            from .generated_tests import generate_test_run
            from .methods import spec_from_dict
            spec=spec_from_dict(json.loads(args.spec_file.read_text(encoding='utf-8-sig')))
            folder,result=generate_test_run(DeepSeekClient(model=args.model),spec,args.method_file.read_text(encoding='utf-8-sig'),
                    args.code.read_text(encoding='utf-8-sig') if args.code else None,args.output)
            print(json.dumps({'output':str(folder),'passed':result['passed']},ensure_ascii=False))
            return 0 if result['passed'] else 2
        if args.command=='compare':
            from .comparison import run_comparison
            folder,result=run_comparison(args.kind,args.model,args.budget,args.output,limit=args.limit)
            print(json.dumps({'output':str(folder),'metrics':result['metrics']},ensure_ascii=False))
            return 0 if all(t.get('passed') for t in result['tasks']) else 2
        if args.command == "code-benchmark":
            from .code_benchmark import run_code_benchmark, replay_code_benchmark
            folder, result = replay_code_benchmark(args.replay) if args.replay else run_code_benchmark(args.model, args.output)
            print(json.dumps({"output": str(folder), "passed": result["passed"], "total": result["total"]}, ensure_ascii=False))
            return 0
        if args.command == "export":
            from .exporting import export_solver
            folder = export_solver(args.run, args.destination)
            print(str(folder.resolve()))
            return 0
        if args.command == "evaluate":
            from .evaluation import run_evaluation
            folder, result = run_evaluation(model=args.model, max_calls=args.max_calls, output=args.output)
            print(json.dumps({"output": str(folder), "metrics": result["metrics"]}, ensure_ascii=False))
            return 0
        if args.command == "benchmark":
            from .benchmark import run_benchmark
            folder, result = run_benchmark(model=args.model, offline=args.offline, output=args.output, log=print)
            print(json.dumps({"output": str(folder), "summary": result["metrics"]}, ensure_ascii=False))
            return 0 if result["passed"] else 2
        problem = HeatProblem(args.alpha, args.length, args.final_time, args.mode, args.source_kind)
        bdf_order = args.bdf_order
        gbdf_order = args.gbdf_order
        spatial = args.spatial
        if args.command == "baseline" and args.method in ("fem-p1","sine-galerkin") and spatial == "finite-difference":
            spatial = args.method
        if args.command == "baseline" and args.method.startswith("bdf") and bdf_order is None:
            bdf_order = int(args.method[3:])
        if args.command == "baseline" and args.method.startswith("gbdf") and gbdf_order is None:
            gbdf_order = int(args.method[4:])
        if args.spec_file:
            if any(value is not None for value in (args.theta,args.bdf_order,args.gbdf_order,args.startup)) or args.spatial != "finite-difference":
                raise ValueError("--spec-file不能与显式时间/空间参数混用。")
            from .methods import spec_from_dict
            spec = spec_from_dict(json.loads(args.spec_file.read_text(encoding="utf-8-sig")))
        else:
            spec = make_spec(args.theta,bdf_order,args.startup,spatial,gbdf_order=gbdf_order)
        if args.command == "matlab":
            from .matlab import heat_matlab, save_matlab
            print(save_matlab(args.output, heat_matlab(problem, args.nx, args.dt, spec, not args.no_plots)).resolve())
            return 0
        plot_options={'pointwise_error':not args.no_pointwise_error,'convergence':not args.no_convergence_plot}
        if args.command == "baseline":
            folder, result = baseline_run(problem, args.method, args.nx, args.dt, args.output, not args.quick, method_spec=spec,plot_options=plot_options)
            passed = result["passed"]
        elif args.command == "generate":
            client = DeepSeekClient(model=args.model)
            folder, result = agent_run(client, problem, args.description,
                  args.method_file.read_text(encoding="utf-8-sig"), args.nx, args.dt,
                  args.repairs, args.verify, args.output, not args.quick, log=print, method_spec=spec,input_format=args.input_format,plot_options=plot_options)
            passed = result["status"] in ("passed", "generated_not_executed")
        else:
            code = args.code.read_text(encoding="utf-8-sig")
            folder, result = verify_run(code, problem, args.nx, args.dt, method_spec=spec,
                        output=args.output, convergence=not args.quick, space_order=args.space_order,
                        time_order=args.time_order, spatial_operator=args.spatial_operator, plot_options=plot_options)
            if result.get("diagnosis"):
                print(result["diagnosis"])
            passed = result["passed"]
        print(json.dumps({"output": str(folder.resolve()), "passed": passed}, ensure_ascii=False))
        return 0 if passed else 2
    except (ValueError, OSError, SyntaxError) as exc:
        print("运行失败：" + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
