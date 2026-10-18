# 研智先导：面向科研智能体的证据先验注入系统

## 1. 研究定位

本项目面向 AI Scientist、DeepScientist、AutoResearch 等自主科研智能体，研究如何在实验开始前，将研究者 insight、任务背景和文献证据转化为 agent 可读、可验证、可消融的研究先验。

与单纯增加检索材料或扩展 prompt 不同，本项目关注一个更具体的问题：人类研究者的洞见与文献先验能否作为受控的 pre-run prior，改变自主科研智能体在有限预算下的早期搜索轨迹。

## 2. 研究背景与问题定义

近年来，科研智能体已能够自动提出假设、修改代码、运行实验，并根据结果进行迭代。尽管不同系统的实现形式不同，它们在操作层面具有共同结构：系统先从一个初始任务描述、初始假设或初始计划出发，再在优化过程中利用科学知识、执行反馈和已有实验结果更新下一步行动。

这一过程不必严格等同于贝叶斯优化，但可以被理解为一种预算受限的顺序搜索。对于此类过程，初始状态会显著影响早期探索效率。贝叶斯优化和 warm-start 优化中的相关研究也表明，当评估成本较高时，较好的初始先验通常有助于减少无效试验并提高样本效率。

然而，现有 AI Scientist 相关工作通常将任务描述、文献、记忆、反馈或人类目标嵌入完整智能体系统中，很少把“研究者 insight / 文献先验”本身作为一个独立、可审计、可消融的 pre-run 变量进行研究。

人类研究者通常不会从空白状态开始实验，而会先形成研究判断：哪些方向值得优先尝试，哪些路线风险较高，哪些指标不能被误解，哪些已有结果不能作为 endpoint 证据。本项目提出 Evidence-Guided Agent Briefing（EGAB），将这类 insight 与文献证据编译为 `agent_brief.md` 和 `policy_ir.json`，并通过隔离实验 arm 提供给下游科研智能体。

## 2.1 相关工作定位

| 方向 | 代表系统 | 已有能力 | 未充分解决的问题 | EGAB 的切入 |
|---|---|---|---|---|
| 自主科研智能体 | AI Scientist、DeepScientist、AutoResearch | 自动提出假设、运行实验、分析结果并迭代 | 人类 insight 和文献先验通常嵌入系统内部，未作为受控变量单独评测 | 研究 pre-run insight prior 是否改变下游搜索行为 |
| 文献综述 / RAG | STORM、AutoSurvey、OpenScholar、PaperQA | 检索、引用、综述和问答 | 主要输出人类可读材料，不直接形成可验证的 agent 路线策略 | 将文献先验转化为 route policy 和 agent brief |
| 执行反馈优化 | AlphaEvolve、DeepEvolve、代码优化 agent | 根据运行结果持续改进方案 | 关注优化过程中的反馈利用，较少研究优化开始前的先验质量 | 在执行前提供可审计的 warm-start prior |
| 贝叶斯优化与 warm-start | prior-aware BO、meta-learned HPO | 证明先验和历史经验可提升样本效率 | 通常处理形式化参数空间，不处理文本化科研 insight、证据链和 agent artifact | 将“好起点”问题迁移到自主科研智能体流程 |

## 3. 研究问题与目标

本项目围绕以下核心研究问题展开：

> RQ：在自主科研系统中，显式、可审计的人类/文献 insight 先验，能否提升智能体的搜索方向性、实验可控性和结果可复现性？

围绕该问题，项目目标包括：

- 构建科研智能体可使用的 insight-prior 生成流程。
- 将人类可读 memo 编译为 agent 可读 brief 和机器可检验 policy。
- 建立 no-brief、free-text brief、verified-policy brief 的 matched-arm 消融协议。
- 同时评估 endpoint 分数和过程指标，避免只用单一最终分数过度推断。

## 4. 方法概述

### 4.1 证据获取与任务理解

