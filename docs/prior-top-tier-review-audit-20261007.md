# 顶会审稿审计与当前证据边界

日期：2026-10-07。本文档只审计冻结结果，不新增模型调用、拟合或候选执行。

## 审稿结论

当前稿件已经有一个清楚且可证伪的局部命题：先验材料的价值取决于它是否命中
当前未决选择、区分合法替代路线，并给出可以触发更新的公开检查。四个冻结队列
能分别展示信息缺口修复、错误建议的伤害、无效边界标签和竞争报告的目标错配。
这足以支持一篇严谨的诊断性短论文或 workshop 论文，并把连续 scientific
endpoint 作为一项真实任务边界检查；但还不足以把 EGAB 宣称为一种已验证的
通用 agent 方法。

顶会审稿人最可能提出的核心质疑不是“结果是否存在”，而是“这些结果是否证明了
一个新方法”。目前最强的正结果来自作者构造的缺失约定和封闭动作菜单；GLM-Flash
多个队列处于 16/16 或 24/24 的有限 ceiling；field ablation 的 conditional arm
同时加入了适用条件和替代操作；revision audit 的各 arm 是独立生成，不能被解释为
同一轨迹中的修正过程。因此主张必须停留在 decision-boundary fit hypothesis，不能
升级成内部 anchoring、信任、注意力或自主 EGAB 增益。

新增的 Matbench-derived bulk-modulus replication 完成了 16/16 记录，但只有
9 个可执行程序；B−N 和 M−N 各只有 1/4 个共同有效 draw，paired final-MAE
delta 分别为 −0.000301 和 0.000000。它没有复制早先单个 development draw 的
M−N 改善。这个结果应被写成 delivery/realization bottleneck 与 replication
boundary，而不是负的通用效应或正的 EGAB utility 证据。四个 authored diagnostic
cohorts、一个 Matbench-derived task 和早期真实科学 development cohort 仍然
必须分开计数。

## 七项审稿风险

| 风险 | 现有证据 | 审稿人仍会问什么 | 论文中的处理 |
|---|---|---|---|
| 新颖性 | 把先验价值拆成 target、realization、delivery、utility，并提出 gap→leverage→check→update | 这是否只是把 relevance、verification、feedback 重新命名 | 明确它是可操作的审计分解；不给必要充分定理或通用 selector 结论 |
| 因果识别 | factorial 和 closed-menu 对照；wrong-material 是负向行为指纹 | 内容、长度、候选状态和替代路线是否混杂 | 把 contrast 标为描述性；boundary/action 不称单字段因果效应；补充区间但不报告显著性 |
| 任务多样性 | 四个不同诊断队列、16 个 open-prior identities、8 个 field families，以及一个 Matbench-derived continuous endpoint | 是否都只是同一人为构造的诊断或单一材料任务 | 主文明确 authored diagnostic；Matbench replication 只作 delivery/replication boundary；把 ScienceAgentBench 3/71 核验列为下一阶段，而不是伪装成已完成外部验证 |
| 统计不确定性 | Wilson arm intervals、Newcombe difference intervals、family-level W/L/T | 12/12 和 16/16 是否被过度解释 | 图中显示区间和分母；结果用 finite/local/descriptive 语言；不做跨队列 pooled effect |
| baseline 强度 | none、wrong material、source-only、same-menu controls | 是否与强的 deterministic same-information policy 比过 | 在 EGAB implications 中把 source-only 和 same-information policy 设为必要 baseline；当前数据不声称已完成通用 selector 比较 |
| 可复现性 | frozen manifests、source hashes、zero-call reconstructor、raw response audit | 服务别名、顺序、长度截断是否影响结论 | 保留 length/extraction/transport 分类；记录 alias 与 scheduling 限制；给出零调用重建命令 |
| 相关工作区分 | RAG、ReAct、Reflexion、memory、repository context、self-correction | 与 retrieval/memory/feedback 综述相比新增何处 | 将贡献定位为“如何判断一段 prior 是否改变了当前决策”，而非提出新的记忆存储或检索器 |

## 新增的统计摘要

`paper/analysis/compute_prior_uncertainty.py` 读取四个主队列的已汇总成功数，输出
`paper/analysis/results/prior_uncertainty_summary.csv`。每个 arm 给出 95% Wilson 区间，
每个选定对比给出 Newcombe 差值区间。区间只描述这些冻结请求在有限样本下的不确定性；
它们没有把重复 API 调用当成独立任务，也没有构造跨队列总体效应。

几个应在正文中直接承认的数值边界：

- factorial 的 both−none 差值为 DeepSeek `+0.917 [0.404, 0.985]`、GLM-Flash
  `+0.833 [0.309, 0.953]`；这是构造的信息缺口，不是领域知识迁移效应。
- DeepSeek inapplicable 的 boundary−action 为 `+0.250 [-0.092, 0.495]`，而
  boundary−none 为 `+0.125 [-0.159, 0.360]`。点估计支持“主要是伤害预防”，区间
  也显示 16 个请求不足以给出稳定总体效应。
- open-prior 的 boundary−topical 在两模型均为 `0.000`，但由于两臂都是 16/16，
  区间仍很宽；这支持“标签本身没有可见增益”，不支持“所有边界材料无效”。
