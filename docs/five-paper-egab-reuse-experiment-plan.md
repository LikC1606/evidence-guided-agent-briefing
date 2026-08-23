# 五篇论文资产复用下的 EGAB 实验方案

更新日期：2026-08-23

关联审计：[相关论文实验方法审计与 EGAB 复用方案](related-work-experimental-methods.md)

## 1. 目标

本方案不复刻五篇论文的完整方法，而是复用其中已经公开、可审计的实验资产：

- 数据集或任务环境；
- train/dev/test 或交叉验证划分；
- endpoint 和过程指标；
- 简单基线或论文方法基线。

在这些资产上重新定义并隔离 EGAB 干预，回答两个问题：

1. 在相同下游 agent、数据、评估器、seed 和预算下，加入冻结的外部证据先验是否改善搜索？
2. EGAB 整体 runtime 是否优于原生搜索，并能否接近或超过论文中的专用优化方法？

涉及的论文是：

1. PMLBmini：低数据表格分类。
2. Reflexion：多 trial 语言 agent 与短期语言反馈。
3. ProTeGi：基于错误批评的 prompt 优化。
4. AgentOptimizer：函数集合的离线 agent 优化。
5. MIPRO：多阶段 LM 程序的 instruction/demo 优化。

本方案是新的 EGAB 研究，不是这些论文的数值复现。只要模型版本、公开数据版本或原始
随机样本 ID 不同，结果必须标注为“protocol reuse”，不能标注为“exact reproduction”。

## 2. 统一的 EGAB 干预

### 2.1 冻结输入

每个任务在任何 arm outcome 产生前冻结：

- `task_contract`：任务、指标方向、允许编辑面、禁止编辑面和成功阈值；
- `split_manifest`：数据版本、样本 ID、fold、seed 和文件 hash；
- `action_space`：可执行动作和单位成本；
- `initial_candidate`：所有 arm 共用的起始模型、prompt、程序或函数集合；
- `external_prior`：1--4 条可证伪的路线建议和 1--5 个来源 URL；
- `budget`：按 evaluator calls、example evaluations、tool actions、tokens 和 wall time 记录；
- `model_manifest`：provider、model snapshot、temperature、prompt、retry 和 timeout。

外部先验只能来自公开文献、任务说明和训练侧元数据。不得包含：

- test labels、test score 或 test error；
- 同一 comparison 的任何 arm outcome；
- 论文附录中针对当前 target dataset 计算的最优超参数；
- hidden evaluator、其他 arm workspace 或未公开答案。

“实验资产来源”和“treatment prior 来源”必须分开登记。五篇论文可以定义 dataset、split、
metric 和 baseline，但论文里基于目标 test set 得出的最优配置、错误案例或结果排序不能自动
进入 EGAB prior。若确实要研究该论文知识的迁移，只能在不重叠的 holdout dataset/task 上
使用，并将其注册为单独的 transfer experiment。

### 2.2 每轮可见状态

EGAB proposer 每轮只能看到：

```text
frozen task contract
+ optional frozen external prior
+ current candidate and public score
+ incumbent candidate and public score
+ direction-normalized current-minus-incumbent delta
+ last 3 public trials
+ legal affordable actions
+ remaining budget
```

每轮返回一个合法动作和一条简短理由。动作执行后更新 current；只有严格改善时更新
incumbent。较差的中间 candidate 可以继续参与下一轮，从而保留多步组合改进；所有 arm
跑满相同预算，不使用 patience、连续失败 early-stop 或 outcome-dependent budget。

### 2.3 实验臂

| Arm | 可见信息和行为 | 用途 |
|---|---|---|
| `NATIVE` | 原论文/任务的简单原生搜索或未优化 agent；无 EGAB 状态和 prior | 估计整个 EGAB runtime 的效果 |
| `EGAB_NO_PRIOR` | 完整 EGAB 状态、同一 proposer、同一 action space，但 `external_prior=null` | **主机制对照** |
| `EGAB_PRIOR` | 与 `EGAB_NO_PRIOR` 完全相同，只增加冻结的相关 prior | **主 treatment** |
| `SHAM_PRIOR` | 可选；与真实 prior 长度和格式匹配，但内容与任务无关 | 排除 context 长度和注意力效应 |
| `PAPER_METHOD` | 可选；论文专用方法，如 ProTeGi、AgentOptimizer 或 MIPRO | 强方法基线，不用于隔离 prior 效应 |
| `NO_REFLECTION` | 可选；同预算下按固定合法动作顺序执行 | 检查 proposer/反馈环是否起作用 |

