# A07 sources：原始方法与阅读范围

读取日期：2026-11-11（Asia/Shanghai）；工具快照时间为 2026-11-10 UTC。
模式：Deep Search，有界 3 条初始查询、2 条定向后续查询；33 次脚本 HTTP 尝试。
搜索结果只用于发现；下列方法结论来自成功读取的原文片段。
全文被提取到本 lane 的 .deep-research/sources/，阅读范围以下列 locator 为准。

## S1. CLIN: A Continually Learning Language Agent for Rapid Task Adaptation and Generalization

- 原始作者论文：https://arxiv.org/html/2310.10134
- 读到的 PDF 显示 arXiv:2310.10134v1，2023-10-16；URL 未固定版本，身份以保存快照为准。
- 快照：REF-E729B16C7214030B / c5edf54a1b245f63b598049ce568ceae4b75de33aeb4854deed8d7794a029e8f。
- 阅读范围：§3.2–3.3，PDF pp.5–6，提取行 370–431；结果/限制 pp.9–10，行 895–929；摘要与 GEN-ENV/GEN-TASK 相关窗口。
- 重叠引文，§3.2："X is NECESSARY to Y"；"X DOES NOT CONTRIBUTE to Y"。
- 重叠引文，§3.3："meta-memory, abstracted across multiple episodes of solving different tasks in different environment configurations"。
- 失败引文，§4.3，行 923："CLIN repeatedly retrieves the former and hence failing at the task"。
- 紧邻句的 former 指 stove，另一个记忆为热源不足时用 oven/fire pit；不能把该例改写成未探索到替代工具。
- 作者边界，行 928–929：不同 initial conditions 导致问题，"improved memory representation" 留作后续。
- 支持：因果关系抽象、环境迁移与真实失败已有；不能支持目标 API 改版后的自动一对多绑定已完成或绝对不存在。

## S2. Echo — Experience Transfer for Multimodal LLM Agents in Minecraft Game

- 原始作者论文：https://arxiv.org/abs/2604.05533v1
- 版本/日期：v1，2026-04-07；reader 读取同版本 PDF。
- 快照：REF-0FD6FEEC7E9CB9FE / f3c8d11a2bbb6c0d6b561234dfb8c06fa9755cb838969a41bd53d1086401516d。
- 阅读范围：§3.1–3.3，PDF pp.3–5，提取行 336–641；§4.4 与 §5，pp.8–9，行 1134–1192；摘要/实验设置相关窗口。
- 重叠引文，§3.1："Procedural Axis" 捕获 "causal rules and state transitions"，并 "models sequences and dependencies"。
- 方法引文，§3.2，行 546–555：按五维 semantic similarity 检索 top-K；输出新 action sequences；"actions are executed and evaluated"。
- 因此结构、过程、功能、交互轴，以及执行验证，均不能作为本候选独有组件。
- 作者限制，§5，行 1176–1182："less effective in actively exploring unfamiliar environments"；依赖 prior knowledge/retrieval，information-sparse 设置表现较弱。
- 作者范围，行 1183–1192：主要评于 Minecraft，规则简单一致；真实世界更歧义、更复杂。
- 不将作者 limitation 当作本轮已测的 API drift failure；也不把只存 successful CSD 推成所有失败经验完全不处理。

## S3. MemCo: Memory-Centric Collaboration for Generalizing LLM Agents to Unseen Environments

- 原始作者论文：https://arxiv.org/abs/2610.07376v1
- 版本/日期：v1，2026-10-05；reader 读取同版本 PDF。
- 快照：REF-F0473A7BBB56BE04 / 9d97d7bc4ca9b6ff5b0234dceff8e809b9dea858c7eb35f045a26bb33b69a7dd。
- 阅读范围：§3.4，PDF pp.4–5，行 320–415；decision-time selection 窗口；Appendix B.3.1–B.3.3，pp.22–24，行 1802–1929；Appendix E.1，p.34，行 2758–2773；Limitations 窗口。
- 决定性输入边界，§3.4，行 360–362："replacing concrete entities where supported by the benchmark-specific task-role mapping"。
- Algorithm 5 第 8 行，p.23："Replace a stored entity by a task role when the task representation supports that mapping; otherwise retain it as an applicability constraint."
- 附录 E.1，p.34："Role-level examples assume that a concrete entity has a supported task-role mapping"。
- 重叠引文，B.3.1：保留 "applicability conditions, action order or state–action relation, and outcome"。
- B.3.3 说明 global merge 不用 embedding/LLM 判断等价，而按抽象后的 exact key；这不证明其整个上游抽取不用 LLM。
- 支持：确认 benchmark-specific/包装器给定的角色映射是输入（其构建自动化程度本轮未核验）；不支持“没有该映射一定失败”的量化主张。

## S4. Managing Procedural Memory in LLM Agents: Control, Adaptation, and Evaluation (AFTER)