- inverse revision 的 acceptance−source 为 DeepSeek `−0.083 [-0.335, 0.192]`、
  GLM-Flash `−0.250 [-0.449, 0.018]`。GLM 的 report→acceptance 恢复与 source
  的差距必须同时结合 invalid-to-current 分解，不能写成 acceptance 的通用失败。

## 可以支持的顶会级贡献表述

> We introduce a decision-boundary fit hypothesis and an auditable decomposition of
> prior value. Across four frozen diagnostic cohorts plus a registration-ready continuous
> endpoint replication, complete target specification
> repairs an omitted convention, conditional advice prevents a locally harmful route,
> a boundary label without a named bottleneck is inert, and a truthful competing report
> can redirect a sufficient candidate. The evidence identifies when prior material has
> decision leverage and when endpoint gains are delivery or harm-prevention artifacts.

这段表述有三个优点：它同时包含正结果、null result 和负向结果；每个动词都对应
一个已存在的冻结队列；它不把局部诊断包装成 EGAB 的通用性能提升。

## 下一项真正能提升贡献强度的实验

继续增加同一封闭菜单的请求数不会解决新颖性问题。当前复制已经显示一个真实
连续 endpoint 的 delivery 瓶颈，但它只有一个 Matbench-derived task 和一个
common-valid paired draw。下一项实验应使用通过审计的多个真实科学任务（优先
ScienceAgentBench 实例 3 与 71），并预注册三臂：无新增材料、
真实领域背景、作用步骤明确且带适用前提的方法提示。三个臂共享输入、工具、预算和
评分器；材料不能包含目标答案或隐藏评分细节。主要端点同时记录：

1. 首个可执行路线及其适用性判断；
2. 程序/数据交付有效性；
3. 独立留出集上的科学数值端点；
4. 公开检查后的路线切换与成本。

先在未参与设计的任务上验证。若无材料已经达到 ceiling，或者材料只增加 token
成本，则保留为负结果。只有在真实任务上出现“方法提示改变了可执行分析路线，并在
独立数值端点上改善”的一致结果，才足以把当前诊断性贡献升级为 EGAB 方法论文。

## 停止边界

本轮完成统计摘要、主文图和审稿审计即可停止。不要把现有四队列合并为一个平均
提升，不要把 GLM 的 ceiling 写成能力上限，不要把 separate calls 写成 within-run
transition，也不要把尚未完成的 ScienceAgentBench 核验写成实验结果。

## 选择偏差修订与目标状态

本次进一步审计发现：预先固定 validity rule 并不能固定干预后实际有效的输出集合。
旧的 G1/G2/R/D 条件效用定义容易把 posttreatment selection 当成已消除的偏差。
正文与协议已改为报告完整计划请求的政策损失，以及共同有效输出的描述性质量差值；
G1/G2 的结果不得筛选主端点样本。该区分依据 Frangakis and Rubin (2002),
*Principal Stratification in Causal Inference*, Sections 2--3：
https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/。这是已知统计方法在 agent 审计中的
应用，不声称提出新的因果定理。

新增零调用脚本 `paper/analysis/analyze_prior_validity_selection.py` 核验 16 个原始
请求及 9 个预测文件哈希。B−N 与 M−N 的 revision 交付率都为 2/4，但每个对比
均只有一个共同有效、一个仅先验有效、一个仅 N 有效、一个两者均无效 draw。在明确
共享失败成本的前提下，完整计划集政策损失差分别为 −0.000478 和 −0.000072；
共同有效质量差分别为 −0.000301 和 0。它们是同一冻结队列的回顾性核算，不是新的
独立科学任务或正的通用效应。补充 S1.3 的构造反例进一步说明，相同交付率与共同
有效质量差可以对应方向相反的整体政策价值；反例不是模型实验。

之前把“发布包齐全、哈希通过”判为“完整顶会级目标完成”缺乏证据。当前已修正
一个实质统计缺口，但仍未得到多个独立真实科学任务上的、结果盲设计的先验迁移
复验。论文继续推进时，应以这一证据缺口为目标；文件存在和校验通过不是顶会质量
或实证主张成立的证明。

## 外部 vectorization 结果的 provenance gate

仓库中的 `docs/vectorization-endpoint-results.md` 记录了一个
MLAgentBench-derived vectorization endpoint 的 null result：24 个 matched
repeats 上 `ADAPTIVE_PRIOR - STATIC_CARDS` 的均值相对差为 `-0.936%`，其
bootstrap 区间为 `[-8.664%, +6.419%]`。但该记录绑定的
`artifacts/vectorization-endpoint-confirmatory-v1-20260810/` 是 ignored
artifact，在当前工作区不存在；因此 search completion、freeze、materialization
manifest 和 analysis contract 的哈希尚未能重新核对。

这项结果暂不进入主文或补充材料的 verified evidence set，也不与四个核心队列
合并。只有在发布包恢复后，按 scoring script 完成 manifest、candidate、verifier
bundle 和 observation hash audit，才能把它作为独立 external negative stress test
引用。当前可保留结果记录，但不能把“摘要文件中写有数值”当作 artifact-level
provenance。
