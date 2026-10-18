# Evidence-Guided Agent Briefing 本周进展报告

报告周期：2026-05-31 至 2026-06-07  
项目仓库：`evidence-guided-agent-briefing`

## 1. 引言

自主 AI 科学家系统正在把科研流程推进到闭环自动化阶段：系统可以提出假设、阅读任务材料或文献、修改代码、运行实验、分析结果，并据此继续迭代。不同系统在架构、工具和交互方式上差异很大，但它们面对的是同一个核心问题：在有限预算下，如何尽早把搜索引向更可能产生有效结果的研究路线。

本文把这种流程视为一种 prior-guided sequential search。这里的 prior 不是形式化贝叶斯模型中的显式先验分布，而是一次自主运行在观察到新的任务特定结果之前已经拥有的起始信息状态。这个状态包括任务说明、已有证据、研究者判断、文献线索、失败经验和指标边界。对于昂贵的科研搜索而言，早期行动往往高度依赖这些起始信息；一旦前几轮走偏，后续预算会被错误路线、无效实验或指标误读迅速消耗。

现有 AI scientist 和 co-scientist 工作更多关注 agent 架构、工具使用、memory、reflection、自动实验执行和 benchmark 环境。相比之下，运行开始前提供给 agent 的 prior 通道还没有被充分隔离和评估。许多系统会同时使用文献、提示词、memory、人类反馈和工具检索；当最终结果变好或变差时，很难判断变化来自更强的 agent 控制逻辑、更长上下文、更好的检索，还是来自运行前给定的研究判断本身。

这个缺口值得单独研究，因为人类科研通常不会从完全空白的冷启动开始。研究者会先形成关于路线取舍、风险、可行性、评价指标和失败边界的判断，再进入实验。本文将这类运行前判断称为 insight prior：它是在自主执行前提供的任务相关知识，用来改善早期搜索方向、减少无效尝试，并约束 claim 边界，但不编码最终答案或隐藏 endpoint outcome。

Evidence-Guided Agent Briefing（EGAB）正是为研究这个 prior 通道而设计的。EGAB 不是另一个完整 AI scientist，也不是单纯的文献搜索工具；它是一个 pre-execution insight-prior interface，将任务上下文、保留证据和审阅后的研究判断编译为可审计的 agent-facing artifacts。核心产物包括自然语言 `agent_brief.md`，以及 structured arm 中机器可检查的 `policy_ir.json`。后者记录候选路线、证据 ID、路线排序、风险、pivot 规则、avoid list、abstention 条件和 claim boundary。

这种设计把原本难以复现的 prompt-level conditioning 转化为明确的实验干预。brief 和 policy 可以在执行前审阅，可以做 schema check 和 hash check，可以只挂载到指定实验 arm，也可以在运行后审计 agent 是否真正读取并采用其中的路线建议。下游 agent 仍然保持自主；EGAB 只初始化和约束搜索，不替代 agent 决策，也不向系统泄露最终结果。

