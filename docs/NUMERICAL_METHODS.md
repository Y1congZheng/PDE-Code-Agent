# 新增数值方法与扩展接口（v0.4）

当前仍求解一维常系数热方程，采用零Dirichlet边界和内置正弦初值/源项。时间与空间离散现在可以独立组合。

| 类型 | 已实现 | 说明 |
|---|---|---|
| 时间 | theta格式 | 原有FTCS、CN、后向Euler等 |
| 时间 | BDF1～BDF6 | 固定步长，保留历史层，启动方式明确 |
| 时间 | GBDF-BVM 1～6阶 | 文献中的时间边值版本，含初末附加公式；最多256个时间区间 |
| 空间 | 有限差分 | 二阶三点中心格式 |
| 空间 | P1 Galerkin有限元 | 均匀网格、连续分片线性基、一致质量矩阵、精确正弦载荷 |
| 空间 | 正弦谱Galerkin | 零边界正弦基，模态时间积分后重构 |
| 待定义 | WBDF | 未选定唯一的权重与系数定义，不提供未经确认的默认公式；扩展入口保留 |

## 界面操作

双击 `start_gui.cmd`。在方法示例中可选择BDF1～6、GBDF3～6、P1有限元+CN或正弦谱+CN。

“时间规格”选择theta、BDF或GBDF；BDF/GBDF阶数范围1～6。“空间离散”可以独立选择finite-difference、fem-p1或sine-galerkin，因此可以组合有限元+BDF、谱方法+BDF等。

方法说明与独立规格必须一致。任意修改说明后，记得同步选择目标格式；有冲突时模型应询问，不能偷偷替换。

## 命令行示例

```powershell
python -m pde_agent baseline --method bdf2
python -m pde_agent baseline --method bdf6
python -m pde_agent baseline --bdf-order 3 --spatial fem-p1
python -m pde_agent baseline --theta 0.5 --spatial sine-galerkin
python -m pde_agent baseline --method gbdf3
python -m pde_agent generate --method-file methods/bdf3.txt --bdf-order 3 --verify
python -m pde_agent generate --method-file methods/fem-p1.txt --spatial fem-p1 --theta 0.5 --verify
```

可用 `--spec-file methods/specs/fem-bdf2.json` 读取完整JSON规格，不能与显式时间/空间参数混用。原API响应重放工具也支持BDF、GBDF和Galerkin规格；不传参数时可从原请求恢复独立规格。

## BDF的启动与阶数

使用最新层在前的系数：`sum(a_j*u[n-j])=dt*F(t_n,u[n])`。例如BDF2为 `[3/2,-2,1/2]`，不是把同一旧时间层代入所有历史项。

BDF1～2默认逐步后向Euler启动；BDF3～6默认使用隐式Euler子步外推产生足够高阶的启动值，不直接用解析解填充历史层。`--startup backward-euler`可用于比较启动误差，但高阶BDF采用这个低阶启动时，整体预期阶数最多为2。报告同时保留形式阶数与启动方式，不把降阶隐藏起来。

离线基线实测的最终时间经验阶约为：BDF1 0.99884、BDF2 2.00170、BDF3 3.05155、BDF4 4.05977、BDF5 5.07659、BDF6 6.08564。这是当前算例的经验结果，不是严格收敛性证明。

## Galerkin有限元

对均匀网格P1基函数，内部一致质量矩阵M对角为2h/3、次对角为h/6；刚度矩阵K对角为2/h、次对角为-1/h。求解 `M*u'=-alpha*K*u+F`，没有质量集总，也没有改成有限差分。

初值使用节点插值。正弦源项载荷在基线中用精确积分公式计算，独立参考用16点Gauss积分验证。L2误差为分片线性函数与连续解析解的6点Gauss求积误差；时间实验使用匹配的半离散参考和一致质量范数。节点L∞另行报告。

P1有限元+CN基线的空间/时间经验阶约为1.99745/2.00000；P1有限元+BDF2约为1.99736/2.00172。

## 正弦谱Galerkin

基函数为sin(j*pi*x/L)，j=1,...,nx-1，质量和刚度矩阵在模态空间对角化。先按指定时间格式演化系数，再在nx+1个节点重构。

当前初值和源项都是可表示的单个正弦模态，因此空间截断误差不能用来拟合非零的空间收敛率。系统明确跳过空间阶曲线，不把时间误差或舍入误差当作谱收敛证据。若要研究谱收敛，需要增加具有非零高频尾部的初值及独立参考问题。

## GBDF采用的具体版本

采用Brugnano/Trigiante的边值方法定义，k阶时nu=floor((k+2)/2)。主区间每行使用n-nu到n+k-nu的k+1个节点；靠近初端和末端的行使用相应首/末k+1节点的一阶导数插值公式闭合。最终时间层是未知量，不要求用户提供最终解，也不用解析解充当末端边界。

来源：[Boundary Value Methods for the numerical approximation of ordinary differential equations](https://web.math.unifi.it/users/brugnano/papers/LNCS_1196_%281997%29_78-89.pdf)，第3.1节。其他文献中的广义、分数阶或修改版GBDF不能自动视为同一格式。

当前使用均匀空间算子的正弦模态对角化与稠密时间系统，限制阶数<=nt<=256。独立参考对小问题直接组装全空间/时间块矩阵，避免同一路径自证。GBDF3基线实测空间阶约2.00037、时间阶约2.88629，随加密趋近3。

## 真实模型结果与边界

本轮Flash生成BDF3时首轮未正确处理历史层和主矩阵，被数值检查拒绝，反馈后通过。P1有限元+BDF2及正弦谱+CN首轮通过。

GBDF的手写基线已经通过独立格式、误差和收敛检查；Flash自动生成的GBDF在最多4次生成/续修复后仍未通过，失败记录保留。界面可以运行已验证的离线GBDF基线，但不能把当前模型生成的GBDF代码当作可靠结果。

原始扩展实验：`outputs/20261120-215315-method-expansion-2f2204/`。GBDF续修复：`outputs/20261120-215611-agent-b389c3/`。没有改写失败为成功，也没有额外打包阶段存档。

## 后续添加WBDF或其他方法

`pde_agent.methods.register_method(family,factory)`为显式注册入口，JSON只描述参数，不会自动导入或执行外部Python代码。注册必须由项目开发者在可信代码中完成。

新方法规格应提供：

- `to_dict()`：唯一family、参数、expected_space_order与expected_time_order。
- `time_order`及`prompt_instruction()`：实际期望阶数、完整公式和启动/闭合要求。
- `build_source()`：可独立运行的参考求解器源码。
- `reference(problem,nx,nt)`：独立的小网格参考，用于方法忠实性检查。
- 必要时提供`semidiscrete_reference(problem,nx)`，避免套用错误空间算子的时间参考。

然后调用 `register_method('wbdf-具体文献版本', factory)`。命令行内置族已支持JSON加载；自定义族需要先在项目入口显式导入注册模块。

修改标准BDF的预置系数、添加未定义weights，或更改当前GBDF的nu/闭合方式，会明确报错，不会静默忽略参数。自定义加权方法必须有单独的方法族和独立参考。WBDF还需要明确权重位置、系数、评价时间点、启动步骤及适用条件；有这些公式后即可沿此入口加入。
