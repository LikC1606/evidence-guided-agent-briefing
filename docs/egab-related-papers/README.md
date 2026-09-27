# EGAB 相关论文资料集与特征综述

更新日期：2026-08-26

本目录围绕本仓库中的 EGAB（Evidence-Guided Experiment Planning）整理，而不是围绕其他领域中同名的 `EGAB` 缩写。这里的 EGAB 指：在固定预算下，向自主科研代理提供短小、可溯源的外部先验，并用在线公开实验反馈持续修正下一步实验选择，同时保留当前最优结果。

目录内容：

- `papers/`：从 arXiv 官方地址下载的论文 PDF。**PDF 未提交入本仓库**（体积与版权考虑），正文中标注的 `papers/*.pdf` 路径指向 GPU 服务器上的本地快照，完整性以 `SHA256SUMS` 为准；
- `manifest.csv`：论文编号、类别、相关性层级、官方页面和本地 PDF 路径；
- `references.bib`：由 arXiv 官方 BibTeX 接口导出的引用记录；
- `SHA256SUMS`：本地 PDF 的完整性校验值；
- 本文档：逐篇记录核心机制、实验特征、与 EGAB 的关系、可复用点和边界。

## 1. 检索范围与纳入标准

检索覆盖截至 2026-08-26 可公开获取的工作。主要检索概念包括：`evidence-guided experiment planning`、`LLM agent experimental design feedback`、`scientific Bayesian optimization LLM`、`controlled priors scientific discovery`、`autonomous scientist experiment manager`、`prompt optimization reflection`。元数据与 PDF 以 arXiv、OpenReview 和会议官方页面为准。

论文按三类纳入：

1. **A 类：直接方法依据**。与 EGAB 的外部先验、在线反馈、候选选择、预算控制或最优解保护直接相关。
2. **B 类：科研代理载体**。提供可让 EGAB 介入的完整或部分自主科研循环。
3. **C 类：评测与任务设计**。提供受控先验、科学任务、成本或执行正确性评测，可用于验证 EGAB 是否真的改善决策。

相关性层级定义：

- **P0**：直接检验 EGAB 核心机制或其关键反例；
- **P1**：可直接复用某个算法组件、数据集、评价协议或消融设计；
- **P2**：主要作为集成平台、下游任务或研究定位参考。

注意：下列论文并不一定引用或实现本仓库的 EGAB。这里的“相关”是经过方法对齐后的判断，不代表作者声称其方法属于 EGAB。
本次公开检索没有发现一篇以本仓库同一定义、同一名称直接发表的 EGAB 论文；因此本资料集是“方法与实验设计相关工作集”，不是“引用 EGAB 的论文集”。

## 2. 总体特征矩阵