- 原始作者论文：https://arxiv.org/html/2606.23127v1
- 版本/日期：v1，2026-06-22；reader fallback 同版本 PDF。
- 快照：REF-05E605D819F71CC6 / 401886942605c318da1cca397b5509fdfebaffc7e787860639ca65251c78e2b5。
- 阅读范围：§2.2–3.2，PDF pp.3–4，行 287–414；§4.4，p.6，行 864–969；Limitations，p.7，行 992–1025；摘要/介绍窗口。
- 方法：任务到最小 skill set 注释固定（行 317–320），将 skill quality 与 retrieval quality 分开。
- EVOLUTION 使用 COLLECT–DIAGNOSE–REVISE–PROMOTE，并记录 skill 版本/trace lineage。
- 自然负迁移，§4.4，图 5/正文行 920–935：pdf skill 跨 PM/DS 角色迁移损失 -4.8 至 -7.5 points。
- 作者解释："different roles use the same skill for different purposes"。
- 不把跨角色结果写成跨 API 改版证据，不把该结果与本轮 SQLite 查询混合统计。

## S5. GATE: Graph-based Adaptive Tool Evolution Across Diverse Tasks

- 原始作者论文：https://arxiv.org/html/2502.14848v1
- 版本/日期：v1，2025-02-20；初始 arXiv abs 阅读仅取得摘要，后来一次 HTML 替代成功。
- 摘要页 URL：https://arxiv.org/abs/2502.14848v1 （仅作读取失败边界记录）。
- 方法快照：REF-CC266BB600F3BE72 / d0955441d53912a04d84e80e4b5a0901c6f703bd8b91fc2d09d52fd06cc3c7ac。
- 阅读范围：HTML §2.1–2.3，行 211–720；§8 Limitations，行 2368–2371；摘要与结论相关窗口。
- §2.2：图边来自 implementation 的 tool invocation dependencies；basic tools 是 pre-defined by humans，composed tools 在 training 创建。
- §2.3 Tool Creation：优先组合 retrieved tools；Tool Merging 用 Smith-Waterman 衡量 structural similarity。
- §2.3 Self-Check，行 610–617："generating a few test cases to prevent execution errors"，失败会 iterative refinement。
- 关键重叠：依赖图、自动组合工具、测试反馈都已出现；新候选不能仅把这些组件重新命名。
- 已读段落未给固定旧工具经验对未知新 API 非同构分解的专门协议；未完整审计全部评测，不作全论文不存在结论。
- 失败记录：初读 PDF/abs fallback 只得 6,520 字摘要页面，尽管工具 content_scope 写 full_text；本报告人工将其限制为摘要。
- 只改用一次 HTML，取得 88,425 字方法正文后停止该源重试。

## L1. EGAB 本地已公开记录（项目证据，非新增方法论文）

- 文件：/home/lzh/workspace/projects/agents/research/egab/paper/novelty-screen-20261111.md，全文。
- 文件：/home/lzh/workspace/projects/agents/research/egab/history/docs/sab-cft-transfer-20261013.md，全文 62 行。
- 文件：/home/lzh/workspace/projects/agents/research/egab/history/docs/sab-boundary-transfer-20261013.md，全文。
- 文件：/home/lzh/workspace/projects/agents/research/egab/scripts/run_sab_interface_transfer.py，行 1–约 150。
- 文件：/home/lzh/workspace/projects/agents/research/egab/docs/operation-memory.md，行 1–90。
- 文件：/home/lzh/workspace/projects/agents/research/egab/docs/appworld-episode.md，行 1–110。
- CFT 报告行 29 明确说明两增强组手工选择同五个接口；行 33–41 记录 clean docs 补充对照与人工成本限制。
- 本轮在 history/artifacts 和 artifacts 的相应引用位置未找到 summary/validation，未核验原始轨迹。
- 源 runner 有手写 SELECTED、ERRATA、OBJECTS，因此不能把历史说明实验说成自动工具绑定。
- 操作经验文档行 16–20：工具、条件、阶段与预算由宿主提供；这只是现有接口事实，不证明将来不能自动学习。

## 本轮探针与剩余缺口

- probe.py 与 raw-result.json 是本轮 stdlib SQLite 真实执行；设计为小构造例，非自然 benchmark。
- 没有使用任何外部论文成绩作为 EGAB 成绩。
- automatic API migration/program synthesis 补充查询返回低相关结果，未读到足够近的方法；该领域 novelty 仍为 ?。
- 三个初始查询和两次后续查询均保存在 .deep-research/searches/；DuckDuckGo challenge 造成 partial，但其他原始来源可读。
- 停止原因：五篇最近方法相关正文已读；宽泛主张碰撞明确；一次 pivot 仍未超过强简单基线，缺少自然成对工具变化数据。
