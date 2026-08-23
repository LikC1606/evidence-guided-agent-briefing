# 相关论文实验方法审计与 EGAB 复用方案

更新日期：2026-08-23

可执行的五论文复用设计见：[五篇论文资产复用下的 EGAB 实验方案](five-paper-egab-reuse-experiment-plan.md)。

## 1. 范围与结论

本文审计 README “Recommended Related Work” 中的五篇论文：

1. PMLBmini
2. Reflexion
3. ProTeGi
4. AgentOptimizer
5. MIPRO

信息以论文原文的实验和附录为准。这里的“直接测试”有三个不同含义：

- **原协议直接复现**：不改变论文的任务、干预、模型和指标，复现论文结果。
- **组件直接复用**：复用数据集、划分、指标或某个基线，但重新定义 EGAB 干预。
- **直接检验 EGAB**：实验能够识别 EGAB 相对基线的效果，而不只是证明某篇论文的方法有效。

总判断：**不能把任何一篇论文的完整实验协议原封不动地当作 EGAB 的有效性测试。**
它们优化的对象不同：PMLBmini 比较分类器，Reflexion 优化跨 trial 的语言策略，
ProTeGi 和 MIPRO 优化提示词或 LM 程序，AgentOptimizer 优化工具函数；EGAB 则是在固定
下游 agent、任务、评估器和预算时，测试短外部先验加在线公共反馈能否改善搜索轨迹。

可以直接复用的是实验组件。PMLBmini 的数据与外层评估最接近“可直接接入”；
Reflexion 的多轮反馈和组件消融最接近 EGAB 的机制测试；ProTeGi、AgentOptimizer 和
MIPRO 更适合作为附加优化器基线或设计依据。

| 论文 | 原协议直接复现 | 作为 EGAB 任务/基线 | 直接检验 EGAB | 结论 |
|---|---|---|---|---|
| PMLBmini | 可以，但需其依赖和算力 | **可以，最直接** | 不可以 | 复用数据、分层交叉验证、AUC 和跨数据集统计；把 EGAB 放进训练折内做 HPO |
| Reflexion | 可以，但任务和旧模型环境有复现成本 | **改造后可以** | 不可以 | 复用多 trial、短记忆、反馈消融；不能把 Reflexion 胜过 ReAct 当作 EGAB 证据 |
| ProTeGi | 可以，但依赖 LLM API 和原数据 | 可作提示优化基线 | 不可以 | 只在 EGAB 的可编辑对象是 prompt 时具有直接可比性 |
| AgentOptimizer | 可以，但工具、模型/API 和数据准备较重 | 可作函数优化基线 | 不可以 | 优化对象是函数集合，不是外部先验；rollback/early-stop 不应直接移植 |
| MIPRO | 可以，但需 DSPy、检索环境和模型预算 | 可作 LM 程序优化基线 | 不可以 | 适合比较 prompt/demo 优化，不适合替代 EGAB 的 matched-arm 设计 |

## 2. 逐篇实验方法

### 2.1 PMLBmini