本文进一步定义 matched-prior ablation protocol：在下游 agent、任务、seed、预算、evaluator 和允许修改范围固定时，比较 `NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`，并在需要时加入 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` 作为诊断组。这样可以把“额外文本”“检索证据”和“结构化 policy prior”的作用分开，而不是把它们混在一个不可解释的整体提示中。

评估上，EGAB 明确区分 mechanism evidence 和 endpoint evidence。Mechanism metrics 关注 prior 是否改变搜索行为，例如 route adoption、invalid proposal rate、repeated failures、pivot latency、artifact compliance 和 time-to-valid-candidate。Endpoint metrics 则关注这些行为变化是否转化为任务原生结果，例如 best-so-far score、rounds-to-target 和 AUC-best@K。只有在 matched seeds、equal budgets、valid-run curation 和 artifact isolation 都成立时，才报告 empirical endpoint claims。

因此，本项目本周的核心进展不是声称 EGAB 已经普遍提升所有任务结果，而是把一个原本模糊的运行前研究判断通道变成了可构造、可隔离、可审计、可消融的实验对象。当前工作为后续 DeepScientist-style 任务上的 warm-start efficiency 和 process-control 评估提供了方法、artifact 和报告边界。

本文的贡献可以概括为四点。

1. 将 pre-run insight prior 明确为自主科研搜索中值得单独研究的实验变量。
2. 提出 EGAB evidence-to-policy compiler，将审阅后的人类/文献 insight 编译为可审计的 briefing artifacts。
3. 定义 artifact-isolated matched-prior ablation protocol，区分 no prior、free-text prior、structured policy prior 和诊断性上下文。
4. 定义 warm-start evaluation package，包括 mechanism metrics、endpoint metrics、valid-run curation 和 direct benchmark claim boundaries；只有在匹配证据支持时才报告 endpoint claim。

## 2. 相关工作与本文贡献对比

已有工作已经能让 agent 自动做科研、用工具和文献生成 insight，也有 benchmark 评估结果。EGAB 的贡献更窄：把运行前给 agent 的研究判断单独作为实验变量。

| 对比对象 | 已有工作 | 缺口 | EGAB 的贡献 |
|---|---|---|---|
| AI scientist / DeepScientist | The AI Scientist、AI Scientist-v2、AI-Researcher、DeepScientist | prior 混在 prompt、任务模板、memory 和实验反馈里，难以单独判断作用 | 固定下游 agent，只改变 pre-run brief / policy，评估 insight prior 的边际价值 |
| 人机协作、co-scientist 和文献系统 | Agent Laboratory、AI co-scientist、Coscientist、STORM、ResearchAgent | 人类反馈、检索结果、工具输出和 idea 生成混在一起，很多不做下游执行消融 | 将 reviewed evidence 编译成 `agent_brief.md` / `policy_ir.json`，比较 search-only、free-text 和 structured policy |
| ML / code agent 与外部 benchmark | AIDE、AlphaEvolve、MLAgentBench、MLE-bench、ScienceAgentBench | 它们评估 agent 或搜索器本身，不研究运行前 prior 如何改变搜索路线 | 在同一任务、seed、预算下加入 EGAB prior，用 endpoint score 和 trace metrics 同时评估 |
| warm-start / prior-aware optimization | warm-start BO、meta-learned HPO、expert-prior BO | 研究形式化优化中的先验，不处理文本证据和科研 agent 轨迹 | 把 warm-start prior 问题迁移到 AI scientist 场景，研究 evidence-guided prior 是否改善早期搜索 |

## 3. 实验设计

核心问题：在下游 agent、任务、seed、预算和 evaluator 固定时，EGAB prior 是否让 agent 更快、更稳定地完成有效搜索。

### 3.1 Benchmark 与用途

历史内部结果不进入主结果表，不用于选择任务，也不用于支持 endpoint claim。最终论文保留下面四类 benchmark / 任务，其他候选不进入本周计划。

| Benchmark / 任务 | 它是什么 | 在 EGAB 实验中怎么用 | 主要指标 |
|---|---|---|---|
| DeepScientist: Agent Failure Attribution | 失败归因任务，要求 agent 判断一次研究/实验流程中哪里出错、为什么出错、责任链是什么 | 检验 EGAB brief 是否让 agent 更快给出有效归因、少走无效诊断路线；作为 DeepScientist GPU/direct validation 的第一条任务 | rounds-to-valid-attribution、attribution quality、invalid attribution rate |
| DeepScientist: LLM Inference Acceleration | 推理加速任务，目标是在质量约束下提升吞吐、降低延迟或提高 latency-performance tradeoff | 检验 EGAB policy 是否能把搜索导向可执行的加速路线，而不是泛泛尝试参数；direct task asset 就绪后再跑 | throughput、latency-performance score、cost-to-target |
| DeepScientist: AI Text Detection | AI 文本检测任务，目标是设计或改进 detector，使 accuracy/AUC 提升 | 检验 EGAB 是否能给出更好的 detector-design 起点，例如特征、训练、校准或数据切分策略；没有 direct asset 时不填 endpoint | AUROC/AUC、rounds-to-target、valid detector rate |
| MLAgentBench | 面向 ML 实验 agent 的外部 benchmark，每个任务有自己的训练/验证目标和运行日志 | 作为外部工程任务 benchmark。先选 3 个能稳定跑完的小任务，按 `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` 跑 3 seeds，验证 arm mount、endpoint extraction 和 trace audit | task-native validation/test score、best@round、AUC-over-rounds、route adoption |
| MLE-bench | Kaggle-style ML 工程 benchmark，endpoint 接近真实比赛分数或排名 | 作为更强 endpoint benchmark。MLAgentBench 跑通后，选小规模 task subset；固定 budget、seed、score normalization，再比较三臂 | normalized competition score、best@budget、time-to-best、cost-to-best |
| ScienceAgentBench | 科学任务 agent benchmark，偏数据驱动科学发现、代码执行和结果正确性 | 只保留一个泛化 benchmark，检查 EGAB 是否能从 ML 工程任务迁移到科学分析任务；时间不够时放 appendix 或后续工作 | pass/correctness score、execution success rate、error rate |

报告口径：DeepScientist、外部 benchmark 和 diagnostic arms 分表汇报，不合并成一个 endpoint 总分。

### 3.2 主实验组别

| 组别 | 输入 | 目的 |
|---|---|---|
| `NO_BRIEF` | 不提供 EGAB 产物 | 冷启动基线 |
| `FREE_TEXT_BRIEF` | 自然语言 brief | 控制额外任务文本的影响 |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` + `policy_ir.json` | 测试结构化 prior |

