# HumanEval固定抽样

来源：[openai/human-eval](https://github.com/openai/human-eval)。固定提交、数据下载地址和SHA256见 `source.json`；原MIT许可证完整保留在 `LICENSE`。

原数据集164题。本项目在运行模型前固定选择HumanEval/0、HumanEval/1、HumanEval/2，只作标准代码生成流程的初步验证，不代表完整HumanEval成绩。

`samples.json`保留原始prompt、entry_point、test、canonical_solution。模型请求仅包含prompt；测试和canonical_solution不发送给模型。canonical_solution仅用于验证本地评测器能够通过正确参考实现。

本项目没有直接复制官方执行器，使用自己的受限子进程。候选代码有额外导入和语法限制，因此不能把结果称为官方完整pass@k评测。该执行限制也不是操作系统级安全沙箱。

运行：`python -m pde_agent code-benchmark --model deepseek-flash`，固定每题调用一次，不自动修复，最多3次API调用。
