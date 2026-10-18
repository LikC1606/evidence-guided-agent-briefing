# ScienceAgentBench 真实任务准入审计

日期：2026-10-07。本文档是一次结果盲、零模型调用的任务准入审计，目的在于
判断 ScienceAgentBench（SAB）实例 3 和 71 能否作为本文下一轮的独立科学
endpoint。它不报告 SAB 运行结果，也不把替代数据集称为官方 benchmark。

## 审计对象

本地 verified 注释快照包含 102 个实例。实例 3 是无机晶体 bulk-modulus
预测，实例 71 是 Sub 01 到 Sub 03 的 EEG 线性映射。两者的任务合同如下：

| 实例 | 输入与输出 | 领域材料 | 原始仓库引用 | 主要数值端点 |
|---|---|---|---|---|
| 3 | 训练/测试晶体结构，输出 `material_id, K_VRH` CSV | bulk modulus、组成与结构描述符 | `hackingmaterials/matminer_examples`, `machine_learning-nb/bulk_modulus.ipynb` | 预测误差；官方评测脚本仍缺失 |
| 71 | Sub 01/Sub 03 训练数组和 Sub 01 测试数组，输出 `.npy` | 跨被试 EEG、训练归一化、数据尺寸 | `ZitongLu1996/EEG2EEG`, `models/LinearModel.ipynb` | 信号重建误差；官方评测脚本仍缺失 |

注释中的 domain knowledge 没有提供当前测试标签、目标答案或评分阈值。实例
3 的预览列同时出现 `G_VRH`、`poisson_ratio` 和 `K_VRH`；在三个展示行上，
`K = 2G(1+nu)/(3(1-2nu))` 可重构 `K_VRH`，误差小于 `1.2e-9`。这只是
预览行的 shortcut 风险提示，不能推断完整测试集存在同样泄漏。实例 71 没有
数据预览，只有形状和归一化说明。

## 可访问性与来源核验

SAB 官方 README 明确要求从受限 SharePoint 下载并解压完整 benchmark，密码为
`scienceagentbench`；GitHub 仓库的公开树不包含 `benchmark/datasets`、
`gold_programs` 或评分资产。2026-10-07 对 README 中的下载链接做 HEAD 请求，
服务返回 HTTP 401，因此本工作区没有完整官方数据、gold program 或 evaluator。
本地已有的 HuggingFace verified parquet 只保存注释，不足以运行任务。

实例引用仓库本身可以公开读取：Matminer notebook 的 master 快照包含训练、
descriptor 和随机森林示例；EEG2EEG README 指向 THINGSEEG2 的 OSF 数据，
但公开仓库没有任务所需的 Sub 01/Sub 03 数组或 SAB evaluator。公开仓库代码和
注释因此只能用于合同审计，不能恢复官方 endpoint。

## 准入判定

| 候选 | 官方 SAB endpoint | 可独立运行的数值任务 | 本文下一轮处置 |
|---|---|---|---|
| SAB-3 | **不准入**：缺数据、gold program 和 evaluator | Matbench-derived bulk-modulus 任务已经完成一轮 16-cell screen；它共享实例 3 的科学主题与材料线索 | 作为已完成的真实数值边界证据保留；不计为 SAB 复现，也不作为新的独立 task family |
| SAB-71 | **不准入**：缺 THINGSEEG2 数组和 evaluator | OSF 数据入口可定位，但尚未下载、核对 split、构建独立留出评估器 | 只有在数据、参考程序、评分器和预算合同冻结后，才可进入新的三臂 screen |

这个判定由资源和合同条件给出，与任何 agent 胜负无关。不能用注释快照中的
任务说明、预览行或作者仓库示例代替官方测试集。也不能把 Matbench 的结果改名
为“实例 3 的 SAB 结果”。

## 对主论文的影响

本审计不增加主文的 treatment effect，也不改变已有五类 endpoint 的数值。它只
收紧证据边界：当前连续科学证据仍是一个 Matbench-derived task，尚未完成跨
科学任务的独立验证。主文可以说候选任务审计发现官方资产不可用；不能说已经在
ScienceAgentBench 上验证了先验条件。

真正可提升贡献强度的下一轮必须满足：至少两个独立、可下载且有独立留出评分器
的科学任务；N/B/M 三臂共享输入、工具、反馈和总预算；材料只改变领域背景或
作用步骤明确的方法提示；所有失败和未交付记录保留在计划分母中。SAB-71 若
完成数据获取，可以作为候选之一，但在冻结前不应预先假设它会产生正效果。

## 冻结来源与零调用审计

本轮没有模型请求、候选执行、拟合或重评分。来源哈希如下：

| 来源 | SHA-256 |
|---|---|
| 本地 SAB verified 注释 parquet | `c6f937863a220bd1762a00c20a0f79cc8dfca900b819bdb552150310731ae147` |
| SAB 官方 README | `0696fe4ffa234ea30346901d9d61263d20d548e58810049c873b2049ac1a04b1` |
| Matminer master tree response | `a287bcc73c84522719d0fc1545f9a6ba4cc4dfd84bf2d146af7c30055b2d7bae` |
| Matminer bulk-modulus notebook | `f53b4cfa767eb17bc5f12e58d08eba915a118d01c4aa0ed8ecc18884187e9b1a` |
| EEG2EEG master tree response | `b9e26d26c1bc837130015ea26546927e03b3de40196032aebbf201e0a896a322` |
| EEG2EEG README | `d5314c0f7a26da8d179f242b5bf41880e19eb568fda0a445243517f57b3072b6` |
| Matbench-derived archive used by existing screen | `44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd` |

机器可读摘要见 `paper/analysis/results/prior_science_task_admission_audit_20261007.json`。
