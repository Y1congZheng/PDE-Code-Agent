# HumanEval固定抽样

HumanEval/0,/1,/2，每题一次生成；使用原始官方测试，但执行器有额外代码规则；不是官方完整pass@k评测。

模型：deepseek-flash；通过：2/3。

| 任务 | 通过 | 错误 |
|---|---|---|
| HumanEval/0 | True |  |
| HumanEval/1 | True |  |
| HumanEval/2 | False | 不支持此 from-import 名称。 |

题目、测试和许可证来自openai/human-eval；canonical_solution与测试未发送给模型。
这些基础代码题与PDE任务分开统计。不能以3题结果代表164题完整HumanEval成绩。
