PR标题：[作业05-SWE] SX2608024 郑艺聪 - AI软件开发助手-迭代3

## 第三次迭代（v0.6）

接续 [迭代1](https://github.com/CAI-testbooks/LLM-Course/pull/150) 和 [迭代2](https://github.com/CAI-testbooks/LLM-Course/pull/237)。本轮在[独立项目](https://github.com/Y1congZheng/PDE-Code-Agent)中增加矩形区域二维 Poisson 方程的五点差分验证，详见报告第 4.5 节。

### 实现与验证

- 使用离散正弦基求解五点系统，另用非方形小网格的独立矩阵直接解检验候选程序。通过后检查每层离散残差和连续解误差。
- 四组参考算例全部通过，默认非零边界算例的 L² 与 L∞ 末阶分别为 2.0042 和 2.0040。
- 逐项测试符号、步长、边界移项、转置、边界值和细网格局部偏差，六项均被检出。自动化测试共 95 项通过。

### 离线演示与限制

双击 `start_gui.cmd`，点击“二维 Poisson” → “运行参考方法”。也可粘贴可信 Python 代码，查看失败诊断、误差热力图和收敛曲线。命令行使用 `python scripts/evaluate_poisson.py` 复现实验。

本轮采用离线验证与手动提示交换，未新增模型 API 调用。人工错误检出率单独统计，未改写此前模型成绩。代码专用模型实测仍待完成。
