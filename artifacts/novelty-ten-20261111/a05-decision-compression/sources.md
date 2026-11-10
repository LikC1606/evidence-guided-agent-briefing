# a05 原始来源与阅读范围

检索日：2026-11-11（缓存 UTC 为 2026-11-10）。E=已读正文，I=推断，?=待验证。
共有 5 个主要方法近邻；S6 仅为 information-bottleneck 理论背景。
所有下列正文均经 research.py Read 获取，后按本地行号回查相关方法和限制。
“full_text”是提取范围；未声称逐字阅读全部参考文献、实验附录和实现代码。

## S1 — LongLLMLingua

- 标题：LongLLMLingua: Accelerating and Enhancing LLMs in Long Context Scenarios via Prompt Compression。
- 版本/日期：ACL 2024 正式 PDF。
- 实际引用 URL：https://aclanthology.org/2024.acl-long.91.pdf
- 页面入口：https://aclanthology.org/2024.acl-long.91/
- 阅读：Introduction；§4.1 pp.3–4；§4.2/subsequence recovery；相关 ablation 窗口。
- 关键正文：§4.1 contrastive perplexity = perplexity(x_i|x_<i) − perplexity(x_i|question,x_<i)。
- 原文定位：提取文本 L415–445，p.4；“equivalent to conditional pointwise mutual information”。
- 支持重叠：早已使用问题条件导致的分布变化，而非纯信息熵或短摘要。
- 剩余边界：所读方法以 question-token association 为目标；不等于本轮已测动作对联合效用。
- 快照：REF-CA073C8631CBAA1F / 82ed8347bc54192c84f9db426f8604cc1af070b1c4698b1afa8d5cd243df5a16。

## S2 — LLMLingua-2

- 标题：LLMLingua-2: Data Distillation for Efficient and Faithful Task-Agnostic Prompt Compression。
- 版本/日期：PDF 内 arXiv:2403.12968v2，2024-08-12；请求 URL 未显式指定版本，以下为本次实际快照。
- 实际引用 URL：https://arxiv.org/abs/2403.12968
- 阅读：Abstract/Introduction；§3 数据蒸馏概览；§4/§4.1 token classifier。
- 原文：§4 “We formulate prompt compression as a binary token classification problem (i.e., preserve or discard)”。
- 定位：L521–575，pp.5–6；双向 encoder 与保留概率决策。
- 支持重叠：忠实的可提取压缩、双向上下文不是新机制。
- 剩余边界：题名和设置明确 task-agnostic；不能据此推断 task-aware 基线很弱。
- 快照：REF-31FF4C063D859C9D / 5fc8039f3cec5d7ac230d03e4f10f8eef7ae1f92fbef03725ec0a2d3864fee12。

## S3 — ACON

- 标题：ACON: Optimizing Context Compression for Long-horizon LLM Agents。
- 版本/日期：arXiv:2510.00615v3；正文标注 ICML 2026/PMLR 306；初版 2025-10-01。
- 实际引用 URL：https://arxiv.org/abs/2510.00615v3
- 阅读：§3.1–3.4，pp.3–5；Appendix D qualitative descriptions p.21；相关成本段 p.9。
- 原文：§3.2 context 包含 “causal relations ... evolving states ... preconditions ... decision cues”。
- 定位：L399–450，pp.3–4；§3.3 图示/指南优化；L2420–2445，p.21。
- 自然失败：Appendix D 说明 naive prompting 丢失 JSON 格式并遗漏关键 `play_music` API，优化版保留。
- 支持重叠：从真实 agent 失败改进保留条件、状态和依赖的压缩已经存在。
- 剩余边界：该例没有证明联合事实缺失；它恰是 ACON 已修好的 naive 压缩失效。
- 限制：未下载或执行 microsoft/acon；不能声称已拿到其全部原始失败日志。
- 快照：REF-3E37ACFF8D6DB9D4 / 13c95331c5e32dc1c1057af8e4987b1d8937810653cbb19ba631baa3fe1f298b。

## S4 — CICL / Decision-Aware Memory Cards

