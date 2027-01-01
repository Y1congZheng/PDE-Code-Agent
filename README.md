# PDE Code Agent：面向偏微分方程的代码生成与数值验证助手

《大模型原理与技术》2026 年课程，方向 05「智能软件工程」的独立项目原型。

## v0.8 终版 · 数值实验、AI 编程与实验记录

双击 `start_gui.cmd`。在「数值实验」预览解析解和检查网格。点击「空间方法对比」→「运行三种方法」，可在同一张表中对照五点差分、Q1 矩形有限元和双正弦伪谱法。双击表格行查看对应的独立诊断，或导出 HTML 和 CSV。命令行运行 `python -m pde_agent compare-spatial`。

[操作与复现](docs/ITERATION_V08.md) · [离线实测数据](docs/experiments/v08_comparison.json) · [课程要求对照](docs/REQUIREMENTS_ALIGNMENT.md)

![数值实验界面](submission/SX2608024-assets/v08-home.png)

## v0.7 空间离散与 MATLAB 代码生成

双击 `start_gui.cmd`，主界面选好时间积分和空间离散即可「生成 MATLAB 代码」。在「二维 Poisson」中可选择五点差分、Q1 矩形有限元或双正弦伪谱法，验证 Python 求解器，也能独立生成 MATLAB 脚本。离线生成使用内置方法和表单参数。

[操作指南、方法原理与复现](docs/ITERATION_V07.md) · [9 组空间算例、6 组错误替换及 33 组 MATLAB 对照](docs/experiments/v07_spatial.json)

## v0.6 二维 Poisson 离线验证

双击 `start_gui.cmd`，点“二维 Poisson” → “运行参考方法”。可验证本地 Python 文件，也可从聊天回答中粘贴可信代码。结果包括独立矩阵对照、边界与五点残差检查、空间收敛表、热力图及 HTML 报告。此窗口不调用模型 API。

[本轮操作与实验结果](docs/ITERATION_V06.md) · [离线评测数据](docs/experiments/v06_poisson.json)

```powershell
python -m pde_agent poisson
python scripts/evaluate_poisson.py
```

## v0.5 离线修复演示

双击 `start_gui.cmd`，在“离线修复演示”中选择“P1 有限元 + BDF2 · 递推矩阵”。程序会重跑两份已保存的代码。打开“诊断与修复”查看问题定位与代码差异，再打开“数值报告”看误差和收敛阶。整个演示无需 API。点击“验证本地代码”还可以检查自己的可信 Python 求解器。

本版增加了可见算例驱动的故障诊断、生成测试的覆盖补充和六个离线修复演示。详见[实验设计、结果与复现](docs/ITERATION_V05.md)。历史 Flash 和 Pro 的自动生成成绩保持原样。代码专用模型实测仍待完成。