原文：[PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications](https://arxiv.org/html/2409.01635)

#### 研究对象

- 从 PMLB 中选择全部样本量不超过 500 的二分类数据集，共 44 个。
- 样本量范围为 32--500；数据无缺失值，类别特征已数值编码。
- 数据集被打乱，标签统一编码为 `{0, 1}`；逻辑回归内部改为 `{-1, 1}` 并进行 min-max 缩放。
- 主要比较 L2 逻辑回归、AutoPrognosis、AutoGluon、TabPFN 和 HyperFast；附录还报告默认配置的梯度提升树。

#### 实验协议

- 主指标：ROC-AUC，同时记录训练 AUC 以观察过拟合。
- 测试性能：分层 3 折交叉验证，报告各折的平均测试 AUC。
- 逻辑回归：在每个外层训练折内做嵌套分层 3 折交叉验证，
  `lambda` 网格为 `[0.5, 0.1, 0.02, 0.004]`，验证分数为 deviance。
- 计算预算：训练 AUC 每个方法/数据集最多 1 小时；测试交叉验证最多 3 小时，
  即每折 1 小时。
- 资源：每次实验 8 vCPU、32 GiB 内存。
- 方法设置：AutoPrognosis 使用默认设置；AutoGluon 使用 `best_quality`；
  TabPFN 和 HyperFast 使用 32 个 ensemble members；HyperFast 不做 fine-tuning。
- 跨数据集统计：对方法的平均测试 AUC 做 Holm 校正的 Wilcoxon signed-rank 检验，
  显著性水平 0.05，并用 critical-difference diagram 展示。
- 条件分析：用 PyMFE 提取数据集 meta-features，再分析它们与“复杂方法减逻辑回归”
  AUC 差值的 Spearman 相关。

#### 能否用于 EGAB

**可直接复用基准层，不能直接复用因果比较。** 历史 AgentHPOBench TabMini development
artifact 表明这类 adapter 接口曾经可以执行，但 checked-in scripted smoke 即使恢复依赖也只
验证接线，三 seed 开发块也明确不是正式效果证据。

要把 PMLBmini 变成 EGAB 的正式测试，需要做以下改造：

1. 外层 fold 的 test 数据必须对 agent 隐藏，只把训练折内部的 public-dev 结果作为反馈。
2. 每个 `dataset x outer-fold x seed` 同时运行 `Base`、`EGAB`、`No-reflection`，并固定
   模型、动作空间、初始配置、预算、重试规则和 evaluator。
3. 只有搜索结束后才能在外层 test fold 上评价保留的 incumbent。
4. 除论文的最终 test AUC 外，还要记录 `best@budget`、incumbent AUC-over-actions、
   actions-to-threshold、无效动作率和 token/runtime 成本。
5. 如果使用 TabPFN，应使用论文提供的 reduced 数据集或明确报告 meta-training overlap，
   否则先验与测试数据重叠可能产生偏乐观结果。

### 2.2 Reflexion

原文：[Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/html/2303.11366)

#### 研究对象与通用循环

Reflexion 把 Actor 的轨迹交给 Evaluator 得到标量/二值反馈，再由 Self-Reflection 模型
生成自然语言经验，写入有限长记忆，供下一次 trial 使用。模型权重不更新，长期记忆通常
只保存最近 1--3 条经验。

#### 三组实验

1. **ALFWorld 顺序决策**
   - 134 个环境，覆盖 6 类多步家庭任务；Actor 使用 ReAct。
   - 两种自评：LLM 分类器和手写 heuristic。
   - heuristic 在相同行为/响应重复超过 3 个周期，或当前环境动作数超过 30 时触发反思。
   - baseline 在触发时重置环境但跳过反思；Reflexion 生成反思、更新记忆后重试。
   - 只保留最近 3 条反思，使用 2 条领域 few-shot 轨迹，最多观察 12 个连续 trials。

2. **HotPotQA 推理与检索**
   - 在 100 个问题上比较 CoT、带 ground-truth context 的 CoT、ReAct 及其 Reflexion 版本。
   - CoT 使用 6-shot；ReAct 和反思各使用 2-shot。
   - 环境按 exact match 给二值成功信号，记忆保存 3 条经验。
   - 对失败任务持续重试，直到出现 3 次连续失败。
   - 消融用“仅放入最近轨迹的 episodic memory”与“轨迹加语言反思”区分记忆和反思贡献。

3. **代码生成**
   - 使用 HumanEval、MBPP 和 LeetcodeHardGym，覆盖 Python 和部分 MultiPL-E 转换的 Rust。
   - agent 生成并经 AST 过滤内部单元测试，每题最多采样 6 个测试；记忆上限为 1。
   - 主指标为 pass@1，并分析内部测试的 false positive/false negative。
   - HumanEval Rust 最难 50 题上做 `test generation x self-reflection` 2x2 消融。

#### 能否用于 EGAB

**只能改造后复用。** 它最有价值的部分是“同一任务多 trial、反馈进入短记忆、做反馈组件
消融”，但原协议没有 EGAB 的冻结外部先验，也没有把先验与反馈状态分别隔离。

直接照搬还有两个问题：

- 部分任务成功后提前停止，HotPotQA 以连续失败作为终止条件，不能保证各 arm 消耗相同预算。
- 代码实验依赖 agent 自生成测试；论文也发现错误内部测试会产生 false positive，
  因此不能用内部测试替代 EGAB 的密封 endpoint evaluator。

可复用做法是限制反馈窗口、保存逐轮轨迹，并加入真正的 `EGAB_NO_PRIOR`/`Feedback-only`
arm；不要直接继承连续失败停止规则。

### 2.3 ProTeGi

原文：[Automatic Prompt Optimization with "Gradient Descent" and Beam Search](https://arxiv.org/html/2305.03495)

#### 方法

ProTeGi 从 minibatch 错误中生成自然语言“梯度”（对当前 prompt 的批评），再按批评方向
编辑 prompt。每轮先扩展多个候选，再用 beam search 和 bandit best-arm identification
保留候选。

#### 实验协议

- 四个二分类任务：Jailbreak（452）、Ethos（997）、Liar（4000）和 Arabic Sarcasm（10000）。
- 每个任务随机抽 50 个 development 和 150 个 test 样本。
- 每个结果取 3 次实验平均，主指标为 test binary F1。
- 主要使用 2023 年 1 月版 `gpt-3.5-turbo`；分类温度 0.0，其余生成温度 1.0。
- 默认 minibatch 64、beam width 4、6 个优化步骤。
- 每 4 个错误生成一组批评，每组生成 4 个 gradients；每个 gradient 编辑一次，
  每个新候选再产生 2 个 Monte Carlo 样本。
- bandit 选择前，每个父 prompt 随机保留 8 个 successor candidates。
- 两条随机 few-shot 示例在整个优化过程中固定。
- 基线包括 directionless Monte Carlo、phrase-level RL search、AutoGPT 和 uniform/evolutionary
  selection；比较时匹配候选/轮次数，并研究每个候选 12--50 次评价的 query budget。
- 消融比较 flat enumeration、greedy DFS 和 beam search，也比较 UCB、UCB-E、
  successive rejects/halving 与 uniform selection。

#### 能否用于 EGAB

**不能直接测试 EGAB；可以在 prompt-editing 任务上作为强基线。** ProTeGi 的 treatment
同时包含批评生成、多候选扩展、beam 和 bandit，单位预算是 prompt evaluation/API query；
EGAB 是每轮一个合法动作和一个 incumbent。两者若比较，必须统一预算单位为实际 evaluator
调用、token 或成本，不能简单都写“6 轮”。

可复用两点：一是把“反馈是否具有方向性”作为过程指标；二是做 matched query-budget
比较。ProTeGi 论文的学习曲线约在 3 步附近达到峰值并可能过拟合，这也说明最终 test
只能在搜索结束后开启，不能拿 test 分数指导 EGAB。

### 2.4 AgentOptimizer

原文：[Offline Training of Language Model Agents with Functions as Learnable Weights](https://arxiv.org/html/2402.11359)

#### 方法

AgentOptimizer 把 agent 可调用的 Python 函数集合视为可学习参数。优化器根据整个训练集
的执行历史逐步增删改函数；更新若降低训练性能则 rollback，并把失败更新写入历史；连续
若干 epoch 不改善则 early-stop。

#### 实验协议

- 任务：MATH 数学推理、TabMWP 表格问答和 GAIA 真实世界任务。
- MATH：7 个题型，每类随机 20 个训练样本、80 个测试样本，按题型报告 accuracy。
- TabMWP：随机 10 个训练样本、100 个测试样本，指标为 exact-match accuracy。
- GAIA：从公开子集随机选择 10 个训练问题、100 个测试问题，报告正确率。
- agent：GPT-4 function calling + code interpreter，以及 ReAct；两者均以 Python 执行函数初始化。
- MATH/GAIA 的 agent 和 optimizer 使用 `GPT-4-1106-preview`；TabMWP agent 使用
  `GPT-3.5-turbo-1106`，optimizer 仍使用 GPT-4。
- 训练最多 10 epochs；连续 10 epochs 无改善停止；每次函数更新最多 3 个 actions。
- 主对照为同一 agent training 前后；另与 CREATOR、CRAFT 比较。
- 消融包括移除 rollback/early-stop，以及移除 progressive function update。
- 辅助分析记录成功函数调用数和 Lizard cyclomatic complexity。

#### 能否用于 EGAB

**不能直接复用。** 训练样本可一次性放进 context、训练/测试样本很少，且论文没有
matched multi-seed 统计；这些设置适合方法演示，不足以识别 EGAB 的稳定效果。

可以复用的是：把“无训练的同一 agent”作为基线、记录失败更新、保护 best observed
candidate、分析工具调用成功率。不能直接移植 rollback 和 early-stop：EGAB 的本地三 seed
开发实验已经观察到，连续两次无改善后停止会错过第三步切换模型家族产生的延迟收益。
因此 EGAB 应继续让 current candidate 保留非单调路径，同时只在输出时保留 incumbent，
所有 arm 跑满 matched budget。

### 2.5 MIPRO

原文：[Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs](https://arxiv.org/html/2406.11695)

#### 方法

MIPRO 联合搜索多阶段 LM 程序各模块的 instruction 和 few-shot demonstrations。它使用
program/data-aware proposal、stochastic minibatch evaluation、surrogate model 和
meta-optimization 来分配候选评估。

#### 实验协议

- 七个任务/程序：ScoNe、HotPotQA、HoVer、HotPotQA Conditional、Iris、Iris-Typo、
  Heart Disease。
- 数据划分：HotPotQA `500/500/2000`，HotPotQA Conditional `500/200/200`，
  Iris `75/0/75`，Heart Disease `120/0/183`，ScoNe `500/500/1200`，
  HoVer `500/500/1520`，依次为 train/dev/test。
- 四个属于多阶段程序；例如 HotPotQA 两次生成检索 query 后回答，HoVer 做三跳检索；
  Heart Disease 先生成三个临床意见再汇总。
- 指标依任务而定：分类/问答多为 accuracy 或 exact match；HoVer 使用 Retrieval@21。
- instruction-only 比较 Module-Level OPRO、0-Shot MIPRO、0-Shot MIPRO++；
  demonstration-only 比较 Bootstrap Random Search 和 Bayesian Bootstrap；联合优化用 MIPRO；
  未优化程序作为共同基线。
- 每个方法/任务做 5 次运行。优化预算按完整 trainset evaluation 等价计：
  HotPotQA/ScoNe 50 次，Iris/Heart/HotPotQA Conditional 30 次，HoVer 20 次；
  minibatch optimizer 的实际 trial 数更大。
- 多数实验以 GPT-3.5（温度 0.7）生成 instruction，以 Llama-3-8B 执行任务；
  默认 Llama-3-8B bootstrap demonstrations，ScoNe/HoVer 改用 GPT-4o teacher。
- 统计比较使用 test example 层面的 Wilcoxon signed-rank test；主表报告 5 runs 平均结果。

#### 能否用于 EGAB

**不能直接复用；可作为 LM-program 任务上的外部基线。** MIPRO 的优化变量、候选数和
minibatch surrogate 与最小 EGAB runtime 不同，而且某些小数据任务没有 dev set，
不适合直接把训练评价当成 EGAB 的公共反馈后再报告同一数据上的效果。

可复用的是 train/dev/test 隔离、多任务覆盖、未优化程序基线和等价 full-evaluation
预算。若比较 MIPRO 与 EGAB，需要同时报告 full-evaluation equivalents、真实 LM calls、
tokens、wall time 和最终 holdout；只匹配“trial 数”不公平。

## 3. 对当前 EGAB 的可执行测试方案

### 3.1 先固定要检验的 claim

当前三臂可以检验的 claim 是：

> 在相同 agent、任务、seed、action space、evaluator 和完整预算下，整个最小 EGAB
> runtime 是否比原生 Base 改善固定预算的搜索质量或效率。

它**不能单独识别“外部先验”的因果贡献**，因为当前 `EGAB` 相对 `Base` 不只多了 prior，
还改变了可见状态：current-vs-incumbent 对比、最近三条记录和动作约束表达都可能影响结果。
`No-reflection` 又同时移除了模型提议行为，不能代替 prior ablation。

因此测试分两层：

| 层级 | 必需 arms | 可支持的结论 |
|---|---|---|
| 最小 runtime 整体效果 | `Base`, `EGAB`, `No-reflection` | EGAB 整体控制器相对原生循环是否有效；反思式 proposal 是否优于固定动作顺序 |
| 外部 prior 的机制效果 | 再加 `EGAB_NO_PRIOR` | 在完全相同 EGAB 状态和 proposer 下，冻结外部 prior 的边际贡献 |
| 注意力/长度诊断 | 可选 `SHAM_PRIOR` | 收益是否只是多了一段文本或更长 context |

第一篇结果若只主张“整个 runtime”，可先跑现有三臂。若论文标题或主张强调
literature/external prior，`EGAB_NO_PRIOR` 是必需项，而不是可选增强。

### 3.2 推荐的 TabMini/PMLBmini 主协议

实验单位定义为一个冻结的 `dataset x outer-fold x seed` block：

1. 预先冻结数据版本、外层 3 folds、search/public-dev split、动作空间和初始 candidate。
2. 先在所有结果不可见时生成并冻结 external prior，同时保存来源 URL、文本和 hash。
3. 在每个 block 内以平衡顺序运行各 arm；arm 之间不得共享轨迹、缓存候选或结果。
4. 每个 arm 使用相同 proposer model/version、temperature、retry、超时和 evaluator-call budget。
5. 每轮只在外层训练数据内评价；保留 current 和 best-so-far，但不因连续失败提前停止。
6. 完整预算结束后只评价一次冻结的外层 test fold；不得用 test 结果继续搜索。
7. 保存全部有效、无效、失败和超时 runs；不能只保留成功运行。

推荐先做两阶段：

- **pilot**：3 个异质数据集 x 3 outer folds x 3 seeds，用于验证日志、成本和方差，
  不用于冻结主结论。
- **confirmatory**：在 pilot 结果之外冻结数据集集合和预算。资源允许时运行全部 44 个
  PMLBmini 数据集；资源有限时按样本量、维度、类别不平衡和 meta-feature 分层预注册子集。

### 3.3 指标

主指标：

- `best@budget`：预算结束时 incumbent 的外层 test ROC-AUC。
- `delta_vs_base`：同 block 的 `EGAB - Base`；lower-is-better 任务必须先做方向归一化。
- `incumbent_auc`：best-so-far 分数对实际 evaluator calls 的面积，先按预算归一化。
- `actions_to_threshold` / `cost_to_success`：首次达到预注册阈值的动作数和真实成本；
  未达到者按删失值处理，不能丢弃。

过程与安全指标：

- invalid、unaffordable、no-op、exact-repeat action rate。
- external-prior route adoption rate。
- prior 被公共结果反驳后的 pivot latency。
- 反驳后重复同一路线的比例。
- proposer/evaluator calls、tokens、wall time、失败率。
- starting-baseline retention 和 endpoint contamination 检查。

### 3.4 统计分析

- 以 `dataset x fold x seed` 为 matched block，主要报告成对差值，而不是仅报各 arm 均值。
- 以数据集为外推的独立单位；fold 和 seed 是数据集内重复，不能伪装成独立任务扩大样本量。
- 报告 median/mean paired delta、wins/ties/losses 和数据集级 bootstrap 95% CI。
- 数据集数量足够时，可参考 PMLBmini 使用 Wilcoxon signed-rank，并对多个 arm/指标做
  Holm 校正；小样本时优先报告精确置换或 sign test 以及效应量，不把 `p > 0.05`
  解释为两方法等价。
- 主 comparison 预注册为 `EGAB - Base`；若加入 `EGAB_NO_PRIOR`，prior 机制的主
  comparison 应是 `EGAB - EGAB_NO_PRIOR`。
- 分层/meta-feature 分析属于 exploratory，不能在看完 endpoint 后重新选择主数据集。

### 3.5 通过条件

一次运行只有同时满足以下条件才进入主分析：

1. arm 的 task、fold、seed、model、预算和 evaluator 完全匹配。
2. external prior 在任何该 block 的 outcome 产生前冻结。
3. Base/No-reflection/EGAB_NO_PRIOR 没有读到 treatment prior。
4. agent 没有访问外层 test labels、hidden evaluator 或其他 arm artifact。
5. 全预算执行完成，或保留预先定义的基础设施失败原因。
6. 逐轮日志足以重建 current、incumbent、cost 和 proposal legality。
7. endpoint 只在搜索结束后开启。

失败运行不应静默删除；应在 intention-to-treat 风格的总表中报告，并另给 valid-run
敏感性分析。

## 4. 当前仓库能否马上运行

当前 checkout **不能直接执行 AgentHPOBench/TabMini 端到端测试**。文档和 runner 入口
存在，但以下执行依赖或分析能力尚未就绪：

| 项目 | 当前状态 | 影响 |
|---|---|---|
| `/workspace/external/agenthpobench` | 当前环境不存在 | adapter 无法载入真实 TabMini task |
| `scripts/run_agenthpobench_sequential_pilot.py` | 当前仓库不存在，但 adapter 仍从中导入 `TASKS`、loader、evaluator 和 proposer | adapter 在初始化前即会出现 `ModuleNotFoundError` |
| `EGAB_NO_PRIOR` arm | `scripts/run_egab_experiment.py` 的 arms 固定为三臂 | 不能识别 external prior 的边际效果 |
| incumbent AUC | runner 声明应报告，但 `summary.csv` 目前不计算 | 不能直接完成预注册的搜索效率主指标 |
| 全 PMLBmini outer-fold adapter | 未实现 | 单一 TabMini task 不能替代 44 数据集测试 |
| 仓库 self-test | 10/12 通过；`doctor` 因 23 个已注册脚本缺失而失败，repository manifest 也不匹配 | 当前版本不满足正式实验前的 clean preflight |

### 当前可以做的

- 运行不依赖 AgentHPOBench 的最小 controller 单元测试和示例，验证状态机与 incumbent 保留。
- 审计和冻结实验 contract、prior、fold、seed、预算与 endpoint 隔离规则。
- 恢复缺失 helper module 并提供 `EGAB_AGENTHPOBENCH_ROOT` 后，运行 scripted smoke；
  再在 Codex proposer 可用时运行 wiring smoke。
- 完成上述恢复后，现有 `Base / EGAB / No-reflection` 可做“最小 runtime 整体效果”pilot。

### 还不能直接声称的

- scripted provider 的结果不是模型效果证据。
- 现有三 seed development block 使用过已移除的 `patience=2`，且 EGAB 对 Base 的
  best-score 差值为一负两平，只能作为发现 early-stop 失败的开发证据。
- 单个 TabMini task 或单次 smoke 不能复现 PMLBmini 的 44 数据集结论。
- 当前三臂不能把收益唯一归因于 external prior。
- 论文中的旧 OpenAI model snapshot、Azure/API 行为、Wikipedia 检索结果和依赖版本
  可能无法逐字节复现；应把模型版本、日期、prompt、温度和所有响应缓存写入 manifest。

因此，答案是：**论文方法可以分组件复用，但当前 checkout 还不能直接跑真实
AgentHPOBench/TabMini 测试，更不能直接用这些论文的原协议产出 EGAB 的正式有效性结论。**
最短路径是先恢复 AgentHPOBench adapter 依赖，再补 `EGAB_NO_PRIOR`、test 隔离和
incumbent-AUC 计算，最后按 PMLBmini 式 matched outer-fold 协议跑多数据集、多 seed 研究。

## 5. 来源

- Knauer, Grimm, Rodner. [PMLBmini](https://arxiv.org/html/2409.01635), 2024.
- Shinn et al. [Reflexion](https://arxiv.org/html/2303.11366), 2023.
- Pryzant et al. [ProTeGi](https://arxiv.org/html/2305.03495), EMNLP 2023.
- Zhang et al. [AgentOptimizer](https://arxiv.org/html/2402.11359), 2024.
- Opsahl-Ong et al. [MIPRO](https://arxiv.org/html/2406.11695), 2024.
