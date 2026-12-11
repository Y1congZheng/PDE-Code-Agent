# GitHub PDE 程序参考清单

检索日期：2026-11-20。以下为已实际查看的参考项目；提交号通过 GitHub 远端 HEAD 核对，用于锁定后续查阅范围。它们不是本项目作者的原创成果。

当前只参考公式、架构与验证思路，没有把这些仓库的源码复制进项目，也没有声称已安装或运行这些外部求解器。离线基线是本项目单独编写的 NumPy 实现；其数值格式属于经典方法。

## 1. py-pde：优先参考的有限差分求解器

- 仓库：https://github.com/zwicker-group/py-pde
- 阅读文件：[diffusion.py](https://github.com/zwicker-group/py-pde/blob/master/pde/pdes/diffusion.py)
- 记录提交：`6f00ad04cda2bdc9997cb537f9d7532937d596bb`
- [许可证](https://github.com/zwicker-group/py-pde/blob/master/LICENSE)：MIT。
- 已核对的结构：扩散演化率由 diffusivity 与带边界条件的 Laplace 算子组合而成；方程、空间算子与求解后端分离。
- 本项目用途：学习如何将方程定义与执行后端分开；后续可作为独立外部参考求解器。
- 比较注意：应先对齐网格节点/单元中心、边界定义、时间积分器与误差采样位置，不能把不同离散结果的差异直接算成代码错误。

## 2. FiPy：显式、隐式和 Crank–Nicolson 的一维扩散示例

- 仓库：https://github.com/usnistgov/fipy
- 阅读文件：[examples/diffusion/mesh1D.py](https://github.com/usnistgov/fipy/blob/master/examples/diffusion/mesh1D.py)
- 记录提交：`5a5ac4b187c06173235ab15ead3c9440d6f20ee2`
- [使用条款](https://github.com/usnistgov/fipy/blob/master/LICENSE.rst)：NIST Terms of Use，分发副本需遵守原通知与免责声明要求。
- 已核对内容：一维扩散边界条件、显式步长限制、隐式时间推进、CN 组合及与解析解比较。
- 本项目用途：核对 FTCS 的 `dt<=h²/(2*alpha)` 限制，参考“同一问题比较不同时间格式”的教学与实验设计。
- 比较注意：FiPy 采用有限体积框架，示例使用单元中心值；本项目采用含端点的有限差分节点值。两者不能在未对齐位置与离散约定时逐元素比较。

## 3. FEniCSx / DOLFINx 教程：制造解与热方程验证

- 仓库：https://github.com/jorgensd/dolfinx-tutorial
- 阅读文件：[heat_equation.md](https://github.com/jorgensd/dolfinx-tutorial/blob/main/chapter2/heat_equation.md)、[heat_code.py](https://github.com/jorgensd/dolfinx-tutorial/blob/main/chapter2/heat_code.py)
- 记录提交：`024c2f9ebd6d2801419dda2612a530e144e8479d`
- 来源作者：Jørgen S. Dokken；热方程推导页还列出 Anders Logg、Hans Petter Langtangen。
- 当前未复制代码，暂未确认整个教程的统一许可；未来复用须检查对应版本、文件和文档的许可说明。
- 已核对内容：后向 Euler 时间离散、有限元弱形式、通过指定解析解反推源项和初边值的制造解方法。
- 本项目用途：加强独立验证；当前增加了含源项的制造解算例，帮助发现漏写源项等错误。
- 初期无需引入其 MPI/PETSc/有限元环境，避免让第一版的安装与学习范围过大。

## 4. PDEBench：后续扩展测试问题，而非直接套用其分数

- 仓库：https://github.com/pdebench/PDEBench
- 记录提交：`4ff3e3a4aa1561721b5571fa3a048a0a463e0568`
- 仓库说明：科学机器学习 PDE 基准，含数据生成、下载与模型评估代码。
- 许可：仓库声明 MIT（另有说明的部分除外）；数据与具体组件复用时另查对应条款。
- 本项目用途：后续借鉴不同方程、参数、初边值的任务组织方式。
- 比较注意：其核心不是“LLM 根据方法说明生成代码”的基准；我们需要单独定义代码生成成功率、方法忠实性、验证与修复效果，不能直接把 PDEBench 成绩当成本项目成绩。

## 当前采用的路线

先用可读的 NumPy 求解器验证经典方法与误差口径；参考成熟项目改进结构和测试。只有在网格、方程与方法对齐后，才添加外部求解器的交叉验证。后续所有实际复制或改写的第三方代码都应记录文件、固定版本、许可证与改动。