[课程要求对照](docs/REQUIREMENTS_ALIGNMENT.md) · [v0.8 技术报告 PDF](submission/SX2608024-郑艺聪-05-Software-Engineering.pdf) · [报告正文与截图](submission/SX2608024-郑艺聪-05-Software-Engineering.md) · [独立代码仓库](https://github.com/Y1congZheng/PDE-Code-Agent)

## 目标与当前边界

用户描述 PDE 并指定离散格式，模型生成代码。应用在子进程中执行程序，检查初边值、误差和经验收敛阶。开启修复后，应用将失败依据、定位建议和可用的旧代码反馈给模型。

支持 θ 格式、BDF1～6、时间边值 GBDF、P1 Galerkin 有限元、正弦谱 Galerkin 和方法扩展注册接口。各方法的定义和限制见[数值方法说明](docs/NUMERICAL_METHODS.md)。

GUI支持粘贴/导入TeX方法说明，预设中有“TeX示例：CN”。结果改为原生表格，可复制或导出CSV；每次数值验证还输出带内嵌图片的 `report.html`。可独立选择点态误差与L²/L∞收敛曲线，也可使用旧结果直接重绘，无需再调用API。具体操作见 [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)。

实验报告初稿见 [`PROJECT_REPORT.md`](PROJECT_REPORT.md)，包含真实PDE评测、标准代码基准抽样、限制与复现方式，不是已经完成课程提交的声明。

原有在线生成流程针对一维常系数热方程 `u_t=alpha*u_xx+f`、区间 `[0,L]`、零 Dirichlet 边界、正弦初始条件。它不是已经训练好的专用大模型；方法说明通过上下文提供，不更新模型权重。

可接受用户提供的新方法说明，但不保证任意新格式都可实现。二维模块另有独立接口，验证矩形区域 Poisson 方程和 Dirichlet 边界下的三种空间离散。双正弦伪谱法要求每条边上的给定值为线性函数。模型信息不全时应列出缺失项；不得自行替换用户的方法。

## 快速开始（Windows）

使用 Python 3.11 或更高版本，并安装所需依赖。Windows 下可以双击以下文件。

- `start_gui.cmd`：本地桌面界面。
- `run_baseline.cmd`：运行无需 API 的手写 Crank–Nicolson 基线。

命令行从本目录运行：

```powershell
python -m pde_agent baseline
python -m pde_agent gui
python -m unittest discover -s tests -v
python -m pde_agent evaluate --model deepseek-flash --max-calls 8
python -m pde_agent code-benchmark --model deepseek-flash
```

如需独立安装依赖（不会修改其他项目）：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pde_agent baseline
```

命令行与 GUI 的功能独立，不需要额外启动网站服务。

GUI现可直接切换方法示例、选择正弦模态和有源/无源算例、保存自己的方法说明；实验完成后自动打开结果浏览器，查看各轮代码、方法理解、待补充信息、检查明细和图表，也可载入旧结果。

在结果浏览器点击“导出可运行项目”，可得到只依赖NumPy的求解程序和入口脚本。命令行等价用法：

```powershell
python -m pde_agent export --run outputs/某次实验/attempt-01 --destination outputs/my_standalone_solver
python outputs/my_standalone_solver/run_solver.py
```

导出目录必须是新目录；不会覆盖既有文件。导出的是单次数值计算程序，不包含完整Agent或API密钥。

## 配置 DeepSeek

复制 `.env.example` 为本目录下的 `.env`，填写自己的密钥：

```dotenv
DEEPSEEK_API_KEY=在本地填写真实密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_TIMEOUT=180
```

实际密钥不要放入报告、截图、Git 提交或聊天。.gitignore 已排除 `.env`。程序不会把密钥发送给数值执行进程。

2026-11-20 核对：[DeepSeek 官方文档](https://api-docs.deepseek.com/en/) 推荐 Flash 名称 `deepseek-flash`，兼容旧名 `deepseek-v4-flash`，Pro 名称为 `deepseek-v4-pro`。如果使用第三方平台，按平台提供的兼容接口地址与模型 ID 配置。每轮模型输出记录请求模型、响应模型和 token usage，便于比较实验。

仅生成代码、先人工查看：

```powershell
python -m pde_agent generate --method-file methods/crank_nicolson.txt
```

生成并执行数值检查；失败最多修复一次（最多调用模型两次，产生 API 费用）：

```powershell
python -m pde_agent generate --method-file methods/crank_nicolson.txt --verify --repairs 1
python -m pde_agent generate --method-file methods/user_theta_example.txt --model deepseek-v4-pro --verify
```

每次运行保存到一个新的 `outputs/时间-类型-编号/`，不覆盖旧实验。模型轮次另存 `attempt-01/`、`attempt-02/`，包括 `solver.py`、方法理解、假设、失败原因、数值结果与图表。`summary.json` 是整个模型实验的状态。

v0.2 可额外指定独立格式参数，避免模型通过自行更改方法或自报阶数绕过验证：

```powershell
python -m pde_agent generate --method-file methods/user_theta_example.txt --theta 0.65 --verify
python -m pde_agent benchmark --offline
python -m pde_agent benchmark --model deepseek-flash
```

`--theta` 只适用于二阶中心空间差分的 theta 格式族。用户给出的参数会固定验证器的期望阶数，并通过小网格单步/多步稠密矩阵独立对照。GUI 中也可填写“独立方法校验 θ”；留空时仅检查数值表现。其他新方法需扩展独立参考，不能用 theta 校验冒充。

`benchmark` 当前最多调用模型3次：两次修复人工故障、一次信息不足询问。它是开发用小测试集，不是通用成功率或模型排名基准。

已有模型响应可在不重新付费调用模型的情况下重放。脚本会读取相邻的原始 request.json，保存原响应、规范化响应和新的验证报告：

```powershell
python scripts/replay_response.py outputs/某次运行/attempt-01/model_response.json --theta 0.65
```

复查已有代码：

```powershell
python -m pde_agent verify --code outputs/某次运行/attempt-01/solver.py --space-order 2 --time-order 2 --spatial-operator centered-second
```

`--quick` 跳过收敛阶实验。FTCS 必须自行选择满足 `alpha*dt/h²<=0.5` 的参数，例如默认 nx=32 时使用 `--dt 0.0002`。程序会用 `nt=ceil(T/dt_requested)` 令实际 `dt=T/nt`，并在报告明确记录。

## 初学者阅读顺序

1. `docs/START_HERE.md`：问题、公式和学习路线。
2. `methods/crank_nicolson.txt`：把数值方法写成可执行说明的示例。
3. `pde_agent/baseline.py`：人工编写的参考求解器。
4. 先运行 baseline，阅读实际生成的 `report.md` 与两张图。
5. 配置模型，先“仅生成代码”，检查方法理解与实现，再“生成并验证”。

已检索的成熟 PDE 项目及参考用途见 [`docs/GITHUB_REFERENCES.md`](docs/GITHUB_REFERENCES.md)，包括 py-pde、FiPy、FEniCSx 教程和 PDEBench。

## 验证口径

- 解析解在验证器内独立计算；候选代码仅负责数值演化。
- 初始条件、零边界、第二正弦模态、非零源项算例均进行检查。
- L2 采用梯形求积，L∞ 为节点最大绝对误差。
- 空间实验采用 `dt=O(h³)`，并在最细网格将时间步减半检查污染比例。默认测试网格 8、16、32；细网格误差变化超过 10% 时不判定空间阶通过。
- 时间实验固定空间网格，使用二阶中心空间算子的半离散精确解；仅当候选声明该空间算子时启用。新空间格式必须另加对应参考，不能套用这个时间参考。
- 经验阶 `log(E_coarse/E_fine)/log(step_coarse/step_fine)`；误差接近舍入量级时不报告阶数。默认阶数容差 ±0.4，为课程原型启发式阈值。
- 网格加密不是收敛性定理证明；检查通过也不能单独证明候选代码忠实实现了用户的特定格式。需要人工核对、方法专用单步测试和更多留出算例。
- v0.2 已为 theta 格式增加独立单步/多步测试；这个有限算例检验仍不是任意输入下的方法等价证明。

## 执行边界

生成代码须符合 `solve(problem,nx,nt)` 接口，仅导入 NumPy/math。静态规则限制文件/网络/命令执行相关操作，执行子进程不传入 API 密钥，限制网格规模和超时。该机制不是操作系统级安全沙箱；只适合个人本地原型，不能直接开放为不可信用户上传代码的公共服务。公开部署前需引入容器或独立隔离执行服务。

## 课程任务与下一步

2026-11-30新增自动测试生成与配对消融实验。GUI底部“AI生成方法测试”由模型设计算例，独立数值参考生成期望值，导出并运行 `test_generated_method.py`。结果浏览器“自动测试”页查看计划与脚本。完整结果和适用边界见 [`docs/TESTING_COMPARISON.md`](docs/TESTING_COMPARISON.md)。

```powershell
python -m pde_agent compare --kind pde --model deepseek-flash --budget 24
python -m pde_agent compare --kind humaneval --model deepseek-flash --budget 60
python -m pde_agent generate-tests --method-file methods/fem-p1.txt --spec-file methods/specs/fem-bdf2.json
```

`compare`会调用API并逐任务保存报告，预算包括测试生成、首次代码生成与修复。HumanEval使用固定提交的前20题，自定义执行规则仍会限制候选代码，不是完整官方pass@k。PDE测试是“模型设计、应用编译断言”，并非让模型自由生成任意可执行测试程序。生成测试后可使用 `--code 用户solver.py` 检查指定程序；GUI默认运行参考程序以检查生成测试能否正确执行。

当前已有离线数值基线、DeepSeek 接口、代码执行与验证、修复循环、CLI 和本地桌面界面。真实模型表现必须在配置 API 后实测，不能用离线基线冒充。

后续还需：自定义 PDE 代码任务集及留出集、HumanEval/MBPP 等课程要求代码基准的适量实验、Flash/Pro 对比、直接生成/验证修复的消融实验、缺失信息与方法忠实性测试、完整案例截图和最终报告。使用自定义数值任务集不能默认替代题目要求的全部代码基准实验。

v0.3 已完成固定PDE任务及保留探针、Flash/Pro同任务试验、缺失信息/冲突测试，并加入官方HumanEval固定3题抽样及执行器校准。仍需扩大独立任务集与重复次数、补真实使用案例截图，并按课程最终模板完善报告。抽样结果不代表完整HumanEval榜单成绩。

课程依据：[2026 方向05](https://github.com/Y1congZheng/LLM-Course/blob/main/LLM-Course-Assignments-2026/05-Software-Engineering/README.md)。最终报告进入课程 fork 的 `LLM-Course-Assignments-2026/05-Software-Engineering/submissions/`；完整项目代码保持独立。

本项目的开发使用了 AI 辅助。报告中应如实区分人工基线、开发辅助、被评测模型生成的代码和实际运行结果。

v0.4可组合时间与空间方法，例如 `python -m pde_agent baseline --bdf-order 2 --spatial fem-p1`。WBDF未选定明确权重定义，暂不提供默认公式；其注册和独立验证入口已保留。当前可靠的Galerkin实现仍限定于一维均匀网格/正弦基，不是任意区域或二维有限元软件。
