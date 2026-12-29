PR标题：[作业05-SWE] SX2608024 郑艺聪 - AI软件开发助手-迭代4

## 第四次迭代（v0.7）

接续 [迭代1](https://github.com/CAI-testbooks/LLM-Course/pull/150)、[迭代2](https://github.com/CAI-testbooks/LLM-Course/pull/237) 和 [迭代3](https://github.com/CAI-testbooks/LLM-Course/pull/247)。本次仅提交完整技术报告，新增实验见第 4.6 节。[独立代码仓库](https://github.com/Y1congZheng/PDE-Code-Agent) · [复现指南](https://github.com/Y1congZheng/PDE-Code-Agent/blob/main/docs/ITERATION_V07.md)

### 本轮改动与实验

- 二维 Poisson 新增 Q1 矩形有限元和双正弦伪谱法。用独立小网格矩阵检查空间离散，在三层网格上验证误差与残差。
- 三种空间方法与三个算例共 9 组通过。6 组错误替换均被拒绝，其中 2 组由边界条件限制触发。光滑多模态算例中，五点差分与 Q1 的 L² 末阶分别为 2.0076 和 1.9921。谱方法达到舍入误差量级后不拟合代数阶。
- 一维热方程与二维 Poisson 均可导出独立 MATLAB 脚本。修正 GBDF 权重矩阵的幂次方向后，MATLAB R2020a 与 Python 的 33 组对照全部通过，最大绝对差约为 1.95×10⁻¹³。Python 自动化测试 105 项通过。

### 复现与限制

双击 `start_gui.cmd`，进入「二维 Poisson」，选择「光滑多模态 · 零边界」，设 nx = 8、ny = 10，选择空间方法并运行参考方法。点击「生成 MATLAB 代码」可预览和保存脚本。

运行 `python scripts/evaluate_spatial.py` 复现空间实验。已配置 MATLAB 命令行时，可运行 `python scripts/check_matlab.py` 复现跨语言对照。

目前二维求解限矩形区域，双正弦伪谱法要求各边数据沿边线性。MATLAB 按内置方法和参数生成，暂不支持任意 TeX 公式。本轮未调用模型 API，离线实验单独统计，代码专用模型实测仍待完成。
