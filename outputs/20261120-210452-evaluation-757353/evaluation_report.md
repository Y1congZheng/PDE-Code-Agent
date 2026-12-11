# PDE代码生成配对评测

模型：deepseek-v4-pro；数据集SHA256：`b476af307ca0645dea9261730a7d4b75ff6d149ab8e165f9bed32a7fa592df12`。

- 首次生成联合通过：4/4
- 最终联合通过：4/4
- 信息不足/冲突时询问：0/2
- API调用：6/8；响应中已记录tokens：8980
- 因预算跳过任务：0

联合通过要求可见数值检查和保留格式探针都通过。首次与修复后使用同一次初始输出，避免重复采样造成不公平比较。
保留探针仅用于事后计分；即使保留探针失败，也不将它们的结果发送给模型修复。

| 任务 | 首次联合通过 | 最终联合通过 | 最终状态 |
|---|---|---|---|
| explicit_theta020 | True | True | passed |
| implicit_euler_source | True | True | passed |
| cn_source_mode2 | True | True | passed |
| weighted_theta073 | True | True | passed |
| undefined_correction | 不适用 | 不适用 | execution_or_generation_failed |
| conflicting_theta | 不适用 | 不适用 | execution_or_generation_failed |

固定的小规模评测集；保留探针不进入模型上下文或修复反馈。单次运行不代表通用成功率。

0/0表示未运行，不代表成功。响应解析失败可能没有完整token元信息，因此已记录tokens不是费用账单。
当前任务限定于一维热方程和theta格式族；尚不能据此宣称任意PDE或新格式可靠。