当前代码中的 `Base` 对应本方案的 `NATIVE`；实现时可以保留 `Base` 名称，但跨论文结果表
统一映射为 `NATIVE`，避免把任务原生基线与模型基线混淆。

主要 estimand：

```text
prior_effect = EGAB_PRIOR - EGAB_NO_PRIOR
runtime_effect = EGAB_PRIOR - NATIVE
content_effect = EGAB_PRIOR - SHAM_PRIOR
competitiveness = EGAB_PRIOR - PAPER_METHOD
```

所有差值先按指标方向归一化，使正值始终表示 EGAB 更好。论文主张若使用“外部证据先验
有效”，必须以 `prior_effect` 为主，不能只报告 `EGAB_PRIOR - NATIVE`。

## 3. 五组实验总览

| 复用来源 | 主要复用资产 | EGAB 搜索对象 | 主 endpoint | 预算单位 | 论文基线 |
|---|---|---|---|---|---|
| PMLBmini | 44 个二分类数据集、分层 3 折、ROC-AUC | 分类 pipeline/HPO 配置 | 外层 test ROC-AUC | 完整 public-dev evaluation | L2 logistic regression |
| Reflexion | HotPotQA 100 题协议；扩展 ALFWorld 134 环境/HumanEval | ReAct 搜索、推理或答题策略配置 | exact match/success/pass@1 | task trial + actor/tool calls | ReAct，无语言反思 |
| ProTeGi | 4 个分类数据集、50 dev/150 test、binary F1 | 单个 task prompt | test binary F1 | example-level LM evaluation | initial prompt、MC；ProTeGi 强基线 |
| AgentOptimizer | MATH、TabMWP、GAIA 划分与 accuracy | agent Python function set | held-out accuracy/exact match | function mutation + train evaluation | untrained GPT-4+/ReAct；AgentOptimizer 强基线 |
| MIPRO | 7 个 LM program、原 train/dev/test、任务指标 | 单模块 instruction 或 demos | test task metric | full-train-evaluation equivalent | unoptimized program、Bootstrap RS、MIPRO |

## 4. 实验 A：复用 PMLBmini