组件消融再考虑 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF`。

### 3.3 DeepScientist GPU 主线

三个 DeepScientist task family 的观察方向一致：都看 EGAB 是否更快达到 cold-start target，并改善过程指标。

| 任务 | 任务特定 target |
|---|---|
| Agent Failure Attribution | attribution quality / valid attribution output |
| LLM Inference Acceleration | throughput 或 latency-performance score |
| AI Text Detection | detection accuracy / AUC |

direct asset 没有就不填 endpoint result，不用其他任务顶替。

### 3.4 执行顺序

| 顺序 | 模块 | 怎么跑 | 通过标准 |
|---:|---|---|---|
| 1 | DeepScientist direct asset check | 检查 Agent Failure Attribution、LLM Inference Acceleration、AI Text Detection 三个真实 task family 是否可运行 | 每个 task family 标注 `direct_ready`、`blocked_asset` 或 `blocked_gpu` |
| 2 | DeepScientist target-lock | 每个可运行 task 先跑 `NO_BRIEF` calibration，冻结 baseline@K 或 benchmark-defined target | target 不看 treatment 结果；写入 target-lock 表 |
| 3 | DeepScientist three-arm smoke | 先跑 Agent Failure Attribution；再检查 LLM Inference Acceleration 和 AI Text Detection 是否具备 1 seed × 3 arms smoke 条件 | 三臂预算一致；artifact isolation 通过；能抽取 task-native score |
| 4 | DeepScientist matched repeats | 对已跑通的 task 扩到 3 repeats × 3 arms | 输出 rounds-to-target / cost-to-target / AUC-over-budget 初表 |
| 5 | Diagnostics | 在最便宜且最稳定的 DeepScientist task 上加 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` | 区分检索、额外文本和结构化 policy prior 的贡献 |
| 6 | MLAgentBench fallback | 只有 DeepScientist direct assets 或 GPU 阻塞时，跑 1 个小任务 × 1 seed × 3 arms | 用于保留外部 benchmark wrapper 进度，不替代 DeepScientist 主线 |
| 7 | MLE-bench subset | DeepScientist direct asset check 和 smoke 完成后再做小规模 setup/smoke | 只作为后续更强 endpoint benchmark，不抢下周主线 |

每个模块标注执行状态：`planned`、`smoke`、`matched_suite_ready`、`blocked_gpu` 或 `blocked_direct_asset`。旧实验数据不进主结果表。

### 3.5 主要指标

| 指标 | 作用 |
|---|---|
| rounds-to-target | 是否更快达到同一目标 |
| AUC-best@K | 固定预算内是否更早找到好结果 |
| brief / policy read rate | agent 是否真的读取 EGAB 产物 |
| route adoption rate | 是否采用 prior 推荐路线 |
| invalid proposal rate | 是否减少无效尝试 |
| artifact contamination check | control 组是否被污染 |

## 4. 本周完成的工作

- 整理中文引言，明确论文主 claim 是 warm-start efficiency 和 process control。
- 压缩 primary contrast，核心对比固定为三组：`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`。
- 重整实验版图，把 DeepScientist GPU 主线、MLAgentBench feasibility、MLE-bench endpoint、ScienceAgentBench 泛化项和 component diagnostic arms 写成论文实验计划。
- 统一 DeepScientist 三个 task family 的观察方向，避免三个任务各讲各的，同时明确它们不是当前全部实验。
- 补齐 EGAB 主体工具链和离线自检，包括 pipeline gate、batch gate、policy IR verification、minimal example 和 report generation；安装/release 链路仍需修复环境或测试依赖后再写成全绿。

## 5. 下周实验计划

计划周期：2026-06-08 至 2026-06-14。

下周主要做 DeepScientist 三个任务：Agent Failure Attribution、LLM Inference Acceleration、AI Text Detection。

计划完成：

1. 确认三个任务能不能直接运行。能跑就记录运行入口；缺数据、缺代码或缺 GPU 就只记录阻塞原因，不写 endpoint result。
2. 给三个任务定好实验口径，包括指标、目标方向、预算和 seed 规则。
3. 跑 Agent Failure Attribution 的三组 smoke：`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`。另外两个任务如果环境也通，就各跑一个 smoke；不通就写清楚原因。
4. 如果 smoke 跑通，从其中一个任务扩到 3 repeats × 3 arms，形成下周最小结果表。
5. 时间够再在同一个任务上补 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF`，只作为诊断，不放主结果表。

下周不承诺把三个 DeepScientist 任务都做成完整 repeated experiments；目标是先把能跑的任务和第一张小结果表做出来。
