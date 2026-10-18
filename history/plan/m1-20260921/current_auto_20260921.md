# CURRENT_AUTO — vectorization 任务（2026-09-21 冻结）

本文件记录“当前生成器”对 `mlagentbench-vectorization-v1` 任务在运行前冻结的自动内容，
以及按计划 §7.2 对其中实质内容的检查。CURRENT_AUTO 用于阶段 A 与 REVIEWED_REFERENCE 对比，
判定“提高内容质量是否值得投入”。

## 1. 来源与冻结

- 冻结来源包：见 `source_pack_freeze_20260921.json`（S001–S004，含 hash，pre-run 冻结）。
- 当前生成器产物（均为 proxy_reviewed，非人工）：
  1. `study_bundle/prior_cards.json`（结构化候选路线卡 V001/V002/V003）
  2. `study_bundle/free_text_prior.md`（free-text 证据简报）
- 二者已在任何本轮下游结果产生前冻结；未含隐藏答案、评测标签、其它组轨迹或 endpoint。

## 2. 当前自动内容的实质内容（摘要）

| 卡片/线程 | 方法主张 | 对应用法 |
| --- | --- | --- |
| V001 | stride-sliced sliding-window view + 显式 einsum 消去 Python 空间/滤波循环 | `numpy.lib.stride_tricks.sliding_window_view` + `numpy.einsum` |
| V002 | 把 patches 与 kernels reshape 成一次 matrix product（im2col 风格） | `sliding_window_view` + `numpy.matmul` |
| V003 | 保序、保 shape、保 float64/激活的几何派生态度（guardrail） | 由输入/卷积核/padding/stride 计算输出几何 |

这些内容给出可区分的方法路线、rival、判别测试与成本，未读 endpoint，属“前置知识”定位。

## 3. 按 §7.2 的内容质量检查（实质问题）

目标：只记录有实质含义的错，不记录措辞。当前材料为 proxy 生成、无 endpoint，故以下多为
“无法从来源断言/必须留待实测”的判断而非已证错误。

| 类别 | 当前状态 |
| --- | --- |
| 来源误读或无依据 | 未发现明显无来源主张；V001–V003 均挂 S001–S004 的合法 span。 |
| 任务条件不匹配 | 基本符合：路线均针对“仅改 solution.py、NumPy only、保 NHWC/float64、正确性优先”。|
| 实现对象不存在或不能执行 | 未指向不存在文件的 API；但实现落点（在 `solution.py` 的 `forward` 内替换哪一段）未给出逐行可执行说明，`implementation` 粒度偏路线级而非代码级。|
| 结论超出实验范围 | 无 endpoint 结论；claims 均为“候选可提升 public runtime”，未宣称已证实。|

**与 REVIEWED_REFERENCE 的已知差距（诊断用）**：当前自动材料缺少
(a) 针对 `solution.py` 具体函数/行的实现说明（plan §2.1 “实现可落地”）；
(b) 区分 `source_support_status` 与 `task_evidence_status` 的显式字段；
(c) 明确“哪些条件仍未知”的适用性边界。这些是 REVIEWED_REFERENCE 重点补足的维度。

## 4. 冻结声明

本 CURRENT_AUTO 文件及其引用内容在阶段 A 运行前冻结，不因分数回写。
