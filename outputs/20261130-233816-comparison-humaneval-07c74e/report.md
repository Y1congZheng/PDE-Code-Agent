# 代码生成与测试反馈修复对比

官方HumanEval固定前20题；同一初始程序比较直接生成与自动测试反馈修复。测试生成器仅见题目，修复使用原始模型测试；官方测试/参考实现不发送给模型，参考实现仅独立审计测试质量。额外执行规则可能限制代码，不能当作完整官方基准成绩。

模型：deepseek-flash；调用：42/60。

| 策略 | 通过 / 已完成 | 计划任务数 |
|---|---:|---:|
| 直接生成 | 19/20 | 20 |
| 自动生成测试反馈，最多修复1次 | 20/20 | 20 |

| 任务 | 直接生成 | 自动生成测试反馈，最多修复1次 |
|---|---|---|
| HumanEval-0 | True | True |
| HumanEval-1 | True | True |
| HumanEval-2 | True | True |
| HumanEval-3 | True | True |
| HumanEval-4 | True | True |
| HumanEval-5 | True | True |
| HumanEval-6 | True | True |
| HumanEval-7 | True | True |
| HumanEval-8 | True | True |
| HumanEval-9 | True | True |
| HumanEval-10 | True | True |
| HumanEval-11 | True | True |
| HumanEval-12 | True | True |
| HumanEval-13 | True | True |
| HumanEval-14 | True | True |
| HumanEval-15 | True | True |
| HumanEval-16 | True | True |
| HumanEval-17 | True | True |
| HumanEval-18 | False | True |
| HumanEval-19 | True | True |

流程失败/预算跳过另行记录，不能当作模型代码错误，也不能当作成功。
这是固定任务的一次配对采样，额外修复使用额外调用预算；不是相同调用数下的重采样比较，也不是完整官方pass@k。
自动测试可能错误或覆盖不足，测试质量单独记录。有限测试通过不是任意输入的正确性或收敛性证明。
