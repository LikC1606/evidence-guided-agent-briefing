# A01 原始来源与阅读范围

以下三篇均读到原文方法；检索摘要只用于发现，不作为方法证据。
本地 TXT 行号只是本次快照定位，章节名是稳定定位。

## S1 — iAgents

- 论文：Wei Liu et al., **Autonomous Agents for Collaborative Task under Information Asymmetry**。
- URL：https://arxiv.org/html/2406.14928v2
- 元数据：https://arxiv.org/abs/2406.14928v2
- 日期：v1 2024-06-21；所读 v2 2024-10-17，NeurIPS 2024。
- 阅读：HTML 原文 §3.1–3.4、§4 benchmark 结构、§6.1–6.2 部分分析、§7 局限。
- 快照：`iagents.html`、`iagents-fulltext.txt`；正文 TXT 149–185 行为机制。
- 关键原文：§3.3 “Before each utterance, the agent reviews its plan to identify which unknown rationale to inquire about and then updates the plan based on the responses received.”
- 关键原文：§3.4 “the query of these two kinds of memories is decided by agents based on observations of previous executions”。
- 重叠：缺失信息计划、主动交换、检索、随观察更新均有直接覆盖。
- 有限差别：本候选希望获得当前工具执行产生的新证据，而非主要交换已存储的用户资料；是否具有研究新颖性未证。
- 注意：`read-iagents.json` 最终回退到 arXiv landing page，其 `full_text` 标记不能视为真正论文全文。
- 随后成功获取上述 342KB HTML 并实际阅读方法；方法论判断来自 HTML，不来自 landing abstract。
- 早先 `iagents.pdf` 下载中断，是不完整文件，未作为读过的全文。

## S2 — Deliberative Collaboration

- 论文：**LLM Agents for Deliberative Collaboration: A Study on Joint Decision Making Under Partial Observability**。
- URL：https://arxiv.org/abs/2607.06157v1
- 日期：v1 2026-07-07。
- 阅读：§2.1/§2.2、centralized baseline 相关段落、Limitations。
- 快照：`.deep-research/sources/REF-BC5AF6E48E3AF0CB/c21dfb141b7bcc4ba4fc8f629dc05abefe6214ef4b79a375140fed97c1e174a8.txt`。
- 定位：Algorithm 1 与之后约 247 行；centralized 约 546 行；Limitations 约 1075 行。
- 关键原文：“the environment state is fixed, so the underlying task is a single-stage joint decision problem with a terminal reward.”
- 重叠：私有互补观察、通过对话汇总，以及合并信息的 centralized 对照。
- 剩余范围：动态执行与信息获取行动不属于其固定状态问题；只是范围差别，非文献空白证明。
- 局限原文：“performance may be sensitive to agent architecture, prompt design, and tool interfaces.”
- 不使用其未独立复现的性能作 EGAB 效果证据。

## S3 — Emergence

- 论文：**Emergence: Overcoming Privileged Information Bias in Asymmetric Embodied Agents via Active Querying**。
- URL：https://arxiv.org/abs/2512.15776v1
- 日期：v1 2025-12-13。
- 阅读：§2.3–2.4、§3.1–3.5 全部方法、§4.1 部分任务结构、§5.4.1–5.4.2 局限。
- 快照：`.deep-research/sources/REF-08A4104E602F48E2/ae729aff8cb58ce0989150f9abce4c0762b86f6fc7be19c82d90b15f34811364.txt`。
- 定位：方法约 214–370 行；局限 775–831 行。
- 关键原文：§3.3.2，指令涉及局部不可见 landmark 时，Follower “triggers a ‘Pull’ query”，Leader 重新 grounding。
- 关键原文：§3.2 “single Gemini 2.5 Flash kernel”，且系统 prompt 禁止 Follower persona 访问 Leader state。
- 重叠：动态执行、非对称感知、局部可执行性检验、主动澄清都已直接覆盖。
- 剩余差别：真实分离信息权限与可核验来源，区别于单 context 双 persona；尚无收益证据，也不是单独算法创新。
- 原文局限承认可行成功率上界未确定及依赖 context 存历史；没有将“成功组查询更多”的相关性当作独立因果复现。
- 早先 `emergence.pdf` 不完整，未作为读过的全文；判断来自成功读取的上述 TXT。

## L1 — 本地正式记录及执行源

- 两个完整 campaign 各 108 条；准确列表、文件 hash 与检查结果见 `raw-result.json`。
- `probe.py` 只核对交付外部证据与交付前公共 observation，不分类 helper 参数知识或推理价值。
- 文档：`/home/lzh/workspace/projects/agents/research/egab/docs/alfworld-collaboration-benchmark.md:50`。
- 代码：正式 v3 `source/scripts/benchmark_alfworld.py:510–535,1460–1500`。
- 实例：正式 v3 `run/look_at_obj-control-05--notice_front.json`，公共 O12/O15 与 egab reply。
- 前置内容审计：`docs/egab-action-knowledge-research-20261016.md` §10，6 条轨迹/17 条经验/0 合格内容候选。
- 已失败方向核对：`paper/novelty-screen-20261111.md`。未把 action-only 闭环、状态匹配、证据 critic 或依赖撤销重新命名为创新。
