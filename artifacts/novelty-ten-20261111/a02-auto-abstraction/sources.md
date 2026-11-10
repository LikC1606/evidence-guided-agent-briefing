# A02 原始文献证据

本轮检索日：2026-11-11（Asia/Shanghai）。范围是自动经验抽象、可执行条件/效果和执行反例修订。完成 2 个发现查询；以下 3 篇成功取回全文并读取相关方法，另 1 篇只读取部分 HTML。全文已取回不表示逐字阅读整篇。

## S1 — AutoGuide

- 标题：AutoGuide: Automated Generation and Selection of Context-Aware Guidelines for Large Language Model Agents。
- 版本：arXiv:2403.08978v2（2024；本轮未独立提取 v2 的具体更新日）。
- 成功 Read URL：https://arxiv.org/html/2403.08978v2
- 证据文件：`read-autoguide.json`；缓存正文 `.deep-research/sources/REF-BCCEB5AE51705C17/716d3d84e1e70124957ca909e2d32cb8dea20f613f3629b70a03aa77bb72b661.txt`。
- 已读范围：§3.2、§3.3、Appendix A；全文提取 78,776 字符，无截断。
- 重叠证据，§3.2：“generates a set of context-aware guidelines by utilizing pairs of contrastive trajectories from offline data”。该节从不同回报轨迹中识别上下文，生成条件式自然语言规则。
- §3.3 根据当前部分轨迹生成 context，再匹配、筛选 guidelines。自动抽取条件、对比成功失败经验、按上下文检索均已有覆盖。
- 边界证据，Appendix A：“there lacks a standardized method for quantifying the quality of generated contexts and selected guidelines”。同时明确指出离线经验多样性限制效果。
- 对本候选的意义：文本条件匹配必须是强基线；程序化谓词并不天然优于本方法。该来源不证明“自动词表修订”不存在于其他工作。

## S2 — Contract2Tool

- 标题：Contract2Tool: Learning Preconditions and Effects for Reliable Tool-Augmented LLM Agents。
- 作者：Rahul Suresh Babu、Laxmipriya Ganesh Iyer。
- 版本/日期：arXiv:2606.07904v1，PDF 首页标记 2026-06-05。
- 成功 Read URL：https://arxiv.org/pdf/2606.07904v1
- 证据文件：`read-contract-pdf.json`、完整 `contract2tool.pdf`、`contract2tool.txt`；全文 10 页、41,955 字符。
- 已读范围：§IV.A–E、§V、§VIII.E、§IX，尤其 PDF p.4、p.9。
- 重叠证据，§IV.B–D：从 metadata、schema、documentation、traces 生成 requires/produces；“Failed traces, when available, can suggest missing preconditions.” 因而不能声称它不支持失败轨迹。
- 具体限制，§IV.C/p.4：“This layer assumes a predefined canonical state-variable vocabulary for the benchmark or deployment environment.”
- §IX/p.9：“The experiments also assume a fixed canonical vocabulary of task-state variables. In practice, defining this vocabulary is itself a design challenge.”
- §IX/p.9：真实轨迹可能稀疏、有噪声、偏向常用工作流；实验主要使用 “controlled mocked task trajectories”。这是已核实的实验边界，不是本文方法永久无法扩展的证明。
- 对本候选的意义：最接近的工具场景基线；必须给它同样的文档和真实轨迹，并允许合理的固定词表生成与归一化。只能检验动态词表/绑定修订是否额外改善迁移。
- 读取失败记录：ResearchGate 链接首次 403，记录于 `read-contract2tool.json`；已由上面的原始 arXiv PDF 成功替代，不算未读论文。

## S3 — Voyager

- 标题：Voyager: An Open-Ended Embodied Agent with Large Language Models。
- 版本：arXiv:2305.16291（2023；成功返回 URL 不含 v 号，本轮未另核精确版本日期）。
- 成功 Read URL：https://arxiv.org/html/2305.16291
- 证据文件：`read-voyager.json`；缓存正文 `.deep-research/sources/REF-06008C04E55366DA/79c45e38ad77aed558de97282d203f9063a50d12c613fe44745b641180a5e263.txt`。
- 已读范围：§2.2、§2.3、§3.1–3.2；全文提取 119,386 字符，无截断。
- 重叠证据，§2.3：“environment feedback, execution errors, and self-verification” 用于程序改进；每轮执行后把反馈、错误放回下一轮代码修订，在验证完成后加入 skill library。
- §2.3 原句：“This iterative process repeats until self-verification validates the task’s completion, at which point we add this new skill to the skill library”。因此“错误驱动可执行经验修订”本身已有直接先例。
- §2.2 存储可执行技能代码，并以任务计划和环境反馈检索；可执行知识库与组合技能也不能直接算新贡献。
- 对本候选的意义：程序修复和抽象空间修订必须区分；该文方法直接覆盖前者，本文阅读不支持对整个代码技能文献的排他性结论。
- 本地 `voyager.pdf` 和直接下载的 `voyager.html` 不完整；本报告采用成功取回的 CLI HTML 正文，不用不完整 PDF 证明全文结论。

## S4 — SCALAR（部分读取）

- 标题：SCALAR: Learning and Composing Skills through LLM Guided Symbolic Planning and Deep RL Grounding。
- 版本：arXiv:2603.09036v1；发现记录标记 2026-03-10，具体日期本轮未用元数据接口复核。
- 原始 HTML 尝试 URL：https://arxiv.org/html/2603.09036v1
- 读取状态：直取 HTML 在超时前获得约 715 KB，原响应约 947 KB；`scalar.html`、`scalar-partial.txt`。CLI PDF Read 未完成（`read-scalar.json` 为空）；不得说完整阅读该文或据此否定其未读部分。
- 实际已读正文：§3.1 的抽象函数 φ:S→Z、§3.2、§4.4 Trajectory Analysis 和 Appendix B.5 正文；不只依赖目录同名标题。
- §4.4：记录首批成功轨迹的抽象起点、中间状态和终点，给 LLM 修订 operator 规范。因此“轨迹驱动修正前提/效果”已有直接重叠。
- B.5 原句：“SCALAR assumes skills can be specified using a fixed symbolic vocabulary, meaning preconditions and postconditions must be expressible within the predefined state encoder and labeling map.”
- B.5 还明确提出三个 future directions：联合学习 symbolic encoder/skill policies、当新概念出现时在线扩充 vocabulary、用 VLM 直接从 observations grounding。
- 关键限定：自动扩充词表已被作者明确提出为未来方向；不能把该概念当作本次发现的全新想法。可研究的差异只能是具体机制、公开工具轨迹设置和实测改进。
- 部分正文也说明轨迹分析能修正词表内数量错误，定性结构保持固定。这支持一个有边界的改进假设，不证明创新已经成立。

## 停止范围

不再等待大型 SCALAR PDF；已有 3 篇完整原始正文及 1 篇标明边界的部分正文足以判断本轮候选的重叠与缺口。没有搜索到的工作不视为不存在。尚未完成经典 predicate invention、CEGAR/CEGIS、action-model learning 的全面排他审查；报告不对这些概念主张首次。