- 标题：Decision-Aware Memory Cards: Counterfactual-Inspired Context Selection and Compression for Tool-Using LLM Agents。
- 版本/日期：arXiv:2606.08151v4，2026-09-21；初版 2026-06-06。
- 实际引用 URL：https://arxiv.org/abs/2606.08151v4
- 阅读：§3.1–3.6，pp.4–6；§4评测范围；§5.3–5.6；§6限制与Conclusion。
- 原文：§3.1 “whether c would change the next action or expected success under the agent policy”。
- 定位：L155–217，pp.4–5，Eq.1–3；L248–290，pp.5–6，graph/cards/packing。
- 重要限定：C− 是已经组装的上下文；图含 precondition/conflict 边，支持一跳邻居。
- 反证：§5.4/Table7，L731–825，pp.10–11，budget120 summary simulated success .11，card .06。
- 限制原文：§6 “typed cards can lose lexical detail, and strong baselines remain competitive”。
- 支持重叠：动作改变效用、necessity、风险、预算压缩与卡片几乎直接覆盖宽泛想法。
- 剩余边界：本文没有验证显式两两扰动在自然任务中的额外价值；也没证明其无法隐式处理。
- 快照：REF-E7ACACF1821F9A72 / 3c0a7146d86348bb9788be2d0177da00e55bfbc68f3422ba895988b0064953a5。

## S5 — Coca-Cola

- 标题：Tools Need Not Speak in Text: Latent Context Compression for Agents。
- 版本/日期：arXiv:2611.06500v1，2026-11-04。
- 实际引用 URL：https://arxiv.org/abs/2611.06500v1
- 阅读：§3.2–3.5，pp.4–6；§5.3上下文 ablation/§5.4例子，p.11。
- 原文：§3.4 Eq.11 “L = λ_KL D_KL(p_full || p_latent) + λ_CE CE(y_t+1,p_latent)”。
- 定位：L430–509，pp.5–6；context-aware encoder、frozen actor、LoRA/adapter。
- 原文：模型学习 “action-sufficient latent tokens without reconstructing the original tool observations”。
- 支持重叠：按下一动作分布而非文本还原监督压缩已有直接实现。
- 剩余边界：latent 模型可编码联合关系；不能仅凭没有显式 pair term 宣称能力缺失。
- 资源边界：未检查下载权重/运行实现；其 embedding/gradient 接口不等于普通黑盒摘要调用。
- 快照：REF-ED4B9B8866C9A4D1 / 3e2fb068b2c849d481e3f78c5dfaf8e3be40e800d51ea803e733913e38e04daa。

## S6 — CIB，理论背景

- 标题：Reasoning as Compression: Unifying Budget Forcing via the Conditional Information Bottleneck。
- 版本/日期：arXiv:2603.08462v3，2026-11-04；正文标注 NeurIPS 2026。
- 实际引用 URL：https://arxiv.org/abs/2603.08462v3
- 阅读：Abstract/Introduction；§3 pp.3–4，attention/side-information/CIB objective。
- 原文定位：L212–230；decoder 直接访问 prompt，标准 IB 的 Markov 假设不直接适用。
- 支持重叠：按决策/答案所需信息定义压缩，并非一般新原则；不能重新包装充分统计量。
- 边界：对象是 CoT，不是本轮 agent joint-evidence 方法；不拿它当自然 agent 失效证据。
- 快照：REF-E0CABB064E5BCF9A / 41ee2124d9a3bb2677a1ef57906b4bf380537864541bb39c3470a8f3ea053c01。

## 检索与停止记录

- 初始 3 个 query 见 search-plan.json；另定向 ACON 与 prompt-compression/information-bottleneck 两次。
- AnySearch 初始超时，DDG 初始超时，后续 ACON 查询 DDG challenge；已用可读 arXiv/ACL 原文。
- 没有在阻塞来源上重复等待，没有依据 search snippet 作方法结论。
- 未展开 CICL 引用中的 causal-memory/RepoShapley 文献树，故不声称彻底排除了更细的 group-selection prior art。
- 停止原因：宽泛重叠已充分；pivot 缺自然失败且强 baseline 可解释，不值得继续扩搜凑新颖性。