| 编号 | 论文 | 类别/层级 | 先验或外部知识 | 在线反馈 | 搜索与保护机制 | 对 EGAB 的主要价值 |
|---:|---|---|---|---|---|---|
| 01 | PMLBmini | C/P1 | 低数据表格任务的经验规律 | 无代理反馈环 | 多模型基准、保留简单基线 | 外部策略简报与低数据任务来源 |
| 02 | Reflexion | A/P0 | 可无外部先验 | 标量或自然语言反馈 | 反思记忆驱动后续试验 | EGAB 紧凑在线反馈的直接参照 |
| 03 | ProTeGi | A/P1 | 初始提示与训练样本 | 错误样本生成文本梯度 | Beam search + bandit | “批评 -> 定向修改 -> 验证”机制 |
| 04 | AgentOptimizer | A/P1 | 初始函数/工具定义 | 下游任务得分 | 函数更新、回滚、早停 | 外层代理优化与最优状态保护 |
| 05 | MIPRO | A/P1 | 程序结构、数据、示例 | 下游指标与小批量评估 | 代理模型和元优化 | 任务/指标感知提案与预算化搜索 |
| 06 | ERM | A/P1 | 示例与历史反馈记忆 | 当前及未选反馈 | 反思记忆与示例检索 | 检验 EGAB 三事件窗口是否过短 |
| 07 | LLM Prompt Optimizer Audit | A/P0 | LLM 自身知识 | 错误反思 | 行为优化替代单步提示改写 | 说明“有反思文本”不等于正确归因 |
| 08 | Warm Starting BO | A/P1 | 相关历史任务 | 目标函数观测 | 联合模型、信息价值 | 为跨任务先验迁移提供统计学对照 |
| 09 | Principled BO with Human Experts | A/P0 | 专家接受/拒绝建议 | 观测结果校准专家可信度 | 数据驱动信任、no-harm、handover | 错误先验撤回与“不伤害”对照 |
| 10 | Asynchronous Expert Feedback BO | A/P0 | 稀疏专家偏好 | 异步、非阻塞反馈 | 贝叶斯偏好模型 | 外部知识无需每轮同步注入 |
| 11 | LLMs for BO in Scientific Domains | A/P0 | LLM 领域知识 | 基因/分子实验结果 | 反馈置乱检验、LLMNN 混合方法 | EGAB 必须通过的反馈敏感性反证测试 |
| 12 | PhysGym | C/P0 | 可控等级的物理先验 | 交互仿真观测 | 受限序贯探测 | 直接测量先验强度与环境复杂度交互 |
| 13 | MOOSE-Chem3 | A/C/P0 | 化学假设与功能结构 | 模拟实验反馈 | 聚类后逐轮假设排序 | 与 EGAB 最接近的实验反馈排序任务 |
| 14 | AI Scientist | B/P2 | 文献与研究模板 | 实验执行和自动审稿 | 端到端循环 | 早期完整自主科研载体 |
| 15 | AI Scientist-v2 | B/P1 | 研究上下文、无固定代码模板 | 实验与 VLM 审稿反馈 | 渐进式 agentic tree search | 多分支搜索条件下的 EGAB 对照 |
| 16 | Agent Laboratory | B/P2 | 人类给定研究想法 | 分阶段人类反馈 | 文献、实验、写作三阶段 | 人类反馈与 EGAB 自动先验的比较载体 |
| 17 | DeepScientist | B/P0 | 目标与累计 Findings Memory | 分层实验验证结果 | BO、多保真晋级、探索/利用 | 当前最重要的 EGAB 宿主系统 |
| 18 | SelfAI | B/P1 | 用户目标与结构化知识库 | 连续实验记录 | 最优停止、并行实验管理 | 预算终止和冗余试验控制对照 |
| 19 | EviGraph | B/P0 | 可溯源证据图 | 验证与一致性检查 | 局部重生成、图检查点 | 让 EGAB 建议与证据链、结果声明对齐 |
| 20 | ScienceAgentBench | C/P1 | 可选专家知识 | 程序执行结果 | 三次尝试、自调试 | 执行正确性、结果与成本的标准评测 |
| 21 | AstaBench | C/P0 | 受控搜索工具与任务上下文 | 多类科研任务结果 | 统一环境、成本和工具控制 | 避免模型/工具/成本混杂的综合评测 |
| 22 | ResearchAgent | B/P2 | 论文图和跨论文实体 | 多个审稿代理反馈 | 迭代想法修订 | 文献证据到实验提案的上游来源 |
| 23 | Scideator | B/C/P2 | 论文 purpose/mechanism/evaluation facets | 人机交互与新颖性反馈 | 距离可控检索、检索后重排 | 构造结构化、可核验的外部先验 |

## 3. A 类：直接方法依据

### 01. PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications

- **来源**：[arXiv:2409.01635](https://arxiv.org/abs/2409.01635)，本地 PDF 快照 `papers/01-pmlbmini-2409.01635.pdf`（未入库）。
- **主要特征**：包含 44 个样本量不超过 500 的二分类表格数据集，对 AutoML、表格深度学习和经典线性模型进行低数据比较；论文的重要观察是复杂方法并不稳定胜过逻辑回归。
- **与 EGAB 的关系**：它不是反馈控制算法，而是 EGAB 外部策略简报和实验 A 的任务依据。它支持“先保留可信简单基线，再把昂贵路线视为条件性选择”的短先验。
- **可复用内容**：数据集集合、低数据场景、简单基线、跨数据集聚合比较。
- **不可直接照搬之处**：其静态模型比较不包含 LLM 代理、多轮提案或反馈更新；必须在相同数据与预算上另加 `Base / EGAB / No-reflection` 控制臂。

### 02. Reflexion: Language Agents with Verbal Reinforcement Learning

- **来源**：[arXiv:2303.11366](https://arxiv.org/abs/2303.11366)，本地 PDF 快照 `papers/02-reflexion-2303.11366.pdf`（未入库）。
- **主要特征**：不更新模型权重，而是把标量或自由文本反馈转成语言反思，写入 episodic memory，影响后续试验；覆盖序贯决策、代码生成和语言推理，并比较不同反馈来源与注入方式。
- **与 EGAB 的关系**：EGAB 的“最近公开结果 + 当前/最优对比 + 下一动作理由”属于更小、更受约束的 verbal feedback 控制器。
- **可复用内容**：多轮试验结构、反馈类型消融、成功率/试验次数、固定代理下的有无反思比较。
- **关键差异**：EGAB 不维持无界记忆，也不额外调用独立反思代理；应把记忆长度和反思调用次数作为明确的计算预算差异。

### 03. Automatic Prompt Optimization with "Gradient Descent" and Beam Search (ProTeGi)

- **来源**：[arXiv:2305.03495](https://arxiv.org/abs/2305.03495)，本地 PDF 快照 `papers/03-protegi-2305.03495.pdf`（未入库）。
- **主要特征**：根据小批量错误样本生成自然语言“梯度”，据此编辑提示，再用 beam search 和 bandit 选择候选。
- **与 EGAB 的关系**：两者都要求反馈指向可执行的下一步变化，并用真实指标判断修改方向；ProTeGi 是多候选搜索，EGAB 每轮只允许一个合法动作。
- **可复用内容**：错误驱动批评、候选改写、固定评估集、搜索轨迹和最佳值随预算变化的曲线。
- **关键差异**：不能把 beam 宽度带来的额外评估预算隐藏在 EGAB 单提案预算内；比较时要按总调用数或总评估数匹配。

### 04. Offline Training of Language Model Agents with Functions as Learnable Weights (AgentOptimizer)

- **来源**：[arXiv:2402.11359](https://arxiv.org/abs/2402.11359)，本地 PDF 快照 `papers/04-agentoptimizer-2402.11359.pdf`（未入库）。
- **主要特征**：把代理函数定义视为可学习参数，由 LLM 根据下游表现修改函数，并使用回滚和早停；还分析学习曲线和跨域迁移。
- **与 EGAB 的关系**：提供“冻结 LLM 权重、在代理外层优化可执行配置”的直接定位，并与 EGAB 的 incumbent protection 相呼应。
- **可复用内容**：初始代理与优化后代理比较、逐轮学习曲线、回滚消融、跨任务迁移。
- **关键差异**：EGAB 当前优化的是下一实验动作和路由状态，而不是重写函数；过早回滚可能阻断需要多步才能显现的改进。

### 05. Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs (MIPRO)

- **来源**：[arXiv:2406.11695](https://arxiv.org/abs/2406.11695)，本地 PDF 快照 `papers/05-mipro-2406.11695.pdf`（未入库）。
- **主要特征**：联合优化多阶段 LM 程序的指令和示例，使用 program/data-aware 提案、小批量随机评估、代理模型和元优化处理跨模块 credit assignment。
- **与 EGAB 的关系**：两者都让提案看到任务、指标和程序上下文；MIPRO 展示了更强但更昂贵的搜索器。
- **可复用内容**：DSPy 任务、训练/验证划分、下游指标、优化调用预算、初始程序与优化程序比较。
- **关键差异**：EGAB 不应把 MIPRO 的代理模型、多候选评估或联合模块优化计作同等成本的单动作反馈循环。

### 06. Efficient and Accurate Prompt Optimization: the Benefit of Memory in Exemplar-Guided Reflection (ERM)

- **来源**：[arXiv:2411.07446](https://arxiv.org/abs/2411.07446)，本地 PDF 快照 `papers/06-erm-memory-reflection-2411.07446.pdf`（未入库）。
- **主要特征**：让反思受示例引导，并保存历史反馈和未被选择的反馈，用记忆支持后续示例检索；论文报告比 ProTeGi 更少的优化步数。
- **与 EGAB 的关系**：它直接挑战 EGAB 仅保留三个最近事件的紧凑窗口假设。
- **可复用内容**：无记忆、仅当前反馈、完整记忆对比；性能与优化步数双指标。
- **建议用途**：作为扩展消融，而不是默认加入 EGAB；先验证长记忆是否在相同 token 和评估预算下仍有收益。

### 07. Are Large Language Models Good Prompt Optimizers?

- **来源**：[arXiv:2402.02101](https://arxiv.org/abs/2402.02101)，本地 PDF 快照 `papers/07-llm-prompt-optimizer-audit-2402.02101.pdf`（未入库）。
- **主要特征**：审计 LLM 提示优化器，发现反思可能无法识别真实错误原因，并受模型先验知识偏置；语义上合理的反思也不保证产生适合目标模型的修改。
- **与 EGAB 的关系**：这是必须保留的反证文献。EGAB 不能用“反馈文本更合理”替代实际性能证据。
- **可复用内容**：错误原因识别审计、反思有效性与实际改进解耦、单步修改失败分析。
- **建议检验**：记录 `proposal_reason` 与真实增益的校准关系，并报告方向命中率、无效动作率和负增益后的转向率。

### 08. Warm Starting Bayesian Optimization

- **来源**：[arXiv:1608.03585](https://arxiv.org/abs/1608.03585)，本地 PDF 快照 `papers/08-warm-starting-bo-1608.03585.pdf`（未入库）。
- **主要特征**：对一系列相关优化任务建立联合统计模型，并以信息价值选择新评估点，而不是仅把上一任务最优点当作新起点。
- **与 EGAB 的关系**：EGAB 的冻结外部简报是轻量 warm start；该论文提供更严格的跨任务统计迁移对照。
- **可复用内容**：冷启动与热启动、相关性变化、达到目标值所需评估次数。
- **关键边界**：来源任务与目标任务不相关时，迁移可能误导；EGAB 应显式加入无关或错误简报条件。

### 09. Principled Bayesian Optimisation in Collaboration with Human Experts

- **来源**：[arXiv:2410.10452](https://arxiv.org/abs/2410.10452)，本地 PDF 快照 `papers/09-principled-bo-human-experts-2410.10452.pdf`（未入库）。
- **主要特征**：专家对下一查询点给出接受/拒绝标签，系统用数据校准信任；提出 handover guarantee 和面对错误甚至对抗建议的 no-harm guarantee，并在电池设计中验证。
- **与 EGAB 的关系**：最接近“外部建议只在有用时影响搜索、在线证据可覆盖错误建议”的形式化参照。
- **可复用内容**：正确率不同的专家、对抗建议、无专家基线、专家标签成本、信任随轮次变化。
- **建议用途**：将 EGAB 的简报建议视为待校准 adviser，报告建议采纳率、被反证后的撤回延迟和相对无建议臂的后悔值。

### 10. How Useful is Intermittent, Asynchronous Expert Feedback for Bayesian Optimization?

- **来源**：[arXiv:2406.06459](https://arxiv.org/abs/2406.06459)，本地 PDF 快照 `papers/10-asynchronous-expert-feedback-bo-2406.06459.pdf`（未入库）。
- **主要特征**：专家反馈随机、稀疏且异步到达，由独立线程学习贝叶斯偏好模型，不阻塞主 BO 循环；在合成和化学任务上研究效率与成本。
- **与 EGAB 的关系**：说明外部证据不必每轮重取，也不应阻塞实验；这与冻结简报加在线实验反馈的设计一致。
- **可复用内容**：反馈到达率、反馈质量、额外成本、主循环不等待反馈的设计。
- **建议用途**：未来把 EGAB 从一次性简报扩展为异步证据更新时，应单独报告等待时间和证据处理成本。

### 11. LLMs for Bayesian Optimization in Scientific Domains: Are We There Yet?

- **来源**：[arXiv:2509.21403](https://arxiv.org/abs/2509.21403)，本地 PDF 快照 `papers/11-llm-bo-scientific-domains-2509.21403.pdf`（未入库）。
- **主要特征**：在遗传扰动和分子属性发现任务中比较 LLM 实验设计代理与经典线性 bandit、GP 优化；把真实结果随机置乱后，LLM 代理表现几乎不变，据此指出其可能没有真正使用反馈；提出 LLMNN 混合方法。
- **与 EGAB 的关系**：这是 EGAB 反馈循环最关键的反事实测试来源。只要置乱反馈不降低 EGAB 表现，就不能声称 belief loop 在起作用。
- **可复用内容**：真实反馈/置乱反馈成对实验、经典优化器基线、同预算 regret 或 top-k discovery、先验推理与后验更新解耦。
- **必须加入的消融**：`EGAB + true feedback` 对 `EGAB + permuted feedback`，并固定简报、模型、候选池、种子和预算。

### 12. PhysGym: Benchmarking LLMs in Interactive Physics Discovery with Controlled Priors

- **来源**：[arXiv:2507.15550](https://arxiv.org/abs/2507.15550)，本地 PDF 快照 `papers/12-physgym-2507.15550.pdf`（未入库）。
- **主要特征**：在交互式物理仿真中让代理主动探测、序贯收集数据并推断物理规律；可控制先验知识等级和环境复杂度，提供假设准确度与模型拟合度指标。
- **与 EGAB 的关系**：这是目前最直接的“先验强度 × 任务复杂度 × 在线实验”受控测试床之一。
- **可复用内容**：不同知识等级、固定探测预算、环境复杂度分层、假设/模型双指标。
- **建议用途**：把 EGAB 的三类简报映射成零先验、自由文本先验和验证策略先验，并增加错误先验条件，检查在线反馈能否纠正。

### 13. MOOSE-Chem3: Toward Experiment-Guided Hypothesis Ranking via Simulated Experimental Feedback

- **来源**：[arXiv:2505.17873](https://arxiv.org/abs/2505.17873)，本地 PDF 快照 `papers/13-moose-chem3-2505.17873.pdf`（未入库）。
- **主要特征**：把假设排序改成由已测试假设结果驱动的序贯任务；用 30 个化学研究问题、124 个带文献实验结果的假设验证模拟器，并通过功能聚类把已观察反馈迁移到未测试假设。
- **与 EGAB 的关系**：问题形式与 EGAB 高度一致：在有限实验次数内，用先验结构和在线结果更快找到高质量假设。
- **可复用内容**：候选假设集、模拟反馈、Spearman 趋势一致性、逐轮排名、预实验排序基线和无聚类/有限反馈消融。
- **关键边界**：模拟反馈依赖相似性和平滑性假设；对 EGAB 的结论必须与真实执行任务分开报告，不能把模拟命中直接写成真实科学发现。

## 4. B 类：科研代理载体

### 14. The AI Scientist

- **来源**：[arXiv:2408.06292](https://arxiv.org/abs/2408.06292)，本地 PDF 快照 `papers/14-ai-scientist-2408.06292.pdf`（未入库）。
- **主要特征**：覆盖想法生成、代码修改、实验、可视化、论文写作和自动审稿，原始系统依赖人工提供的代码模板，在三个机器学习子领域演示端到端研究。
- **EGAB 接入点**：想法之后、执行之前的实验选择，以及实验结果返回后的下一轮路由。
- **适合比较的特征**：端到端产物、每篇成本、自动审稿分数、实验是否执行成功。
- **风险**：自动审稿分数并非真实科学有效性的充分代理；EGAB 效果应优先落在实验决策效率而不是最终论文文风。

### 15. The AI Scientist-v2

- **来源**：[arXiv:2504.08066](https://arxiv.org/abs/2504.08066)，本地 PDF 快照 `papers/15-ai-scientist-v2-2504.08066.pdf`（未入库）。
- **主要特征**：取消固定代码模板，引入由 experiment manager 管理的渐进式 agentic tree search，并用 VLM 反馈改进图表和文稿。
- **EGAB 接入点**：作为 tree search 的分支先验或节点排序器，EGAB 可提供证据支持的首选方向，在线结果再改变分支优先级。
- **适合比较的特征**：分支数、失败分支成本、达到接受阈值的计算、最佳节点轨迹。
- **公平性要求**：若 Base 使用多分支而 EGAB 每轮单提案，必须按总执行实验数和模型调用成本匹配，不能只匹配树深度。

### 16. Agent Laboratory

- **来源**：[arXiv:2501.04227](https://arxiv.org/abs/2501.04227)，本地 PDF 快照 `papers/16-agent-laboratory-2501.04227.pdf`（未入库）。
- **主要特征**：从人类研究想法出发，依次完成文献综述、实验和报告写作；允许人在各阶段反馈，输出代码仓库和研究报告。
- **EGAB 接入点**：用验证过的短策略简报替代或补充实验阶段的人类指导，并保持其他阶段不变。
- **适合比较的特征**：无反馈、人类反馈、自由文本简报、验证简报四臂；成本、代码执行、专家评价。
- **关键边界**：人类反馈可能包含未显式计价的高质量推理，不能把它与一次自动简报直接视作等成本条件。

### 17. DeepScientist: Advancing Frontier-Pushing Scientific Findings Progressively

- **来源**：[arXiv:2509.26603](https://arxiv.org/abs/2509.26603)，本地 PDF 快照 `papers/17-deepscientist-2509.26603.pdf`（未入库）。
- **主要特征**：面向人类指定目标进行长周期自主发现，把过程形式化为 BO，并用 `hypothesize -> verify -> analyze` 的分层评估和累计 Findings Memory，在多保真层级中晋级有希望的发现。
- **EGAB 接入点**：EGAB 应作为 DeepScientist 上的外部实验规划工具，介入 hypothesis proposal、验证路线排序和失败后的 pivot，不替代执行器与评价器。
- **适合比较的特征**：固定目标、相同 DeepScientist 版本、相同模型/并发/GPU 预算下，对比发现质量、晋级率、cost-to-success、incumbent AUC 和重复试验率。
- **最重要的边界**：DeepScientist 本身已经有 BO 和 Findings Memory。必须用消融区分 EGAB 的短外部先验、紧凑对比反馈和 keep-best 各自贡献，避免把宿主能力算作 EGAB 增益。

### 18. SelfAI: Building a Self-Training AI System with LLM Agents

- **来源**：[arXiv:2512.00403](https://arxiv.org/abs/2512.00403)，本地 PDF 快照 `papers/18-selfai-2512.00403.pdf`（未入库）。
- **主要特征**：由 User Agent 规范化目标、Cognitive Agent 迭代搜索并决定停止、Experiment Manager 并行执行，使用结构化知识库持续反馈；关注减少冗余试验和跨硬件容错。
- **EGAB 接入点**：对照 EGAB 的预算耗尽策略、停止规则和历史压缩方式。
- **可复用内容**：搜索效率、发现多样性、停止点、重复配置比例、并行墙钟时间。
- **关键差异**：并行调度会改变信息到达顺序；若比较串行 EGAB，需同时报告评估次数和墙钟时间。

### 19. EviGraph: Evidence-Guided Autonomous Research Agents

- **来源**：[arXiv:2608.04738](https://arxiv.org/abs/2608.04738)，本地 PDF 快照 `papers/19-evigraph-2608.04738.pdf`（未入库）。
- **主要特征**：以 `Problem / Gap / Hypothesis / Experiment / Finding / Claim` 类型化证据图作为代理的运行状态，检查缺失依赖、语义错位和结果-声明不一致，定位最早薄弱节点后局部重生成，并用图检查点保护有效状态。
- **EGAB 接入点**：外部策略简报可绑定到图中可核验的 Gap/Hypothesis/Experiment 节点；实验反馈可更新 Finding，而不是只保留自然语言日志。
- **可复用内容**：Claim Support Rate、Experimental Data Consistency、局部修复次数、修复后下游节点变化、检查点回退。
- **建议用途**：作为 EGAB 的证据完整性扩展和强基线；不要在当前最小 EGAB 主结果中直接引入整张图，否则会同时改变过多组件。

### 22. ResearchAgent

- **来源**：[arXiv:2404.07738](https://arxiv.org/abs/2404.07738)，本地 PDF 快照 `papers/22-researchagent-2404.07738.pdf`（未入库）。
- **主要特征**：从核心论文出发，通过学术图和跨论文概念知识库补充材料，生成问题、方法和实验设计，再由多个 ReviewingAgents 迭代反馈；评价标准来自人类偏好。
- **EGAB 接入点**：可作为冻结外部简报或候选实验方向的上游生成器。
- **可复用内容**：文献邻域、跨域知识、多个评审意见、想法新颖性/清晰度/有效性评价。
- **关键边界**：论文主要评测想法而非真实实验执行；其高评分想法不能替代 EGAB 的公开执行指标。

### 23. Human-LLM Compound System for Scientific Ideation through Facet Recombination and Novelty Evaluation (Scideator)

- **来源**：[arXiv:2409.14634](https://arxiv.org/abs/2409.14634)，本地 PDF 快照 `papers/23-scideator-2409.14634.pdf`（未入库）。
- **主要特征**：把论文拆成 purpose、mechanism 和 evaluation facets，通过距离可控检索、facet 重组与 retrieve-then-rerank 新颖性检查支持人机协作想法生成。
- **EGAB 接入点**：可把自由文本证据变成结构化、可追溯且可比较的策略建议，尤其适合生成“方法机制 + 验证方式”成对的外部先验。
- **可复用内容**：facet 抽取、近/中/远检索、无 facet 消融、新颖性检索与分类指标。
- **关键边界**：新颖性与实验效用是不同目标，EGAB 仍需通过真实下游指标决定是否采用建议。

## 5. C 类：评测与任务设计

### 20. ScienceAgentBench

- **来源**：[arXiv:2410.05080](https://arxiv.org/abs/2410.05080)，本地 PDF 快照 `papers/20-scienceagentbench-2410.05080.pdf`（未入库）。
- **主要特征**：从 44 篇同行评审论文提取 102 个数据驱动科学任务，经领域专家验证；统一要求输出可独立执行的 Python 程序，并评估程序、执行结果和成本。
- **与 EGAB 的关系**：能把“建议看起来合理”落实为“代码能执行且结果正确”，适合测试 EGAB 是否改善科学编程路线选择。
- **可复用内容**：任务、专家知识条件、direct/OpenHands/self-debug 基线、三次尝试协议、成本指标。
- **关键边界**：许多任务更接近单次科学编程；需要显式包装成多轮候选动作，才能检验 EGAB 在线反馈。

### 21. AstaBench: Rigorous Benchmarking of AI Agents with a Scientific Research Suite

- **来源**：[arXiv:2510.21652](https://arxiv.org/abs/2510.21652)，本地 PDF 快照 `papers/21-astabench-2510.21652.pdf`（未入库）。
- **主要特征**：包含 2400+ 个覆盖完整科研流程和多个领域的问题，提供可复现的科研搜索环境、统一工具接口和多类基线；论文比较 57 个代理、22 类代理配置，强调控制模型成本和工具访问混杂。
- **与 EGAB 的关系**：适合验证 EGAB 增益是否来自信息策略，而不是宿主模型、更强搜索工具或更多预算。
- **可复用内容**：统一环境、任务分层、工具日志、成本、同模型多代理比较和端到端研究任务。
- **建议用途**：先选实验设计、数据分析和研究规划子集做机制验证，再扩展到端到端任务；预注册模型、工具、上下文和预算。

## 6. 对 EGAB 设计最重要的综合结论

### 6.1 最接近的组合不是单篇论文，而是六个互补约束

1. **Reflexion** 提供在线语言反馈范式。
2. **MOOSE-Chem3** 提供实验结果驱动的序贯假设排序任务。
3. **PhysGym** 提供可控先验强度的交互环境。
4. **Principled BO with Human Experts** 提供错误建议下的信任校准与 no-harm 目标。
5. **LLMs for BO in Scientific Domains** 提供反馈置乱的反事实检验。
6. **DeepScientist** 提供 EGAB 的实际长期自主科研宿主。

这六篇共同限定了一个可信的 EGAB 主张：不是“给代理更多文字会变好”，而是“在匹配预算下，可溯源先验改变冷启动选择，真实反馈进一步改变后续选择，且错误先验可被及时覆盖”。

### 6.2 当前实验必须新增或保留的检查

| 检查 | 对照 | 失败时意味着什么 |
|---|---|---|
| 先验增益 | `NO_BRIEF` vs `VERIFIED_POLICY_BRIEF` | 验证简报未改善冷启动或路线排序 |
| 结构增益 | `FREE_TEXT_BRIEF` vs `VERIFIED_POLICY_BRIEF` | 收益可能只来自增加上下文，而非策略结构 |
| 反馈敏感性 | 真实反馈 vs seed 内置乱反馈 | belief loop 可能没有真正读取实验结果 |
| 错误先验恢复 | 正确简报 vs misleading/adversarial 简报 | 无法证明在线证据能覆盖错误建议 |
| 记忆窗口 | 最近 3 条 vs 更长/完整记忆 | 三事件压缩可能遗漏关键证据 |
| keep-best | 有/无 incumbent retention | 最终不退化可能只是保护机制而非搜索改进 |
| 经典优化器 | EGAB vs GP/linear bandit/随机或固定顺序 | LLM 控制器可能不如简单搜索策略 |
| 成本匹配 | 相同执行次数、LLM 调用或总成本 | 结果可能由额外计算量造成 |

### 6.3 推荐阅读顺序

1. 先读 17 DeepScientist，明确 EGAB 的宿主循环和已有 BO/Memory 能力。
2. 再读 11、13、12，建立反馈置乱、序贯假设排序和受控先验三类关键实验。
3. 读 02、09、10，确定反馈压缩、信任校准和异步证据的机制边界。
4. 读 03–06，比较更昂贵的提示/函数/程序优化器。
5. 最后读 19–23，扩展证据一致性和跨平台评测。

## 7. 使用与维护说明

- `manifest.csv` 是唯一的编号与路径索引；新增论文时先更新清单，再在本文中说明纳入理由。
- PDF 仅用于研究阅读，版权和许可遵循每篇论文官方页面所示条款。
- 引用时使用官方论文页面和论文给出的正式 BibTeX，不把本地文件名当作引用标识。
- arXiv 论文可能继续修订；本目录下载的是 2026-08-26 当日官方默认版本。需要严格复现实验时，应在实验记录中固定具体版本号与文件 SHA-256。