系统根据任务背景自动组织文献、代码、官方文档和非论文资料，形成保留证据池。每条证据需要记录来源、任务相关性、支持路线、限制或反例。

### 4.2 Memo 审阅与先验形成

系统先生成面向研究者的 memo，用于总结候选路线、风险、指标边界和开放问题。研究者可以直接修改该 memo；在人力不足时，也可以使用模型作为 proxy reviewer。

### 4.3 Evidence-to-Policy 编译

编译器将 reviewed memo 转换为两类核心产物：

- `agent_brief.md`：给下游科研智能体阅读的简洁执行先验。
- `policy_ir.json`：机器可读的策略中间表示，包含路线优先级、证据 ID、风险控制、pivot 规则和 claim boundary。

### 4.4 隔离消融实验

项目采用 matched-arm 设计：

| Arm | 输入 | 目的 |
|---|---|---|
| `NO_BRIEF` | 不提供 EGAB 文档 | 冷启动基线 |
| `FREE_TEXT_BRIEF` | 只提供自然语言证据摘要 | 控制“更多文字上下文”的影响 |
| `VERIFIED_POLICY_BRIEF` | 提供 brief 和 policy IR | 测试结构化策略先验的增益 |
| `IRRELEVANT_BRIEF` | 提供无关 brief | 检验是否只是额外文本带来的影响 |
| `SEARCH_ONLY` | 只提供检索结果 | 分离检索与编译的作用 |

## 5. 技术路线

```text
任务背景 / benchmark / 约束
        ↓
研究者 insight + 文献路线先验
        ↓
学术文献 + GitHub + 官方文档 + 非论文资料检索
        ↓
证据池与证据质量检查
        ↓
人类可读 memo
        ↓
人工或 proxy reviewer 修改
        ↓
agent_brief.md + policy_ir.json
        ↓
arm-isolated downstream execution
        ↓
endpoint metrics + process metrics + claim boundary
```

该路线强调两点：第一，先验只负责初始化和约束搜索，不直接等同于答案；第二，所有 endpoint 结论必须来自 matched seeds、equal budget 和相同 evaluator。

## 6. 贡献与创新点

### 6.1 受控的 Insight-Prior 注入

传统检索系统主要回答“找到哪些资料”。本项目进一步研究如何把研究者洞见和文献先验转化为科研智能体可执行、可审计、可消融的搜索先验，并将其作为实验变量与冷启动、检索-only 和自由文本 brief 条件进行比较。

### 6.2 Evidence-to-Policy Compiler

项目把 memo-to-brief 过程形式化为编译问题。`policy_ir.json` 让路线、证据、风险和 claim boundary 具有机器可检查结构，使先验注入不再隐藏在自由文本 prompt 中，而是成为可验证的中间表示。

### 6.3 面向科研智能体的实验协议

项目不只生成文档，还提供 matched-arm 实验协议、artifact hash、valid-run curation、process metric 和 endpoint metric 分离评估。该设计用于区分“更多文本”与“结构化先验”两类因素的影响。

### 6.4 支持人类参与但不依赖人力密集流程

系统保留人工修改 memo 的接口。当没有独立人类 reviewer 时，可以使用 proxy reviewer，但在论文和汇报中明确区分 proxy review 与 human validation。

## 7. 工程与实验基础

### 7.1 工程基础

项目已形成私有 GitHub 仓库 `evidence-guided-agent-briefing`，包含 CLI、schema、pipeline gate、batch gate、arm artifact generator、experiment protocol generator 和 report generator。

当前工具链已支持：

- `egab pipeline-gate`
- `egab arm-artifacts`
- `egab batch-gate`
- `egab protocol`
- `egab process-metrics`
- `egab endpoint-metrics`
- `egab compare`
- `egab report`

### 7.2 方法基础