原文：[PMLBmini](https://arxiv.org/html/2409.01635)

### 4.1 复用内容

- 全部 44 个样本量不超过 500 的二分类数据集。
- 原始数据清洗约束：无 missing value，分类特征使用已数值编码版本。
- 分层 3 折外层交叉验证。
- ROC-AUC 主指标和训练 AUC 过拟合诊断。
- L2 logistic regression 简单基线；其 `lambda` 网格可复用为基线内部调参，
  但不得把论文报告的 target-dataset 最优 `lambda` 直接写入 prior。
- 跨数据集 Holm-Wilcoxon 和 critical-difference 分析作为次要统计。

### 4.2 数据划分

每个 dataset 使用冻结的 stratified outer 3-fold。对每个 outer-train fold 再建立一个
固定 public-dev 划分，或在 outer-train 内做固定 inner CV：

```text
outer train -> agent 可访问的训练数据 + public evaluator
outer test  -> 密封 endpoint，只在完整搜索结束后开启一次
```

`split_manifest.json` 必须记录 dataset version、row IDs、outer fold、inner fold 和 seed。
若库只提供随机 shuffle 而没有稳定 row ID，应先对规范化后的每行求 hash，再冻结 hash 列表。

### 4.3 EGAB 干预

搜索对象是一个分类 pipeline 配置。合法动作一次只改变一个字段，例如：

- preprocessing/scaler；
- regularization；
- model family；
- 一个模型超参数；
- calibration 或 ensemble 开关。

`EGAB_PRIOR` 使用通用低数据建议，例如先保留可信线性基线、在公共 AUC 无增益后再切换
复杂模型。prior 不得引用当前 dataset 的论文结果表。更严格的版本采用 leave-one-dataset-out
prior：目标数据集的所有结果从证据快照中删除，只允许使用其他数据集的模式。

### 4.4 Arms 与预算

- 必需：`NATIVE`、`EGAB_NO_PRIOR`、`EGAB_PRIOR`。
- 诊断：`NO_REFLECTION`、`SHAM_PRIOR`。
- 模型基线：L2 logistic regression 固定报告，但它不是 agent arm。
- 每个 `dataset x fold x agent_seed` block 预算相同。
- pilot 建议 3 个异质数据集 x 3 folds x 3 seeds x 3 arms。
- confirmatory 优先全部 44 数据集；至少 5 agent seeds。资源不足时按样本量、维度、
  类别不平衡和 meta-feature 分层预注册数据集子集。

### 4.5 指标

- 主指标：outer-test `best@budget` ROC-AUC。
- 次要：public incumbent AUC-over-evaluator-calls、actions-to-threshold、训练/测试 AUC gap。
- 过程：无效/no-op/重复动作率、model-family switch、prior adoption、contradiction-to-pivot latency。
- 成本：fit 次数、CPU/GPU 时间、proposer calls、tokens。

### 4.6 可支持结论

这组实验可以支持“EGAB 对低数据 HPO 搜索的效果”。它不能单独支持对一般语言 agent、
代码 agent 或科学发现任务的结论。

## 5. 实验 B：复用 Reflexion

原文：[Reflexion](https://arxiv.org/html/2303.11366)

### 5.1 复用内容

主任务选择 HotPotQA：

- 复用 100-question evaluation protocol；
- Actor 使用 ReAct；
- public feedback 为 exact-match 二值信号；
- 最近 3 条 trial 作为有限反馈窗口；
- NATIVE baseline 为不生成语言反思的 ReAct。

扩展任务：

- ALFWorld：134 个环境、6 类任务、每个环境最多 12 trials；主指标 task success。
- HumanEval：官方 test problems；主指标 pass@1。内部生成测试只能作为 public feedback，
  官方 hidden tests 才是 endpoint。

论文没有给出所有随机抽样的稳定 ID 时，应从官方 split 用预注册 seed 重新抽取并发布
`sample_ids.json`。此时是划分规则复用，不是原样本复现。

### 5.2 EGAB 干预

底层 Actor 始终是同一个 ReAct model。EGAB 不替换 Actor，只控制下一 trial 使用的一个
策略配置编辑：

- retrieval query instruction；
- evidence selection instruction；
- reasoning instruction；
- answer composition/format instruction。

`EGAB_NO_PRIOR` 和 `EGAB_PRIOR` 都看到相同二值反馈、trajectory summary、current/best
策略和最近 3 条记录。只有 `EGAB_PRIOR` 多出冻结的检索/推理路线 prior。不得把 gold
context、gold answer 或 endpoint error 写入 prior。

### 5.3 Arms 与预算

- `NATIVE`：ReAct 重试，保留公共轨迹，但不生成 EGAB 状态或语言策略编辑。
- `EGAB_NO_PRIOR`：完整 EGAB 反馈环，无 external prior。
- `EGAB_PRIOR`：完整 EGAB 反馈环，有冻结 prior。
- `PAPER_METHOD`：原 Reflexion self-reflection，可作为强机制基线。
- 可选 episodic-memory-only：复用论文消融，只有最近轨迹，没有语言总结。

所有 arm 必须运行相同最大 trial 数。成功后仍可停止真实交互，但统计上要把余下预算按
absorbing success state 记入曲线；不能让“早停省下的调用”同时被当成更高 endpoint 和
更低固定预算。

### 5.4 指标

- HotPotQA：exact match、success@K、trials-to-success、success AUC-over-trials。
- ALFWorld：134-task success rate、actions-to-success、重复动作/响应循环率。
- HumanEval：official pass@1、内部测试 false-positive/false-negative、trials-to-pass。
- 通用过程指标：策略 edit adoption、失败后 pivot、重复失败策略、tool/API calls 和 tokens。

### 5.5 重复与结论

- 固定问题/环境集合，至少 5 个 agent sampling seeds。
- 以 question/environment 为外推单位，seed 是单位内重复。
- 该实验支持“EGAB prior 是否改善带环境反馈的语言 agent 重试策略”，不能与 PMLB AUC
  直接合并成一个原始分数。

## 6. 实验 C：复用 ProTeGi

原文：[ProTeGi](https://arxiv.org/html/2305.03495)

### 6.1 复用内容

- Jailbreak、Ethos、Liar、Arabic Sarcasm 四个二分类任务。
- 每个任务 50 development、150 test；若原 sample IDs 不可得，使用公开 seed 重建并冻结。
- test binary F1 主指标。
- 初始 prompt 作为共同起点；两条 few-shot examples 在搜索中固定。
- `initial prompt` 和 directionless Monte Carlo 作为基础基线。
- 完整 ProTeGi beam/bandit 方法作为 `PAPER_METHOD` 强基线。

### 6.2 EGAB 干预

搜索对象为一个 task prompt。每轮 EGAB 只产生一个候选 prompt，合法编辑类型为：

- add clarification；
- remove ambiguity；
- rewrite decision boundary；
- revise output format；
- revert one prior edit。

候选生成可以读取 development errors 的聚合公共摘要，但不能读取 test examples 或 test F1。
`external_prior` 在看到本次 run 的 development outcomes 前冻结，只描述可证伪的 prompt
设计路线；它不是由当前 50 个 dev errors 动态生成的 textual gradient。

### 6.3 Arms 与预算

- `NATIVE`：初始 prompt 或 matched-cost directionless single-candidate edits。
- `EGAB_NO_PRIOR`：单候选、current/incumbent、最近 3 次 dev F1，无 prior。
- `EGAB_PRIOR`：相同流程，加冻结 prior。
- `PAPER_METHOD`：ProTeGi beam + bandit。
- `SHAM_PRIOR`：推荐作为 prompt 长度控制。

预算不能按“轮”匹配。主预算单位是 example-level task-model evaluations：

```text
evaluation_cost = 被实际评分的 example 数
proposal_cost = proposer LM calls + tokens
total_cost = evaluation_cost + 预注册换算后的 proposal_cost
```

主表至少同时报告：full-dev-evaluation equivalents、真实 LM calls、input/output tokens、
wall time。建议与原论文一样覆盖 12--50 evaluations-per-candidate 的预算曲线，但所有方法
在每个预算 horizon 比较时必须消耗不超过同一累计成本。

### 6.4 指标与重复

- 主指标：密封 test binary F1 at matched budget。
- 次要：dev incumbent AUC、test gain over initial prompt、候选方差和 overfit gap。
- 过程：有方向的错误修正率、重复编辑率、无效输出率。
- 原论文使用 3 trials；本研究 pilot 可用 3，confirmatory 至少 5 seeds。
- 每个任务分别报告 paired delta，再对四任务的主比较做 Holm 校正。

## 7. 实验 D：复用 AgentOptimizer

原文：[AgentOptimizer](https://arxiv.org/html/2402.11359)

### 7.1 复用内容

- MATH：7 类，每类 20 train/80 test。
- TabMWP：10 train/100 test，exact-match accuracy。
- GAIA public subset：10 train/100 test，correct rate。
- 两个 agent family：function-calling/code-interpreter agent 和 ReAct。
- 初始函数集合只含通用 Python 执行能力。
- 未训练 agent 为简单基线；完整 AgentOptimizer 为 `PAPER_METHOD`。
- 成功函数调用数和函数 cyclomatic complexity 为过程/安全指标。

原论文的随机样本 ID 若未完整发布，必须从固定数据版本用预注册 seed 重建，且所有 arms
共用同一个 `train_ids.json` 和 `test_ids.json`。

### 7.2 EGAB 干预

搜索对象是 agent function set。每轮只能执行一个结构化动作：

```text
ADD(function schema + implementation)
REVISE(existing function, one scoped change)
DELETE(existing function)
```

不得使用 `KEEP` 作为付费 no-op。若没有合法的状态改变动作，run 必须按预注册规则标记为
`no_legal_action`，同一规则对所有 arms 生效。

函数先经过 syntax、import、sandbox 和 unit-smoke validation，再在完整 train subset 上
取得公共分数。current 函数集可以暂时下降，incumbent 只在 train accuracy 严格改善时更新；
不使用 AgentOptimizer 的 rollback 和 early-stop。

external prior 只能提出函数家族或错误处理原则，不能包含 test question 的定制函数。
例如 TabMWP prior 可以建议稳定的表格解析/算术工具，但不能针对某个 test table 写函数。

### 7.3 Arms 与预算

- `NATIVE`：未训练 agent，或论文原始逐题临时代码行为。
- `EGAB_NO_PRIOR`：函数编辑 outer loop，无 prior。
- `EGAB_PRIOR`：相同 outer loop，加冻结函数路线 prior。
- `PAPER_METHOD`：AgentOptimizer progressive update + rollback/early-stop。

EGAB 固定执行 10 update epochs。每 epoch 最多一个函数动作；如果 `PAPER_METHOD` 每步允许
最多 3 个动作，则比较时要么限制它为一个动作，要么按实际 function mutations 和完整 train
evaluations 对齐累计 budget。提前终止的方法仍要在固定 horizon 报告其最后 incumbent。

### 7.4 指标与重复

- 主指标：held-out exact-match/accuracy。
- 次要：train incumbent AUC、test generalization gap、成功函数调用数。
- 安全：syntax/import/runtime failure、函数复杂度、调用错误和越权 I/O。
- 成本：函数 mutation 数、完整 train evaluations、agent/tool calls、tokens、runtime。
- confirmatory 至少 5 个 sampling/split seeds；MATH 先按 7 类分别报告，再给 macro average。

## 8. 实验 E：复用 MIPRO

原文：[MIPRO](https://arxiv.org/html/2406.11695)

### 8.1 复用内容

| Task | Train | Dev | Test | Endpoint |
|---|---:|---:|---:|---|
| HotPotQA | 500 | 500 | 2000 | 官方 LM program answer metric |
| HotPotQA Conditional | 500 | 200 | 200 | exact match + format rules |
| Iris | 75 | 0 | 75 | classification accuracy |
| Iris-Typo | 75 | 0 | 75 | classification accuracy |
| Heart Disease | 120 | 0 | 183 | binary accuracy |
| ScoNe | 500 | 500 | 1200 | entailment accuracy |
| HoVer | 500 | 500 | 1520 | Retrieval@21 |

同时复用：

- 未优化 LM program 基线；
- Bootstrap Random Search demonstration-only 基线；
- MIPRO 作为 instruction + demo 联合优化强基线；
- 每个方法 5 runs；
- HotPotQA/ScoNe 50、Iris/Heart/HotPotQA Conditional 30、HoVer 20 个
  full-train-evaluation-equivalent budgets。

### 8.2 EGAB 干预

搜索对象是 LM program configuration。每轮只能改一个模块的一个变量：

- replace one module instruction；
- add/remove/replace one demonstration；
- repair one output/parser constraint；
- revert the last change。

每次修改后运行冻结 train evaluator 得到公共反馈。论文 dev set 仅用于开发 optimizer 和
冻结超参数；confirmatory run 不允许根据 dev/test 结果改变 EGAB prompt、prior 或预算。
Iris 和 Heart Disease 没有 dev set，不得从 test 中切出调试数据；相关实现必须先在其他任务
或 synthetic smoke 上冻结。

### 8.3 Arms 与预算

- `NATIVE`：未优化 program。
- `EGAB_NO_PRIOR`：单模块单变量编辑，无 prior。
- `EGAB_PRIOR`：相同编辑，加 program/data-aware 冻结 prior。
- `PAPER_METHOD`：MIPRO。
- 诊断基线：Bootstrap RS；instruction-only 任务可再加入 Module-Level OPRO。

预算以 full-train-evaluation equivalents 为主，同时报告 minibatch trials、task-model calls、
proposer/teacher calls、tokens 和 wall time。MIPRO 的 surrogate minibatch trial 不能与 EGAB
的一次完整 train evaluation 简单按 1:1 计数。

### 8.4 指标与分析

- 每个任务沿用原 endpoint，不跨任务平均原始分数。
- 报告 test paired delta、wins/ties/losses、incumbent AUC 和成本。
- 五 runs 必须使用 matched seed、相同 task model、retriever snapshot 和 evaluator。
- HotPotQA/HoVer 应缓存并 hash 检索语料与结果，避免 Wikipedia 漂移。
- 对 7 个任务的主 prior comparison 做 Holm 校正；跨任务汇总使用 win rate 或
  direction-normalized standardized effect，标为 exploratory。

## 9. 统一预算和指标合同

### 9.1 预算

不同论文的“step”含义不同，主实验不得只按轮数匹配。每个 run 必须记录：

| 字段 | 定义 |
|---|---|
| `controller_rounds` | EGAB 或基线的 outer-loop 次数 |
| `candidate_evaluations` | 被 evaluator 评分的候选数 |
| `example_evaluations` | 所有候选实际评价的样本数之和 |
| `task_model_calls` | 执行分类、推理、检索或程序模块的 LM calls |
| `proposer_calls` | 生成 prior-guided action/prompt/function 的 calls |
| `tool_calls` | 检索、代码解释器、环境和其他工具调用 |
| `input_tokens` / `output_tokens` | 所有模型调用的 token 使用量 |
| `wall_time_seconds` | 端到端时间 |
| `estimated_cost` | 使用冻结价格表计算的成本，仅作辅助指标 |

主 budget 选取与任务 evaluator 最接近的单位；其他成本同时报告。若方法超过主 budget，
其超过 horizon 后的结果不得进入该 horizon 的比较。

### 9.2 通用结果字段

- `endpoint_at_budget`
- `best_public_at_budget`
- `direction_normalized_gain_over_initial`
- `incumbent_auc_normalized`
- `cost_to_threshold`
- `invalid_action_rate`
- `repeat_failure_rate`
- `prior_adoption_rate`
- `contradiction_to_pivot_latency`
- `run_failure_type`

`endpoint_at_budget` 与 public search score 必须分开。任何使用 endpoint 指导后续动作的 run
都标记为 contaminated，不进入 confirmatory 主分析。

## 10. 统计方案

### 10.1 分析单位

- PMLBmini：dataset 是外推单位；fold/seed 是 dataset 内重复。
- Reflexion：question/environment/problem 是外推单位；seed 是单位内重复。
- ProTeGi：dataset 是外推单位；split seed/agent seed 是内部重复。
- AgentOptimizer：task 或 MATH category 是外推单位；sample/agent seed 是内部重复。
- MIPRO：LM program task 是外推单位；run seed 是内部重复。

不得把同一 dataset 的数百 test examples 当成数百个独立方法重复。

### 10.2 主比较

每组实验预注册一个主比较：

```text
H1: EGAB_PRIOR > EGAB_NO_PRIOR at matched budget
```

报告 paired mean/median delta、95% cluster/bootstrap CI、wins/ties/losses 和原始 arm 分数。
五组实验的主检验使用 Holm 校正。`EGAB_PRIOR - NATIVE`、`EGAB_PRIOR - PAPER_METHOD`
以及 meta-feature/error-type 分层均为 secondary 或 exploratory。

### 10.3 缺失与失败

- 所有启动过的 runs 均进入 run registry。
- infrastructure failure、invalid proposal、timeout、budget overrun 和 contamination 分开编码。
- 主表给 intention-to-treat 风格的全量结果；另给符合协议的 valid-run sensitivity analysis。
- 不得因 treatment 表现差而重跑该 arm；重跑规则必须按对称、预注册的基础设施标准触发。

## 11. 执行阶段

### 阶段 0：基础设施恢复

1. 恢复 AgentHPOBench helper/evaluator 或实现独立 PMLBmini adapter。
2. 给 matched runner 增加 `EGAB_NO_PRIOR`，并保持 `Base/EGAB/No-reflection` 兼容。
3. 实现按 evaluator call 积分的 normalized incumbent AUC。
4. 实现 split、prior、model、retrieval 和 artifact hashes。
5. 修复仓库 `doctor` 与 manifest，确保 clean preflight。

### 阶段 1：每组最小 pilot

| 组 | Pilot 范围 | 通过条件 |
|---|---|---|
| PMLBmini | 3 datasets x 3 folds x 3 seeds x 3 arms | 无 test 泄漏；全部 arm 能跑满预算 |
| Reflexion | 20 HotPotQA questions x 3 seeds x 3 arms | trial、feedback、absorbing success 记账正确 |
| ProTeGi | 1 task x 3 seeds x 3 arms | F1、prompt hash、example-call budget 可重建 |
| AgentOptimizer | TabMWP x 3 seeds x 3 arms | 函数 sandbox、train/test 隔离、动作成本正确 |
| MIPRO | Iris + HotPotQA x 3 seeds x 3 arms | single/multi-stage adapter 与 full-eval budget 对齐 |

Pilot 只用于修复协议和估计成本，不用于选择对 treatment 有利的任务或主指标。

### 阶段 2：冻结 confirmatory protocol

- 发布所有 sample/fold IDs 和 hashes。
- 冻结各任务 prior 与 source snapshots。
- 冻结 arms、预算、模型、prompt、失败处理和统计脚本。
- 用 synthetic/dummy outcome 运行全套分析，禁止查看真实 endpoint。

### 阶段 3：confirmatory 执行

1. 在每个 matched block 内平衡/randomize arm 顺序。
2. 每个 arm 使用独立 workspace 和 cache namespace。
3. 搜索阶段只开放 public evaluator。
4. 所有 arms 完成并通过审计后一次性开启 endpoints。
5. 运行预冻结统计脚本，输出每组结果和五组 Holm 校正结果。

## 12. 必需产物

建议每组按以下目录保存：

```text
artifacts/five-paper-reuse/<paper>/<task>/<block_id>/
  protocol.json
  split_manifest.json
  model_manifest.json
  budget_contract.json
  prior/
    external_prior.json
    source_snapshot_manifest.json
  arms/
    NATIVE/
    EGAB_NO_PRIOR/
    EGAB_PRIOR/
    SHAM_PRIOR/          # optional
    PAPER_METHOD/        # optional
  endpoint/
    sealed_manifest.json
    endpoint_scores.json
  audit/
    contamination_report.json
    budget_report.json
    valid_run_report.json
```

跨论文汇总至少包含：

- `run_registry.csv`
- `paired_effects_by_task.csv`
- `cost_by_arm.csv`
- `process_metrics_by_arm.csv`
- `five_family_holm_tests.json`
- `claim_boundary.md`

## 13. Go/No-Go 条件

满足以下条件后才能称为正式 EGAB 测试：

- `EGAB_PRIOR` 与 `EGAB_NO_PRIOR` 除 prior 外完全相同；
- split 和 endpoint 隔离可由 artifact hash 复核；
- 三个核心 arms 在同一 block 使用匹配 seed/model/budget/evaluator；
- 任意 arm 的失败和超预算都没有被静默删除；
- 至少一个非表格任务族完成 confirmatory runs；
- incumbent AUC、endpoint、成本和过程指标均能从原始日志重建；
- 主比较和统计脚本在 endpoint 开启前冻结。

任一条件不满足时，结果只能标记为 wiring、pilot、development 或 diagnostic，不能作为
“external evidence prior improves agent optimization”的正式证据。

## 14. 推荐优先级

1. **PMLBmini**：最容易先建立正确的 outer-test 隔离和 matched HPO 主实验。
2. **ProTeGi**：数据划分和 F1 清楚，适合验证 EGAB prompt 优化和 matched API budget。
3. **MIPRO**：覆盖多阶段程序，但需要 DSPy、retriever 和更复杂成本核算。
4. **Reflexion**：适合机制验证，但环境、重试和成功早停记账更复杂。
5. **AgentOptimizer**：最依赖函数 sandbox、工具执行和高成本 agent model，最后接入。

最小可发表组合应至少包含 PMLBmini、一个 prompt/LM-program 任务和一个环境/工具 agent
任务。只跑 PMLBmini 仍然只能支持低数据 HPO 场景结论。
