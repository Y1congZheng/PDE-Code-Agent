# 当前存档：v0.2 方法忠实性与错误修复

保存日期：2026-11-20（北京时间）。当前小阶段已完成。

项目目录：`D:\Codex_Program\大模型大作业\PDE-Code-Agent`。
课程fork仍位于同级 `LLM-Course`；之后的NLP备选项目应单独建同级目录。

## 已完成与实测

- 原v0.1代码生成、数值验证和桌面界面继续保留。
- 新增用户独立指定theta、小网格单步/多步格式校验。theta参数及预期阶数不由模型自行决定。
- 新增受控错误修复小测试集、信息不足询问、已有API输出重放工具。
- 真实Flash调用3次，两个植入故障均检出；原流程修复通过1/2，其中另一份修复输出在修正协议兼容/执行器问题后离线重放通过。信息不足询问1/1。
- 25项自动测试通过；GUI启动、图表文件审计通过。
- 详见 `docs/STAGE02_REPORT.md`。原始结果与兼容修复后的结果分开保存，未篡改首轮记录。

## 从这里恢复

```powershell
python -m pde_agent gui
python -m pde_agent baseline
python -m pde_agent benchmark --offline
python -m pde_agent generate --method-file methods/user_theta_example.txt --theta 0.65 --verify
```

双击 `start_gui.cmd` 也可打开界面。theta校验仅支持二阶中心空间差分的theta格式族；其他自定义方法仍需扩展参考。

## 存档位置

- 第一阶段：`checkpoints/stage-01/`；原阶段说明另存该目录的 `CHECKPOINT.md`。
- 第二阶段：`checkpoints/stage-02/original-batch/` 与 `checkpoints/stage-02/compatibility-replay/`。
- `archives/` 保存本地源码/证据压缩包、Git bundle和SHA256校验文件。
- 本地Git仓库记录完整源码历史；未推送远端、未提交课程PR。API密钥未纳入存档。

## 下一步

建立独立留出任务集和自然生成失败案例，固定预算比较直接生成/反馈修复，随后补课程要求的代码基准实验和报告。继续保持一维热方程范围，先做好可靠性，再扩展PDE与数值格式。

离线可以运行基线、故障检测和查看已存结果；调用云端模型需要网络。当前数值测试不构成严格收敛性证明，也不能代表任意新方法的成功率。