项目已完成 Evidence-to-Policy Compiler 的基本抽象，包含任务上下文、证据池、reviewed memo、policy IR、agent brief、arm isolation 和 claim boundary。

项目还实现了 release safety、repository manifest、wheel install smoke test 和 GitHub CI。当前仓库最新 CI 已通过。

### 7.3 实验基础

已有实验材料显示，EGAB 对过程控制和早期搜索效率有可观察影响，但 endpoint 效果具有任务异质性。因此项目当前主张保持谨慎：

- 支持：改善审计性、路线控制、证据追踪和部分任务的早期搜索效率。
- 不支持：声称所有任务上 endpoint 都稳定提升。

当前可用于汇报的实验包括：

- nanoGPT 三臂早期搜索实验。
- 100-round nanoGPT matched supporting experiment。
- ProteinBinding 正向跨任务实验。
- BinaryClassEval mixed/negative case。
- AISB/NLPCC T3 GPT-5.5 三臂严格 matched 消融。

## 8. 评价指标

项目评估分为两类指标。

### 8.1 过程指标

过程指标用于证明 EGAB 是否改变了智能体行为：

- brief read rate
- policy read rate
- route adoption rate
- invalid proposal rate
- repeated failed-route rate
- pivot latency
- time-to-valid-candidate
- artifact contamination rate
- claim-boundary violation rate

### 8.2 结果指标

结果指标使用 benchmark-native endpoint：

- best@K
- AUC-over-rounds
- time-to-best
- final score
- task-specific score，如 bpb、ROC-AUC、Pearson、net benefit

项目要求过程指标和 endpoint 指标分开汇报。只有在 matched seeds、equal budget 和相同 evaluator 下，endpoint 差异才可以作为下游性能证据。

## 9. 拟解决的关键问题

1. 如何让人类 insight 以低成本进入科研智能体流程？
2. 如何防止 brief 只是普通 prompt，而缺少可验证结构？
3. 如何证明提升来自 task-relevant prior，而不是更多文本？
4. 如何保证 control 和 treatment 不发生 artifact 泄漏？
5. 如何在 endpoint 结果不稳定时，仍然严谨评估过程增益？

## 10. 预期成果

项目预期形成以下成果：

- 一个可复用的 EGAB 开源工具包。
- 一套科研智能体 insight-prior 消融实验协议。
- 一组 matched-arm 实验数据和过程指标分析。
- 可用于论文或竞赛汇报的项目报告、图表和实验表格。
- 面向 DeepScientist、AutoResearch 或 MLAgentBench 的扩展接口。

## 11. 研究进度安排

| 阶段 | 时间 | 目标 |
|---|---|---|
| 第一阶段 | 第 1-2 个月 | 完成项目定位、相关工作整理、核心 pipeline 稳定化 |
| 第二阶段 | 第 3-4 个月 | 完成三臂消融协议、artifact isolation 和 process metric 统计 |
| 第三阶段 | 第 5-6 个月 | 在多任务 benchmark 上补充 matched-seed 实验 |
| 第四阶段 | 第 7-8 个月 | 完成可视化、汇报材料、论文草稿和开源文档 |

## 12. 风险与应对

| 风险 | 应对 |
|---|---|
| endpoint 增益不稳定 | 将主张聚焦为搜索方向性、审计性和过程控制；保留 negative case |
| 缺少独立人类 reviewer | 明确使用 proxy review，不声称 independent human validation |
| 检索证据质量参差 | 使用 retrieval quality gate 和 evidence relevance check |
| 下游 agent 忽略 brief | 记录 read-order、brief read rate 和 route adoption |
| 控制组污染 | 使用 arm isolation、artifact hash 和 valid-run curation |

## 13. 论文式一句话总结

本项目研究如何将人类研究 insight 与文献证据转化为科研智能体可执行、可审计、可消融的 pre-run prior，并评估该先验是否能在有限预算下改善自主科研系统的早期搜索方向性与过程可控性。
