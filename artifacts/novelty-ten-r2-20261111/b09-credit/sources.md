# B09 原始方法与实际阅读范围

2026-11-11。以下“读到”仅指列出的正文窗口，不把下载全文当通读。
五篇近期方法为 S1–S5；H1/H2 为历史/已知碰撞补充。
本地快照元数据与正文 hash 见 `source-provenance.json`，不另复制其他 lane 的论文全文。

## S1 C3 v4 — The Trace Is the State: Exact Credit Assignment for LLM Agent Teams

- 成功 Read URL：https://arxiv.org/html/2603.06859v4；实际解析同版本 PDF，页脚 2026-10-07。
- 读到：§1–§3 相关方法，pp.1–6，保存文本 L1–540，重点 L198–416。
- §2.3 原句：“Only the prefix is held fixed; downstream contexts diverge freely after different messages”。
- 同节原句：“A system that cannot be shown to be recorded or resampled is treated as hidden state.”
- §2.4 Proposition 2 原句：“and non-adaptive rollout counts”。
- E：具体消息替换、on-policy 替代、同前缀真实下游续跑、peer LOO baseline、状态可恢复条件均为原始方法。
- E：§3 已讨论预算和归因可靠性；不是本 lane 发现这些概念。
- 未逐页审所有实验、附录证明、代码，未复现任何作者数字。
- 注意版本变化：发现页是旧题名 *Contextual Counterfactual Credit Assignment…* 的 alphaXiv v1 页面，含 AI Overview；只作导航，本文结论依据原论文 v4，不引用 AI Overview。
- REF `REF-076FC7DA71B4AA7B`；hash `707692a2d4b12bede7f84a38f1c408ab399cba084e14cebf5eb83fed56ed34f4`。

## S2 Counterfactual Credit Policy Optimization for Multi-Agent Collaboration (CCPO)

- 成功 Read URL：https://arxiv.org/html/2603.21563v1；实际同版本 PDF，页脚 2026-03-23。
- 读到：§3、§4–§4.1 pp.3–5，L370–700；§1动机局部。
- 原句：“How would the team perform if agent i’s contribution were removed while keeping the other agents fixed?”
- §4.1 实际顺序实现：Solver 无 Thinker trace 独立重答；并非把旧 Solver 答案原样冻结。
- Eq.1 actual reward difference；Eq.2–5 EMA/global-history normalization 与组内 advantage。
- E：对 agent 有用/有害的 counterfactual 归因与低计算 voting 删除已存在。
- 不将其 agent-ablation estimand 与 C3 message-policy-relative advantage 视为同一量。
- 未完整审训练、全部附录或代码；本 lane 没有性能复现。
- REF `REF-FD60CA9435D593EC`；hash `283c947d936e178efb1e4bf0e2937933d20ae5ad7014ea00c21909df4de6d67e`。

## S3 Memory as Belief: Bayesian Evolution of Memory for Self-Evolving LLM Agents (BEAM)

- 原成功 Read URL：https://arxiv.org/html/2610.25119v1；复用 B05 同版本 PDF 提取快照，未重新联网。
- 本 lane 实际读：方法 L270–490，pp.3–5，尤其 Eq.8–9。
- 原句：“we introduce leave-one-out counterfactual credit assignment to derive memory-level evidence”。
- Eq.8：`A_t,i = R(A(x,C),y) - R(A(x,C\{m_i}),y)`，是单条记忆的真实任务效用差。
- E：逐记忆 LOO actual utility 不是尚待填补的空白；Beta belief 还有 LoRA value estimator。
- 未复审效果表、训练代码与全部附录；不据此声称无需训练即可复现。
- B05 REF `REF-6983EB97A4E6B2C7`；hash `b9d7f17a4714f0245604a5cc6162d277263ea151d6845d62a0cdd2c9738c8dde`。

## S4 Causal Intervention-Based Memory Selection for Long-Horizon LLM Agents (CMI)

- 原成功 Read URL：https://arxiv.org/abs/2605.17641v1；复用 B05 原始 PDF 提取快照。
- 本 lane 实际读：§3–§3.4，L300–420，pp.4–5。
- 原句：“CMI compares model behavior under three controlled conditions”。
- §3.2 原句：“The implemented CMI agent uses this information as a risk signal”。
- E：no/with/perturbed memory 与逐条 utility/stability 已实现；实验所用 useful/irrelevant/harmful role 标签是明确条件。
- 不把该条件说成 label-free 在线因果识别；label-free causal-role predictor 在所读段为部署替代需求。
- 未完整读效果表、后续限制或代码；不使用其性能数字。
- B05 REF `REF-C72DFD6BDFAB1FC7`；hash `ff0115b43d0e49c4f7fe1d79049dadfe02167b7dff8bd077c4d4f1a5cdb8319c`。

## S5 Causal Agent Replay: Counterfactual Attribution for LLM-Agent Failures (CAR)

- 成功 Read URL：https://arxiv.org/abs/2606.08275；实际 PDF 页脚 v1，2026-06-06。
- 实际读：§2–§7，pp.2–5，L45–174；引言与contribution局部。
- §4 原句：“with a Wilson interval on the proportion and a bootstrap interval on the difference.”
- 同节原句：“a point-of-commitment rule”；另有 budget-bounded Monte-Carlo Shapley。
- §7 原句：“Real tools with side effects are out of scope”。
- E：干预、分布、区间、交互与预算均已有；验证主要为 synthetic SCM，不能当自然协作结果。
- E：common random numbers/direct effect 在 Limitations 中被列为 refinement，不能写成已实现机制。
- 未审其仓库实现或复现这些 synthetic 数字；仅按论文区分方法与限制。
- REF `REF-E28A8B2DB2D1EDE6`；hash `6a43fb4acd6b3e367d24162675305cb83fb32335899558a224c8c7b83cd1bb37`。

## H1 历史先例：Counterfactual Multi-Agent Policy Gradients (COMA)

- 成功 Read URL：https://arxiv.org/abs/1705.08926；实际 PDF 页脚 v3，2024-12-11；方法为 AAAI 2018 先例。
- 实际读：§1动机、§4 pp.3–4，L435–498。
- 原句：“marginalises out ua, while keeping the other agents’ actions u−a fixed”。
- difference reward 原式 `D_a = r(s,u)-r(s,(u_-a,c_a))`；指出 simulator 与 default action 的代价。
- E：反事实边际信用与差分奖励已有；COMA 用 centralized critic，不等于执行自然语言下游重放。
- 没有重审 StarCraft 实验或全部收敛证明。

## H2 已知碰撞回读：MAPoRL

- 原成功 Read URL：https://arxiv.org/html/2502.18439v1；复用 B04 同版本 PDF 快照。
- 本 lane 只回读 Definition 1 及解释，L465–527，pp.5–6。
- 原句：“the impact of this solution on the future answers of all agents.”
- E：奖励所有人未来回答的影响已有；未重新审其效果/其余 §4.3 分析。
- SCoRe 不在本 lane 新读范围，不能将合同转述冒充本 lane 原文复核。

## 数据与检索范围

- 开发输入：pilot-v11-ordered-fixes-20261025 的 experience arm q10/q18/q27 及同 arm result。
- 实际读 consultations/receipts/actions/collaboration_events、成本与 native outcome；输入 hash 逐一见 raw-result.json。
- 无确认集、无新模型/GPU、无 SQL 执行；只做字符串采用与事件时序检查。
- 初始三条查询，pivot 两条；查询计划与 provider 失败保留在本 lane。
- GACA、survey、榜单、GitHub curated list 仅为未读线索，没有用它们证明机制或新颖性。
