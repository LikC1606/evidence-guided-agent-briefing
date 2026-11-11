# B01 原始来源与实际阅读范围

检索日期：2026-11-11；正文经deep-research Read保存，PDF提取完整不等于逐页阅读。
网页引用URL均为成功Read返回的citation_url；精确版本及最终PDF身份另列。
快照元数据保存在`.deep-research/sources/REF-*/metadata.json`，包含hash、页码、时间与body_path。
正式归档可保留metadata/本文与摘录，不必重新发布论文全文。

## 1. CaRT: Teaching LLM Agents to Know When They Know Enough

- 版本：2510.08517v1，2025-10。
- 引用：https://arxiv.org/html/2510.08517v1
- 实际PDF：https://arxiv.org/pdf/2510.08517v1
- REF：REF-53D214D38E2142A7；snapshot `5655783914e320fe816af1e206d4dcd4615b656783a4652bff6977351872b683`。
- 实际读：摘要/引言，§3–4.1（提取行108–250，pp3–5），部分消融（545–595）。没有逐页读附录和全部实验。
- 原文：“CaRT fine-tunes LLMs using counterfactual pairs of trajectories, one where termination is appropriate and a minimally modified version of the same trajectory where it is not.”（摘要，跨行排版）
- §4.1原文：“termination decisions in real interactions are often confounded by spurious correlations.”
- 决定性重叠：学习停止、比较继续/终止、利用最小必要信息改动和理由已经实现；不是只做长度阈值。

## 2. RIVO: Lightweight Adaptive Rerouting for Deep Research Agents

- 版本：2610.15910v2，2026-10。
- 引用：https://arxiv.org/abs/2610.15910v2
- 实际PDF：https://arxiv.org/pdf/2610.15910v2
- REF：REF-F1E9A6A98E133AD4；snapshot `34cc85c07044095d8c932e622b7613fc4ea4d77dcbbaefe871e8b329be74add3`。
- 实际读：摘要/相关工作、§3–4.3（130–370，pp3–5）、基线窗口（484–595）、阈值消融窗口（704–743）。未逐页读证明、附录和全实验。
- §4.2原文：“A high-confidence provisional answer triggers STOP.”
- §4.2原文：“The decision is promoted to REROUTE when”后接预测器判别公式。
- 原文：“We collect successful multi-turn Deep Research trajectories”并用gold answer辅助标注reroute/continue。
- 决定性重叠：训练的过程调整和效用优化已存在；本轮不能把一般搜索闭合控制作为新。

## 3. Over-Searching in Search-Augmented Large Language Models

- 版本：2601.05503v1，2026-01。
- 引用：https://arxiv.org/html/2601.05503v1
- 实际PDF：https://arxiv.org/pdf/2601.05503v1
- REF：REF-EDCF9F4F069DD8A8；snapshot `2a01eaef668c5e8e8f658e2b73da56fd7be1ba41778ba8b500dd23b6d7f9b42d`。
- 实际读：摘要/动机、§3.1窗口、§5.2（810–880，p7）、§5.4及limitations（1008–1068，pp8–9）。未读全部模型细表和全部提示附录。
- §5.2原文：“negative documents indicating unanswerability (e.g., uncertainty statements, contradictions).”
- §5.4原文：“Few-shot learning achieves the strongest abstention improvements but incurs the largest answer accuracy reduction”。
- limitations原文：“our unanswerable queries in OverSearchQA are curated from existing benchmarks rather than collected from real-world search logs.”
- 决定性边界：文章的negative evidence主要是明确负面内容；不能把它的效果转换为空结果的否定效力。
- 论文报告的synthetic negative corpus augmentation是已做实验；systematic architectural changes是future work，未当已实现。

## 4. Sufficient Context: A New Lens on Retrieval Augmented Generation Systems

- 版本：2411.06037v3；ICLR 2025会议稿，首发2024-11。
- 引用：https://arxiv.org/abs/2411.06037v3
- 实际PDF：https://arxiv.org/pdf/2411.06037v3
- REF：REF-CC4DCC1399B9803F；snapshot `f9f8d049ed9f7f8bedeeeaa6555d3a8ddf150d9e9360b267701a59255f0457f9`。
- 实际读：摘要/引言、§3.1–3.2（190–280，p4–5）、§5.1（570–620，pp8–9）、limitations（715–748，p10）。未读完整finetuning、全部数据实验与附录。
- 定义原文：“there exists an answer A′ such that A′ is a plausible answer to the question Q given the information in C.”
- 方法原文：“We combine the binary sufficient context label with the self-rated answer probability”。
- limitations原文：“we could have used our autorater to iteratively judge whether to retrieve more or answer the question.”
- 决定性重叠：充分性+置信拒答是强简单对照；迭代检索只被列作未来方向，不能冒称该文已做。

## 5. Honest Lying: Understanding Memory Confabulation in Reflexive Agents

- 版本：2605.29463v2，2026-05/06。
- 引用/实际PDF：https://arxiv.org/pdf/2605.29463v2
- REF：REF-3A4F6D2EDE11629D；snapshot `309ecea19188bf1437d29f8fa70f554f76ebf5566ceb453b52a213a3de5c178d`。
- 实际读：摘要/贡献、§4.2–4.4开头（190–300，pp3–4）。未逐页阅读缓解方法、全部实验、附录。
- 原文：“location confabulation, where the agent follows a search sequence from a previous environment layout across trials 0–2”。
- 原文：“Correlation between RRR and trials-to-solve is not causal evidence”。
- 用途：最近经验固化的自然失败，且明确无记忆消融是必要控制；不当作负证据闭合的直接证明。
- 摘要提到programmatic feedback extraction；本轮未深读其实现，所以不对实现细节作进一步断言。

## 本地直接材料

- 主仓HEAD按共享合同固定；本轮未修改主仓。
- 真实receipt：`artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run/pick_and_place-control-04--notice_absent.json`，实际读`initial_observation`、`trace`全27动作，以及开头模型输入；未读取hidden gamefile。
- 文档：`docs/database-experience-benchmark.md`，实际读开头至115行及305–345行；q27/q36为报告级动机。
- 对应SQL原始回执本轮不可得；没有把文档中的分数当作独立复算。
- 搜索有DuckDuckGo challenge，其他渠道提供部分结果；空渠道/失败不说明无相关工作。
- 搜索plan及结果保存在本lane `.deep-research/searches/`；读取范围与上述文字一致，未把全文fetch冒充全文阅读。
