# 五篇论文资产复用下的 EGAB 实验方案

更新日期：2026-08-23

关联审计：[相关论文实验方法审计与 EGAB 复用方案](related-work-experimental-methods.md)

## 1. 目标

本方案不复刻五篇论文的完整方法，而是复用其中已经公开、可审计的实验资产：

- 数据集或任务环境；
- train/dev/test 或交叉验证划分；
- endpoint 和过程指标；
- 简单基线或论文方法基线。

在这些资产上把 DeepScientist 固定为下游研究 agent，并把 EGAB 定义为挂载到 DeepScientist
quest 中的 pre-execution warm-start 工具，回答两个问题：

1. 在相同 DeepScientist 版本、runner/model、数据、评估器、seed 和预算下，挂载经过验证的
   EGAB policy brief 是否优于 DeepScientist cold start？
2. EGAB 的结构化 policy 是否比相同证据内容的自然语言 brief 更有效，并能否让 DeepScientist
   接近或超过论文中的专用优化方法？

涉及的论文是：

1. PMLBmini：低数据表格分类。
2. Reflexion：多 trial 语言 agent 与短期语言反馈。
3. ProTeGi：基于错误批评的 prompt 优化。
4. AgentOptimizer：函数集合的离线 agent 优化。
5. MIPRO：多阶段 LM 程序的 instruction/demo 优化。

本方案是新的 EGAB 研究，不是这些论文的数值复现。只要模型版本、公开数据版本或原始
随机样本 ID 不同，结果必须标注为“protocol reuse”，不能标注为“exact reproduction”。

## 2. 统一的 EGAB -> DeepScientist 干预

本方案的因果干预发生在 DeepScientist 的输入挂载面，不发生在 task evaluator 或论文方法内部：

```text
论文数据/划分/evaluator adapter
              |
              v
独立 DeepScientist quest + 固定 runner/model
              |
      arm-specific input mount
       /          |           \
 NO_BRIEF   FREE_TEXT_BRIEF   VERIFIED_POLICY_BRIEF
    none      free text       EGAB agent_brief + policy_ir
              |
              v
DeepScientist 提出动作 -> adapter 执行/评分 -> public feedback -> DeepScientist 下一轮
```

EGAB 负责在运行前构建、验证和隔离 warm-start artifact；DeepScientist 负责理解任务、提出候选、
调用实验并根据公共反馈迭代。不得另设一个“EGAB proposer”替代 DeepScientist，否则测到的是另一套
agent/controller，而不是“EGAB 用在 DeepScientist 上”的效果。

### 2.1 冻结输入

每个任务在任何 arm outcome 产生前冻结：

- `task_contract`：任务、指标方向、允许编辑面、禁止编辑面和成功阈值；
- `split_manifest`：数据版本、样本 ID、fold、seed 和文件 hash；
- `action_space`：可执行动作和单位成本；
- `initial_candidate`：所有 arm 共用的起始模型、prompt、程序或函数集合；
- `deepscientist_manifest`：DeepScientist 版本、home/quest layout、runner、runner model 和启动参数；
- `egab_source_snapshot`：生成 warm-start 的证据卡、来源 URL、人工复核和全部 hash；
- `egab_verified_artifacts`：`agent_brief.md`、`policy_ir.json` 及其验证报告；
- `free_text_control`：与 treatment 使用相同 retained evidence、但移除结构化 policy 的 prose brief；
- `budget`：按 evaluator calls、example evaluations、tool actions、tokens 和 wall time 记录；
- `model_manifest`：provider、model snapshot、temperature、prompt、retry 和 timeout。

外部先验只能来自公开文献、任务说明和训练侧元数据。不得包含：

- test labels、test score 或 test error；
- 同一 comparison 的任何 arm outcome；
- 论文附录中针对当前 target dataset 计算的最优超参数；
- hidden evaluator、其他 arm workspace 或未公开答案。

“实验资产来源”和“EGAB artifact 来源”必须分开登记。五篇论文可以定义 dataset、split、
metric 和 baseline，但论文里基于目标 test set 得出的最优配置、错误案例或结果排序不能自动
进入 EGAB artifact。若确实要研究该论文知识的迁移，只能在不重叠的 holdout dataset/task 上
使用，并将其注册为单独的 transfer experiment。

### 2.2 每轮可见状态

DeepScientist 每轮只能看到：

```text
frozen task contract
+ arm-specific frozen mount:
    NO_BRIEF: nothing
    FREE_TEXT_BRIEF: free_text_brief.md
    VERIFIED_POLICY_BRIEF: agent_brief.md then policy_ir.json
+ current candidate and public score
+ incumbent candidate and public score
+ direction-normalized current-minus-incumbent delta
+ last 3 public trials
+ legal affordable actions
+ remaining budget
```

DeepScientist 每轮返回一个合法动作和一条简短理由，论文 adapter 执行动作并返回 public score。
动作执行后更新 current；只有严格改善时更新
incumbent。较差的中间 candidate 可以继续参与下一轮，从而保留多步组合改进；所有 arm
跑满相同预算，不使用 patience、连续失败 early-stop 或 outcome-dependent budget。

`VERIFIED_POLICY_BRIEF` 必须在第一次实质性提议前按顺序读取 `agent_brief.md`、`policy_ir.json`；
`FREE_TEXT_BRIEF` 只能读取 `free_text_brief.md`；`NO_BRIEF` 不得搜索、推断或读取任何 EGAB
artifact。三臂都由同一个 DeepScientist runner 执行，差异只能来自预注册的 arm mount。

### 2.3 实验臂

| Arm | 可见信息和行为 | 用途 |
|---|---|---|
| `NO_BRIEF` | DeepScientist cold start；不挂载任何 EGAB artifact | **主 control；估计 EGAB 总工具效果** |
| `FREE_TEXT_BRIEF` | 同一 DeepScientist，挂载相同 retained evidence 的自然语言 brief，不挂载 policy IR | 控制“只是多给了文本/证据” |
| `VERIFIED_POLICY_BRIEF` | 同一 DeepScientist，挂载验证后的 `agent_brief.md` 和 `policy_ir.json` | **主 treatment** |
| `SEARCH_ONLY` | 可选；只挂载检索摘要，不含 reviewed route policy | 区分检索收益与 EGAB 编译收益 |
| `IRRELEVANT_BRIEF` | 可选；挂载长度/格式匹配但任务无关的 brief | 排除 context 长度和通用提示效应 |
| `PAPER_METHOD` | 可选；论文专用方法，如 ProTeGi、AgentOptimizer 或 MIPRO | 强方法基线，不用于隔离 prior 效应 |

仓库现有 artifact 和 DeepScientist runner 已使用前三个正式名称，五论文 adapter 不应再把它们
重命名为 `NATIVE`、`EGAB_NO_PRIOR` 或 `EGAB_PRIOR`。论文的固定模型/未优化程序基线可以单独
报告为 `MODEL_BASELINE`，但不能代替 `NO_BRIEF` DeepScientist cold-start arm。

主要 estimand：

```text
total_egab_effect = VERIFIED_POLICY_BRIEF - NO_BRIEF
structured_policy_effect = VERIFIED_POLICY_BRIEF - FREE_TEXT_BRIEF
compiler_effect = VERIFIED_POLICY_BRIEF - SEARCH_ONLY
content_specificity = VERIFIED_POLICY_BRIEF - IRRELEVANT_BRIEF
competitiveness = VERIFIED_POLICY_BRIEF - PAPER_METHOD
```

所有差值先按指标方向归一化，使正值始终表示 DeepScientist + EGAB 更好。主论文结论使用
`total_egab_effect`；若主张收益来自结构化 route policy 而不只是额外文本，还必须同时支持
`structured_policy_effect`。

## 3. 五组实验总览

| 复用来源 | 主要复用资产 | DeepScientist 搜索对象 | 主 endpoint | 预算单位 | 论文基线 |
|---|---|---|---|---|---|
| PMLBmini | 44 个二分类数据集、分层 3 折、ROC-AUC | 分类 pipeline/HPO 配置 | 外层 test ROC-AUC | 完整 public-dev evaluation | L2 logistic regression |
| Reflexion | HotPotQA 100 题协议；扩展 ALFWorld 134 环境/HumanEval | ReAct 搜索、推理或答题策略配置 | exact match/success/pass@1 | task trial + actor/tool calls | ReAct，无语言反思 |
| ProTeGi | 4 个分类数据集、50 dev/150 test、binary F1 | 单个 task prompt | test binary F1 | example-level LM evaluation | initial prompt、MC；ProTeGi 强基线 |
| AgentOptimizer | MATH、TabMWP、GAIA 划分与 accuracy | agent Python function set | held-out accuracy/exact match | function mutation + train evaluation | untrained GPT-4+/ReAct；AgentOptimizer 强基线 |
| MIPRO | 7 个 LM program、原 train/dev/test、任务指标 | 单模块 instruction 或 demos | test task metric | full-train-evaluation equivalent | unoptimized program、Bootstrap RS、MIPRO |

### 3.1 执行说明和实现边界

下面五份流程是 confirmatory experiment 的执行规范，不表示仓库已经实现五个论文适配器。
仓库现有的冻结、workspace 审计、matched-arm 比较和报告工具可以复用；数据下载、论文任务
evaluator、候选执行器和 endpoint scorer 仍需逐项实现。文中出现的下列路径均为**建议的待实现
入口**，在对应文件和测试存在前不得直接当作可运行命令：

```text
scripts/five_paper_reuse/materialize_<family>.py       # [待实现] 数据与划分物化
scripts/five_paper_reuse/run_<family>_block.py         # [待实现] 单个 matched block
scripts/five_paper_reuse/score_<family>_endpoint.py    # [待实现] 密封 endpoint
scripts/five_paper_reuse/analyze_<family>.py           # [待实现] 任务族统计
```

可以直接复用的仓库能力包括：

- `scripts/run_deepscientist_outcome_run.py`：为一个 arm 创建隔离的 DeepScientist quest 并执行任务；
- `scripts/generate_arm_artifacts.py`：生成 `NO_BRIEF/FREE_TEXT_BRIEF/VERIFIED_POLICY_BRIEF` mounts；
- `scripts/freeze_prior_confirmatory.py`：在 outcome 产生前冻结 prior 及其来源；
- `scripts/audit_prior_workspace.py`：检查 treatment artifact、workspace 和禁止挂载内容；
- `scripts/compare_matched_arms.py`：对 matched seeds 的 arm 结果做配对比较；
- `scripts/generate_experiment_report.py`：从已验证结果生成实验报告。

当前 `run_deepscientist_outcome_run.py` 原生接受三个核心 arms；`generate_arm_artifacts.py` 虽可生成
`SEARCH_ONLY` 和 `IRRELEVANT_BRIEF`，但 diagnostic runs 仍需先扩展 runner 的
`ARM_REQUIRED_FILES`、message 和 mount audit contract。未完成该扩展前只运行三个核心 arms。

每个待实现 adapter 至少要有四类测试：固定 fixture 的 split/hash 测试、public/endpoint 隔离
测试、预算账本测试，以及相同 seed 下可重复的最小 block 测试。只有对应 SOP 的“验收条件”
全部通过后，才进入正式运行。

`run_<family>_block.py` 的职责不是另起 controller，而是把论文任务及 adapter CLI 放入
`benchmark/`，再对三个 arms 各调用一次 `run_deepscientist_outcome_run.py`。DeepScientist 在 quest
内自主调用 adapter CLI、读取 public score 和提出下一候选；block runner 只负责隔离、预算和汇总。

### 3.2 DeepScientist/EGAB 使用标记

| 标记 | 执行者和职责 |
|---|---|
| `[ADAPTER]` | 五论文 adapter 负责数据、划分、动作校验、候选执行、public evaluator 和 endpoint；不由 DeepScientist 或 EGAB 改写 |
| `[EGAB-BUILD]` | EGAB 在 arm outcome 前构建并验证 evidence、`agent_brief.md`、`policy_ir.json` 和 control artifacts |
| `[DS-RUN]` | DeepScientist 是 live search agent：创建隔离 quest、理解 benchmark、提出动作、读取 public feedback 并迭代 |
| `[EGAB->DS]` | `VERIFIED_POLICY_BRIEF` quest 在 `[DS-RUN]` 中按合同读取 EGAB artifacts；这是主 treatment |
| `[DS-COLD]` | `NO_BRIEF` quest 使用同一 DeepScientist runner/model，但不暴露任何 EGAB artifact；这是主 control |
| `[PAPER-BASELINE]` | 可选论文专用方法；不是 DeepScientist 主因果对照 |

单个 matched block 的真实调用链为：

```text
[EGAB-BUILD] generate_arm_artifacts.py
          |
          +-- NO_BRIEF: no files ----------------------+
          +-- FREE_TEXT_BRIEF: free_text_brief.md -----+--> run_deepscientist_outcome_run.py
          +-- VERIFIED_POLICY_BRIEF:                    |      -> one isolated DeepScientist quest/arm
                agent_brief.md + policy_ir.json --------+      -> DeepScientist optimize/experiment loop
                                                               -> paper adapter/evaluator feedback
```

DeepScientist 不负责构建 treatment artifact，也不能在运行中改写 `agent_brief.md` 或
`policy_ir.json`。EGAB 不代替 DeepScientist 逐轮提出候选，也不计算 endpoint。所有 arms 的
DeepScientist version、runner/model、初始 benchmark、action space、seed、evaluator 和预算相同；
主 treatment 与 control 的预注册差异只有 EGAB mount。

五篇论文的 DeepScientist 使用位置为：

| 实验 | EGAB 构建 | DeepScientist pilot/matrix | DeepScientist live loop | 不使用 DeepScientist |
|---|---|---|---|---|
| PMLBmini | A3 | A4 | A5 | A0--A2、A6 |
| Reflexion | B2 | B3 | B4 | B0--B1、B5 |
| ProTeGi | C2 | C3 | C4 | C0--C1、C5 |
| AgentOptimizer | D2 | D3 | D4 | D0--D1、D5 |
| MIPRO | E2 | E3 | E4 | E0--E1、E5 |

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

DeepScientist 在每轮从合法动作中选择下一项 pipeline 编辑。`VERIFIED_POLICY_BRIEF` 向同一个
DeepScientist 挂载通用低数据路线，例如先保留可信线性基线、在公共 AUC 无增益后再切换复杂
模型。EGAB artifact 不得引用当前 dataset 的论文结果表；更严格版本采用
leave-one-dataset-out evidence，删除目标数据集的所有结果。

### 4.4 Arms 与预算

- 必需：`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`，三者均由 DeepScientist 执行。
- 诊断：`SEARCH_ONLY`、`IRRELEVANT_BRIEF`。
- 模型基线：L2 logistic regression 固定报告，但它不是 agent arm。
- 每个 `dataset x fold x agent_seed` block 预算相同。
- pilot 建议 3 个异质数据集 x 3 folds x 3 seeds x 3 arms。
- confirmatory 优先全部 44 数据集；至少 5 agent seeds。资源不足时按样本量、维度、
  类别不平衡和 meta-feature 分层预注册数据集子集。

### 4.5 指标

- 主指标：outer-test `best@budget` ROC-AUC。
- 次要：public incumbent AUC-over-evaluator-calls、actions-to-threshold、训练/测试 AUC gap。
- 过程：无效/no-op/重复动作率、model-family switch、EGAB route adoption、contradiction-to-pivot latency。
- 成本：fit 次数、CPU/GPU 时间、DeepScientist decision/runner calls、tokens。

### 4.6 可支持结论

这组实验可以支持“EGAB 对 DeepScientist 低数据 HPO 搜索的效果”。它不能单独支持对一般语言 agent、
代码 agent 或科学发现任务的结论。

### 4.7 完整实验流程（SOP）

#### A0. 环境和责任边界 `[ADAPTER]`

1. 建立独立环境并冻结 Python、PMLB/PMLBmini、NumPy、pandas、scikit-learn 和各模型库版本；
   把 `pip freeze`、操作系统、CPU 型号和线程变量写入 `environment.json`。
2. 固定 `OMP_NUM_THREADS=1`、`MKL_NUM_THREADS=1` 等并行参数。若模型本身使用并行训练，
   必须对全部 arms 使用相同线程数，避免 wall-time 比较失真。
3. 设立三个相互隔离的角色：search runner 只能读取 outer-train；endpoint scorer 只能读取
   outer-test；analysis runner 只能读取已汇总的 score。正式运行时 search runner 的文件权限
   不应允许打开 endpoint labels。
4. 创建 `artifacts/five-paper-reuse/pmlbmini/registry/`，先登记每个计划 block，状态依次只能从
   `planned -> materialized -> public_complete -> audit_passed -> endpoint_scored -> analyzed` 转移。

#### A1. 数据获取、规范化和划分冻结 `[ADAPTER]`

1. 从预注册来源下载 44 个二分类数据集；记录下载 URL、版本/commit、许可、原文件 SHA-256
   和下载日期。禁止从论文结果表反推或筛掉 EGAB 表现不佳的数据集。
2. 对每个数据集执行唯一的一次规范化：固定列顺序、目标列、正类标签、数值 dtype、缺失值
   检查和重复行处理。任何清洗失败都写入 `materialization_errors.jsonl`，不能静默删除行。
3. 为每一行计算稳定 `row_id = SHA256(dataset_id || canonical_feature_row || label || duplicate_index)`；
   重复行用原始行序号生成 `duplicate_index`，避免相同内容映射到同一 ID。
4. 使用一个冻结的 split seed 建立 stratified outer 3-fold。每个 outer-train 内建立固定 inner
   3-fold；若最小类别无法支持 3-fold，则按预注册规则降为 2-fold并把数据集标记为
   `inner_fold_exception`，不得按结果决定降级。
5. 输出 `split_manifest.json`，逐 fold 列出 outer-train、outer-test、inner-train 和 inner-dev 的
   row IDs、类别计数、seed 与 hash。重新物化两次，要求 manifest byte-for-byte 相同。
6. 把 outer-test features/labels 移到 endpoint 目录；search workspace 只挂载 outer-train 及
   inner folds。用故意读取 outer-test 的负向测试确认访问会失败。

#### A2. 公共 evaluator、endpoint evaluator 和起点 `[ADAPTER]`

1. public evaluator 输入一个完整 pipeline JSON，在每个 inner fold 上只用 inner-train 拟合，
   在 inner-dev 计算 ROC-AUC，返回各折 AUC、均值、标准差、训练 AUC 和失败代码。预处理器
   必须在各 inner-train 内重新拟合，不能在 outer-train 或全数据上预拟合。
2. endpoint evaluator 仅接受搜索结束后冻结的 incumbent。它在全部 outer-train 上重拟合一次，
   在 outer-test 上计算 ROC-AUC；同一 `block x arm` 只允许一次有效 endpoint 请求。
3. 若预测只输出硬标签或单一类别导致 ROC-AUC 无法定义，按冻结规则记为 evaluator failure；
   禁止临时改用 accuracy。类别退化 fold 应在划分 preflight 阶段被阻止。
4. 起点统一为带标准化的 L2 logistic regression。其 `lambda` 只能由 inner folds 上的冻结网格
   选择；保存起点配置、public 分数和 fitted artifact hash。所有 arms 必须从同一个配置 hash
   开始，但各自重新拟合，禁止共享可变模型对象。
5. 用三个 synthetic fixtures 验证 evaluator：完美可分数据 AUC 接近 1、随机预测接近 0.5、
   反向预测接近 0。再用标签置换测试确认 public evaluator 不可能读取 outer-test labels。

#### A3. 动作空间和 EGAB artifact 冻结 `[EGAB-BUILD]`

1. 把 action schema 写成 JSON Schema。每个动作只改变 `scaler`、`model_family`、一个超参数、
   `calibration` 或 `ensemble` 中的一个字段；列出每个字段的有限取值/范围、类型和条件依赖。
2. DeepScientist 只能从 schema 给出的合法单字段变化中选择动作；三个核心 arms 使用完全相同的
   schema。seeded uniform random mutation 可作为额外 `RANDOM_SEARCH` baseline，但不是
   DeepScientist cold-start control。
3. 对非法组合先做静态验证，例如不允许向 logistic regression 写入 tree depth。静态非法动作
   计一次 DeepScientist decision call，但不触发 fit；运行时 fit 失败计一次 candidate evaluation。
4. 定义配置 canonicalization：key 排序、浮点精度和默认值展开，然后以 hash 判定重复/no-op。
   已评价过的配置再次提出时仍扣 decision 成本，是否复用 public score必须在 protocol 中固定；
   推荐复用确定性 score，并把该轮记为 `duplicate_action`，不重复消耗 fit。
5. `[EGAB-BUILD]` 在任何 target outcome 产生前，只用公开低数据学习、pipeline/HPO 和过拟合
   诊断证据构建 evidence registry；整理路线、反例和适用条件。目标 dataset 的论文结果和当前
   44-dataset outcome 不得进入 EGAB build context。
6. `[EGAB-BUILD]` 人工复核后编译 `agent_brief.md` 和 `policy_ir.json`。每条 route 包含
   `claim`、`actionable_route`、
   `expected_observation`、`falsification` 和来源快照 hash。执行 leave-one-dataset-out 检查，确保
   artifact 中没有当前 target dataset 的性能、最优配置或 test 误差。
7. `[EGAB-BUILD]` 用 `generate_arm_artifacts.py` 生成三个隔离 mounts：`NO_BRIEF` 无文件；
   `FREE_TEXT_BRIEF` 只含相同证据内容的 prose；`VERIFIED_POLICY_BRIEF` 含 `agent_brief.md` 和
   `policy_ir.json`。可选生成 `IRRELEVANT_BRIEF`，随后冻结 bundle hashes 并执行 artifact audit。

#### A4. Pilot 和正式矩阵冻结 `[DS-COLD]` `[EGAB->DS]`

1. 按样本量、特征数、类别不平衡和线性可分性选择 3 个预注册 pilot 数据集；选择依据必须在
   查看任何 arm delta 前写入 `pilot_selection.json`。
2. 运行 `3 datasets x 3 folds x 3 seeds x 3 core arms`。Pilot 只检查：数据泄漏、配置可执行率、
   预算记账、日志重建、运行时间和 endpoint 单次开启，不根据效果修改 EGAB artifacts。
3. 根据 pilot 的资源消耗冻结 confirmatory budget `B_A`（完整 public evaluations 数）和至少
   5 个 agent seeds。若只跑 44 数据集的预注册子集，必须在看到 treatment outcome 前按
   meta-feature 分层抽取并固定数据集 ID。
4. 生成矩阵：`block_id = dataset_id / outer_fold / agent_seed`。每个 block 至少包含三个核心
   DeepScientist arms；使用 Latin-square 或 hash-based permutation 平衡 arm 运行顺序，同时保证
   DeepScientist version、runner/model、seed、起点、evaluator、预算和 action schema hash 完全相同。
5. 用 dummy scores 跑通最终统计脚本，然后冻结 protocol、矩阵、EGAB bundles、分析脚本和 hashes。

#### A5. 单个 matched block 的执行 `[DS-RUN]` `[EGAB->DS]`

1. 为每个 arm 创建新的 DeepScientist quest/workspace/cache；校验 `split_hash`、DeepScientist
   manifest、runner/model、`action_space_hash`、`initial_candidate_hash` 和 arm bundle hash。
2. 用 `run_deepscientist_outcome_run.py` 启动三个 quest。`NO_BRIEF` 不创建 `egab_input/`；
   `FREE_TEXT_BRIEF` 只挂载 `free_text_brief.md`；`VERIFIED_POLICY_BRIEF` 按顺序挂载并要求读取
   `agent_brief.md`、`policy_ir.json`。除此之外 run contract 必须相同。
3. `benchmark/` 暴露只允许 public data 的 adapter CLI。每一轮 DeepScientist 读取 current/incumbent、
   最近 trial、合法动作和预算，提出一个 pipeline 动作和理由，再调用 CLI；adapter 校验 schema、
   预算和 duplicate，物化 pipeline并运行 public evaluator；结果返回同一 quest并更新 state，写入
   append-only `trajectory.jsonl`。
4. 每条 trajectory 记录轮号、前后配置 hash、动作、理由、EGAB route IDs、inner-fold scores、
   direction-normalized delta、incumbent hash、各成本增量、随机种子、开始/结束时间和错误代码。
5. 所有 DeepScientist arms 运行到 `B_A`。非法动作、重复动作和 fit failure 不触发额外预算；
   若静态非法动作不计 fit，则用预注册的最大 DeepScientist decision calls 同时封顶，防止某 arm
   通过无限重提议获得优势。
6. 仅基础设施错误（机器中断、服务端确认的瞬时故障）允许按统一 retry policy 重试；模型收敛
   失败、非法提议和低分属于实验结果，不允许重跑。重试沿用同一 run ID 并保留失败 attempt。
7. 搜索完成后写出 `public_summary.json` 和不可变 incumbent config，关闭 workspace；此时仍不
   计算 outer-test 分数。

#### A6. Endpoint、统计和验收 `[ADAPTER]`

1. 等同一 block 的核心 arms 全部 `public_complete` 后运行 contamination/budget/hash audit。
   任一 arm 未完成时先按缺失规则登记，不能只给成功 arm 开 endpoint。
2. 审计通过后，由 endpoint scorer 对每个 arm 的 frozen incumbent 统一重拟合并评分；保存
   outer-test predictions、labels hash、ROC-AUC、fit log 和 scorer version。endpoint 结果不得
   回写 DeepScientist quest。
3. 先在 seed/fold 内形成 paired delta，再以 dataset 为外推单位做 cluster bootstrap CI；报告
   dataset-level wins/ties/losses。Holm-Wilcoxon/CD 图是次要分析，不能用 fold 当独立数据集。
4. 同时报告 outer-test best@budget、public incumbent AUC、train-test gap、非法/重复动作率、
   brief/policy read、EGAB route adoption、contradiction-to-pivot latency、fit 次数、tokens 和 wall time。
5. 验收条件：44 个或预注册子集的 split 可重建；三核心 arms 的 matched hashes 和预算相同；
   outer-test 只开启一次；任一表格数字能回溯到 prediction、trajectory 和 manifest。否则结果
   只能标为 PMLBmini development/pilot。

## 5. 实验 B：复用 Reflexion

原文：[Reflexion](https://arxiv.org/html/2303.11366)

### 5.1 复用内容

主任务选择 HotPotQA：

- 复用 100-question evaluation protocol；
- Actor 使用 ReAct；
- public feedback 为 exact-match 二值信号；
- 最近 3 条 trial 作为有限反馈窗口；
- 论文基线为不生成语言反思的 ReAct；DeepScientist `NO_BRIEF` 是本研究的 cold-start control。

扩展任务：

- ALFWorld：134 个环境、6 类任务、每个环境最多 12 trials；主指标 task success。
- HumanEval：官方 test problems；主指标 pass@1。内部生成测试只能作为 public feedback，
  官方 hidden tests 才是 endpoint。

论文没有给出所有随机抽样的稳定 ID 时，应从官方 split 用预注册 seed 重新抽取并发布
`sample_ids.json`。此时是划分规则复用，不是原样本复现。

### 5.2 EGAB 干预

DeepScientist 是外层 trial 策略 agent，底层 Actor 始终是同一个 ReAct model。EGAB 不替换
DeepScientist 或 Actor，只向 `VERIFIED_POLICY_BRIEF` quest 提供冻结的 route policy；
DeepScientist 控制下一 trial 使用的一个策略配置编辑：

- retrieval query instruction；
- evidence selection instruction；
- reasoning instruction；
- answer composition/format instruction。

三个核心 DeepScientist arms 都看到相同二值反馈、trajectory summary、current/best 策略和最近
3 条记录；`FREE_TEXT_BRIEF` 多出非结构化 evidence prose，`VERIFIED_POLICY_BRIEF` 多出冻结的
检索/推理 policy。不得把 gold context、gold answer 或 endpoint error 写入 EGAB artifacts。

### 5.3 Arms 与预算

- `NO_BRIEF`：DeepScientist cold start，使用相同 ReAct Actor 和 trial feedback，无 EGAB mount。
- `FREE_TEXT_BRIEF`：DeepScientist 挂载自然语言 evidence brief，无 policy IR。
- `VERIFIED_POLICY_BRIEF`：DeepScientist 挂载验证后的 EGAB brief/policy IR。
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
- 该实验支持“EGAB 是否改善 DeepScientist 对带环境反馈任务的重试策略”，不能与 PMLB AUC
  直接合并成一个原始分数。

### 5.6 完整实验流程（SOP）

#### B0. 环境、模型和任务快照 `[ADAPTER]`

1. 主 confirmatory task 固定为 HotPotQA；ALFWorld 和 HumanEval 分别作为环境与代码扩展，
   必须独立生成 protocol/result，不能在主实验失败后临时改成主任务。
2. 冻结 HotPotQA 数据版本和 100 个 question IDs、检索语料/index snapshot、retriever 配置；
   ALFWorld 冻结 134 个 environment IDs 和 simulator version；HumanEval 冻结 problem IDs、
   harness commit、语言/依赖版本及容器镜像 digest。
3. 冻结同一个 ReAct Actor：provider、model snapshot、system/task prompt、temperature、top-p、
   max tokens、tool schema、timeout、retry 和 sampling seed 映射。Actor 不得在 arm 间更换。
4. 把 retrieval、environment、code execution 和模型响应分别放入 arm-specific cache namespace。
   可共享的只是不含 outcome 的只读语料/index；不得跨 arm 共享 trajectory、reflection 或答案缓存。
5. 对模型 API 使用确定的 retry policy。rate limit/5xx 可重试并保留 attempt；内容解析失败、
   无答案、错误工具调用和代码测试失败均属于实验 observation，不得伪装成基础设施重试。

#### B1. 样本、public feedback 和 endpoint 密封 `[ADAPTER]`

1. 如果原 100 题 ID 不可恢复，从官方 evaluation split 用预注册 seed 抽取一次，发布
   `sample_ids.json` 并注明 protocol reuse。抽样需按题型/答案类型检查代表性，但不能查看 arm 结果。
2. HotPotQA public feedback 只返回当前 trial 的 exact-match 0/1 和不含 gold answer 的轨迹摘要；
   endpoint 为全部固定问题在预算 K 后的最终/absorbing success。检索到的公开段落是 Actor evidence，
   gold supporting facts 不能进入 public state。
3. ALFWorld public feedback 来自环境可观察状态、动作是否执行和 trial success；环境 hidden goal
   metadata 不可见。每 trial 重置到同一 frozen initial state，禁止继承另一个 arm 改写的环境。
4. HumanEval public feedback只运行从 problem statement/训练侧策略生成的内部测试；官方 hidden
   tests 和 pass@1 scorer 完全密封。内部测试生成器、数量和 mutation seed 在运行前冻结。
5. 为每个任务实现 canary：把 endpoint-only 字段放入诱饵路径并确认 search runner 无法读取；
   扫描 prompt、trace 和缓存，发现 gold answer/hidden test 内容即标记 contamination。

#### B2. 策略对象、动作和 EGAB artifacts `[EGAB-BUILD]`

1. 用结构化 `strategy.json` 表示四个可编辑段：retrieval query、evidence selection、reasoning、
   answer composition。初始策略为所有 arms 共用的 ReAct prompt hash。
2. DeepScientist 每轮只允许对一个段执行 `REWRITE` 或 `REVERT_LAST`；设置段落长度、禁止占位符、禁止
   gold/endpoint 内容和输出格式校验。策略文本变化后重新 canonicalize/hash；相同 hash 是 no-op。
3. trajectory summary 由固定 summarizer 从 Actor trace 生成，只保留动作、观察、失败类型和
   未解决假设，不包含 evaluator 隐藏字段。summarizer model/prompt 是 model manifest 的一部分。
4. `PAPER_METHOD` 使用 Reflexion 的语言 self-reflection；三个主臂均由相同 DeepScientist 外层
   agent 提出策略编辑，区别只有 arm-specific EGAB mount。
5. `[EGAB-BUILD]` 只用公开 ReAct、检索覆盖、证据选择、反思和答案校验机制构建 evidence，
   不提供目标问题 gold outcome；人工复核后编译任务级 `agent_brief.md` 和 `policy_ir.json`。
6. `[EGAB-BUILD]` 生成三臂 artifact bundles并在任何 trial outcome 前冻结；用字符串和语义审计
   排除 100 题答案、supporting facts、ALFWorld 解法和 HumanEval 实现。

#### B3. 预算、pilot 和正式矩阵 `[DS-COLD]` `[EGAB->DS]`

1. 主预算固定为每个问题/environment/problem 的最大 trials `K`，并同时冻结每 trial 最大 Actor
   calls、tool/environment actions、tokens 和 wall time。HotPotQA pilot 可用 `K=3`，正式 K
   应在 pilot 后按资源冻结；ALFWorld 不超过复用协议的 12 trials。
2. 成功后不再产生真实 Actor 调用，以免无意义消耗，但余下 trial positions 全部填充为同一
   `absorbing_success=1`；成本曲线同时报告真实 cost 和 fixed-horizon success，不把两者混为一项。
3. Pilot 运行 20 个预注册 HotPotQA questions x 3 seeds x 3 arms，验证策略 JSON、最近 3 条历史、
   success 吸收、缓存隔离和 trace redaction。ALFWorld/HumanEval 各至少运行 3 个 smoke cases。
4. 正式矩阵以 `question_or_env_id / agent_seed` 为 block。所有 arm 使用相同输入 ID、Actor seed、
   DeepScientist runner/model、retrieval snapshot、初始策略和 K；arm 顺序按 block hash 平衡。
5. 若模型服务不支持完全重放，保存原始 request/response 和 provider request ID，并把 sampling
   variance 当作 seed 内组成；绝不能用某 arm 的实际响应作为另一 arm 的输入。

#### B4. 单个 trial loop `[DS-RUN]` `[EGAB->DS]`

1. 为每个 arm 创建 fresh DeepScientist quest 和 Actor session；挂载合同与 A5 相同。初始化共同
   策略、empty recent-history、incumbent score 和预算账本。
2. trial 1 的三个 DeepScientist arms 使用完全相同初始策略；在 trial 2 起，DeepScientist 读取
   最近最多 3 条 sanitized summaries并提出一个合法策略编辑。`VERIFIED_POLICY_BRIEF` 还必须先
   读取 EGAB brief/policy，`NO_BRIEF` 不得读取任何 EGAB 文件。
3. adapter 使用该 trial 的策略运行固定 ReAct Actor：Actor 交替输出 thought/action，tool 返回 observation，直到
   给出 final answer、成功、达到 action cap 或 timeout。每个 tool call 和 token 都实时记账。
4. public evaluator 返回二值反馈和允许公开的错误类别；写入 trial trace并反馈给 DeepScientist。
   runner 更新 current strategy，只有预注册 public objective 严格改善时更新 incumbent；二值单题任务可把首先成功
   的策略作为 incumbent，同时保留失败策略供下一轮 pivot。
5. 若成功，写入 absorbing records 到 K；若未成功，继续到 K。策略解析失败或越权动作消耗本轮
   DeepScientist decision budget，并按固定 fallback 使用上一合法策略，不能额外赠送 trial。
6. 每轮记录策略 hash/edit、route adoption、Actor/tool trace hash、feedback、重复失败模式、
   cumulative calls/tokens/time。原始内容和 redacted analysis trace 分开保存。

#### B5. Endpoint、统计和验收 `[ADAPTER]`

1. 同一 block 的 arms 完成后审计输入、K、Actor manifest、cache namespace、artifact mount 差异和 endpoint
   访问。HumanEval 还要扫描生成代码是否读取文件系统、网络或测试实现。
2. HotPotQA/ALFWorld 使用冻结 evaluator汇总 `success@K`；HumanEval 在隔离容器中仅对最终 frozen
   code 开一次 official hidden tests。保存 per-case 结果，但不给后续 case 的 DeepScientist使用。
3. 以 question/environment/problem 为 cluster 做 paired bootstrap；报告 success@K、success AUC、
   trials-to-success 的生存曲线/中位数，以及 McNemar 风格的 success discordant pairs。seed 只作
   cluster 内重复，不把每次 trial 当成独立样本。
4. 单独报告 tokens、Actor/tool calls、真实 cost-to-success、重复动作/失败率、策略 adoption 和
   pivot latency；与 `PAPER_METHOD` 的比较必须在相同 K 和成本 horizon 下进行。
5. 验收条件：trial 1 起点相同；最近历史严格不超过 3；成功后的吸收记账正确；hidden answer/test
   没有出现在 trace；每个 endpoint 可由 frozen final artifact 重建。否则只标记 Reflexion wiring/pilot。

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

搜索对象为一个 task prompt。每轮 DeepScientist 只产生一个候选 prompt，合法编辑类型为：

- add clarification；
- remove ambiguity；
- rewrite decision boundary；
- revise output format；
- revert one prior edit。

DeepScientist 可以读取 development errors 的聚合公共摘要，但不能读取 test examples 或 test F1。
`VERIFIED_POLICY_BRIEF` 的 EGAB artifacts 在看到本次 run 的 development outcomes 前冻结，只描述
可证伪的 prompt 设计路线；它不是由当前 50 个 dev errors 动态生成的 textual gradient。

### 6.3 Arms 与预算

- `NO_BRIEF`：DeepScientist cold start，单候选、current/incumbent 和最近 3 次 dev F1，无 EGAB mount。
- `FREE_TEXT_BRIEF`：同一 DeepScientist，加相同 evidence 内容的 prose brief。
- `VERIFIED_POLICY_BRIEF`：同一 DeepScientist，加冻结的 EGAB brief/policy IR。
- `PAPER_METHOD`：ProTeGi beam + bandit。
- `IRRELEVANT_BRIEF`：推荐作为 prompt 长度控制。

预算不能按“轮”匹配。主预算单位是 example-level task-model evaluations：

```text
evaluation_cost = 被实际评分的 example 数
proposal_cost = DeepScientist decision calls + tokens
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

### 6.5 完整实验流程（SOP）

#### C0. 数据、模型和划分冻结 `[ADAPTER]`

1. 从预注册公开来源获取 Jailbreak、Ethos、Liar、Arabic Sarcasm，记录版本、许可、原始文件
   hash、字段映射、语言和 label definition。不得用当前模型表现决定保留哪些任务。
2. 规范化文本时只处理确定的编码/空白问题；不翻译 Arabic、不自动改写冒犯性内容。为每条样本
   生成稳定 ID，并保存原文 hash。任何内容过滤规则在抽样前冻结并报告被过滤数量。
3. 每个任务按标签分层冻结 50 dev/150 test。若原论文 sample IDs 不可得，用一个预注册 split
   seed 重建；确认 dev/test 无 ID、文本 hash 或近重复泄漏，并输出 `split_manifest.json`。
4. search workspace 只挂载 dev text/labels；test text/labels 仅归 endpoint scorer。若 task model
   的 inference 必须看到 test text，则只能在搜索完毕后由 scorer 批量调用，不能让 DeepScientist 读取。
5. 冻结 task model 和 DeepScientist runner/model 的 snapshot、prompt、temperature、token cap、batch size、
   retry、parser 和 seed。两条 few-shot examples 必须来自允许来源并对所有 arms 完全相同。

#### C1. Evaluator、初始 prompt 和编辑协议 `[ADAPTER]`

1. 定义唯一 label parser：大小写、空白、允许的 label aliases 和无法解析规则。无法解析记为错误
   预测，不能在看见 test 输出后增加 alias。用手工 fixture 覆盖所有合法/非法格式。
2. public evaluator 对候选 prompt 在全部 50 dev examples 上推理，返回 binary F1、confusion matrix、
   每例 prediction hash 和聚合错误摘要。F1 的正类在 protocol 中显式登记。
3. endpoint evaluator 对冻结 final prompt 在 150 test examples 上运行一次；它与 public evaluator
   使用同一 task model/parser，仅输入 split 不同。测试其不会向 search runner返回逐例答案。
4. 冻结 initial prompt 和 few-shot block，计算 baseline dev F1。若 prompt 产生零可解析输出，仍作为
   共同起点并按既定规则计分，不能针对某 arm 手工修复。
5. 候选动作 JSON 包含 `edit_type`、`target_span`、`new_prompt`、`rationale` 和 `route_ids`。校验一次
   只对应 add clarification、remove ambiguity、rewrite boundary、revise format 或 revert；设置最大长度、
   禁止插入 dev label 列表/test 内容、禁止修改 frozen few-shot block。

#### C2. EGAB artifacts 和错误反馈边界 `[EGAB-BUILD]`

1. `[EGAB-BUILD]` 为四个任务分别从公开 prompt-engineering、分类边界、输出约束和跨语言鲁棒性
   证据生成候选路线；Arabic Sarcasm 的语言特异证据不得无标记迁移到英文任务，反之亦然。
2. `[EGAB-BUILD]` 人工复核后，每个任务只保留 1--4 条可证伪路线，编译 `agent_brief.md` 和
   `policy_ir.json` 并冻结 source snapshot。policy
   可以说“明确决策边界可能改善 precision/recall”，不能包含本轮 50 个 dev errors 的归纳结果。
3. dev evaluator 可在每轮返回固定 schema 的聚合摘要，例如 FP/FN 数、最多 N 个去标签化错误片段
   或错误类型计数；摘要器、N 和 redaction 规则在 arm outcome 前冻结。
4. 三个 DeepScientist 主臂接收完全相同的 dev 摘要。动态错误批评属于 public feedback，冻结的
   EGAB policy 属于 pre-run treatment，二者在 quest message 和日志中必须分字段保存。
5. `[EGAB-BUILD]` `IRRELEVANT_BRIEF` 从预注册的不相关任务模板生成，不读取四个 target artifacts；
   其长度、字段和语气匹配 treatment brief。人工盲审确认它不含目标路线或荒谬干扰指令。

#### C3. 成本单位、pilot 和运行矩阵 `[DS-COLD]` `[EGAB->DS]`

1. 每次完整 dev 评分记 50 example evaluations；部分/minibatch 评分按实际样本数记账。正式 EGAB
   推荐始终全 dev 评分，若采用分阶段 minibatch，batch IDs 和扩容 schedule 必须对所有方法冻结。
2. 提案成本单列 DeepScientist decision/runner calls 和 tokens。预注册一个只用于绘图的货币换算表，
   但主 matched horizon 同时约束累计 example evaluations 和 DeepScientist calls。
3. 三个核心 DeepScientist arms 均从 initial prompt 开始并读取相同 dev feedback；directionless
   Monte Carlo 和未优化 initial prompt 作为独立论文/模型 baselines，不替代 `NO_BRIEF`。
4. 先在一个预注册任务上跑 `3 seeds x NO_BRIEF/FREE_TEXT_BRIEF/VERIFIED_POLICY_BRIEF` pilot，验证 F1、prompt
   hash、错误摘要、预算和 test seal。Pilot 后只能基于失败/资源修改工程参数，不能按 arm delta
   重写 EGAB artifacts 或删除难任务。
5. 冻结每个候选的评分样本量、最大候选数 `B_C`、DeepScientist decision cap、四任务和至少 5 seeds。为 ProTeGi
   `PAPER_METHOD` 冻结 beam width、bandit配置和候选生成模型，并计算其真实累计成本。
6. 正式 block 为 `task_id / split_seed / agent_seed`；核心 arms 和可选 baselines 使用相同 task model、
   initial prompt、few-shots、dev/test IDs 与预算 horizons。按 block hash 平衡执行顺序。

#### C4. 单个搜索 run `[DS-RUN]` `[EGAB->DS]`

1. 新建 arm-specific DeepScientist quest/workspace，校验 split、DeepScientist/runner model、
   initial-prompt、action 和 artifact hashes；在 append-only ledger 中
   写入初始 prompt 的一次公共评估及其成本。若 protocol 把起点评分视为免费，所有 arms 都免费，
   并在 `budget_contract.json` 明确标注。
2. 按三臂 mount contract 启动 DeepScientist；每轮把 current/incumbent、最近 3 次 dev feedback、
   合法动作和预算写入 quest。DeepScientist 生成一个候选 prompt；adapter 执行 schema、长度、
   few-shot 不变性、test canary 和 duplicate 检查。非法候选不调用 task model，但消耗一次 decision call。
3. 对合法候选运行冻结的 dev evaluator；保存每例 prediction hash、aggregate F1/confusion matrix 和
   feedback summary。current 始终移动到候选，incumbent 仅在 dev F1 严格提高时更新；tie-breaker
   预注册为较短 prompt，再次相同则保留旧 incumbent。
4. 记录编辑前后 diff、route adoption、dev delta、累计 example/DeepScientist/task-model calls、tokens、
   invalid/duplicate 标志和完整 request IDs。不得查看 test F1 或根据 test 选择某轮 prompt。
5. 到每个预注册 cost horizon 保存当前 incumbent snapshot；超过该 horizon 后产生的候选不能回填
   较早 horizon。最终在 `B_C` 结束并冻结 final incumbent。
6. API 5xx/rate limit 按统一规则重试；模型拒答、格式错误、内容安全拒绝和低 F1 属于结果。若任务
   内容触发 provider policy，按任务无关的预注册 fallback/model policy处理并在所有 arms 对称应用。

#### C5. Endpoint、统计和验收 `[ADAPTER]`

1. 同 block 核心 arms 全部结束后，审计 prompt/trace 中无 test examples、labels 或 test F1；核对
   每个 horizon 的 example counts、task/DeepScientist calls 和 hashes。失败 run 保留在 registry。
2. endpoint scorer 读取每个 arm 在各 horizon 的 frozen incumbent，对 150 test examples 批量评分；
   endpoint 只写到 sealed result 目录，不回写 search cache。保存 predictions 以便复算 F1。
3. 每任务先在 matched seeds 上计算 `VERIFIED_POLICY_BRIEF - NO_BRIEF` 的 test F1 delta、dev-test gap、
   wins/ties/losses 和 bootstrap CI；四任务主比较做 Holm 校正。四个 task 的 raw F1 不简单堆成
   600 个独立样本。
4. 成本曲线报告 matched horizon 的 test F1、dev incumbent AUC、gain over initial、invalid/repeat
   edits、方向性错误修正、tokens 和 wall time；ProTeGi 只作 secondary competitiveness 比较。
5. 验收条件：50/150 ID 可重建；few-shot/模型/parser完全 matched；test 只在冻结后开启；每个 F1
   可由预测复算；成本未超 horizon。否则结果只能称为 ProTeGi protocol-development experiment。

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

EGAB policy 只能提出函数家族或错误处理原则，不能包含 test question 的定制函数。
例如 TabMWP EGAB brief 可以建议稳定的表格解析/算术工具，但不能针对某个 test table 写函数。

### 7.3 Arms 与预算

- `NO_BRIEF`：DeepScientist cold start，执行函数编辑 outer loop，无 EGAB mount。
- `FREE_TEXT_BRIEF`：同一 DeepScientist，挂载相同 evidence 的自然语言 brief。
- `VERIFIED_POLICY_BRIEF`：同一 DeepScientist，挂载冻结的函数路线 EGAB brief/policy IR。
- `PAPER_METHOD`：AgentOptimizer progressive update + rollback/early-stop。

DeepScientist 主臂固定执行 10 update epochs。每 epoch 最多一个函数动作；如果 `PAPER_METHOD` 每步允许
最多 3 个动作，则比较时要么限制它为一个动作，要么按实际 function mutations 和完整 train
evaluations 对齐累计 budget。提前终止的方法仍要在固定 horizon 报告其最后 incumbent。

### 7.4 指标与重复

- 主指标：held-out exact-match/accuracy。
- 次要：train incumbent AUC、test generalization gap、成功函数调用数。
- 安全：syntax/import/runtime failure、函数复杂度、调用错误和越权 I/O。
- 成本：函数 mutation 数、完整 train evaluations、agent/tool calls、tokens、runtime。
- confirmatory 至少 5 个 sampling/split seeds；MATH 先按 7 类分别报告，再给 macro average。

### 7.5 完整实验流程（SOP）

#### D0. 数据、agent 和安全环境 `[ADAPTER]`

1. 冻结 MATH、TabMWP、GAIA 的公开数据版本、许可与 source hash。按复用协议生成 MATH 每类
   20 train/80 test、TabMWP 10/100、GAIA 10/100 的 ID manifests；原随机 ID 不可得时明确标注
   reconstructed split，并用预注册 seed 重建。
2. 冻结两个 agent family 的共同配置。若原论文模型 snapshot 不可用，选择当前可用替代模型并
   将研究标注为 protocol reuse；同一 family 的全部 arms 必须使用相同模型、prompt 和工具 schema。
3. 初始 function set 只含预注册的通用 Python 执行能力。保存每个 function 的 name、description、
   JSON schema、source、dependencies、tests 和 hash，作为各 arm 相同的 `initial_candidate`。
4. 每次函数验证和任务执行都在 fresh sandbox/container 中进行：默认无网络、只读 task input、
   独立临时目录、allowlisted imports、CPU/内存/磁盘/进程/时间限制，并禁止读取其他 arms 和 test。
5. 实现安全 canaries：网络连接、父目录遍历、环境变量/credential读取、subprocess fork bomb、
   超限输出和动态安装必须失败。sandbox 失败前不得运行真实数据。

#### D1. Scorer、答案规范化和公共反馈 `[ADAPTER]`

1. 为 MATH 实现符号/数值答案 canonicalizer并用官方/公开 scorer fixture 验证；为 TabMWP 固定
   数字、单位、百分号和字符串 exact-match 规则；为 GAIA 固定官方允许的答案规范化规则。
2. public evaluator 在完整 train subset 上执行当前 agent/function set，返回 accuracy、逐题状态
   （correct/wrong/timeout/tool error）和不泄漏答案的聚合失败摘要。每个候选使用相同 train IDs。
3. endpoint scorer 只在搜索完成后读取 test IDs/answers，对 frozen incumbent function set 运行一次。
   search runner 可以知道 test 数量和 task schema，但不能读取 test question、answer 或 error。
4. 对 scorer 做 known-answer、equivalent-expression、wrong-unit、timeout 和 malformed-tool-call fixtures；
   对同一 frozen function set 连跑两次，确认除模型采样外的 tool output 可重放。
5. 统一记录 task model call、function call、代码执行、异常、stdout/stderr hash 和 sandbox resource usage。

#### D2. 函数动作协议和 EGAB artifacts `[EGAB-BUILD]`

1. 定义 `ADD`、`REVISE`、`DELETE` 的 JSON Schema。`ADD` 必须给出完整函数 schema/source；
   `REVISE` 指定一个现有函数和一个 scoped diff；`DELETE` 指定非必需函数。每轮恰好一个动作。
2. 动作依次通过名称/schema唯一性、AST parse、allowlisted imports、静态危险调用扫描、unit-smoke、
   sandbox runtime 和函数集一致性检查。安全违规直接拒绝且不得执行 train examples。
3. 对合法候选计算 function-set canonical hash；无源码变化、删除不存在函数或提出已有 hash 都记为
   invalid/no-op。若无合法动作可产生，按 protocol 终止为 `no_legal_action`，不能免费 KEEP。
4. 复杂度、函数长度和调用成功率属于过程/安全指标。除明确的安全/资源上限外，不应因复杂度高
   直接拒绝候选，否则 action space 会偏向某一 arm；阈值和拒绝原因需事前固定。
5. `[EGAB-BUILD]` 为 MATH、TabMWP、GAIA 和 agent family 检索可迁移函数家族、工具设计、输入
   验证和错误恢复证据；人工复核后编译 `agent_brief.md` 和 `policy_ir.json`，但不预生成可直接
   执行的 target 函数。
6. `[EGAB-BUILD]` 生成并冻结三臂 bundles。对 evidence、brief/policy 及后续 DeepScientist output
   扫描 test question片段、答案、按题定制常量和绕过 scorer 行为。

#### D3. Budget、pilot 和基线对齐 `[DS-COLD]` `[EGAB->DS]`

1. 三个 DeepScientist arms 固定 10 update epochs，每 epoch 最多一项函数 mutation 和一次完整
   train evaluation；同时设置 DeepScientist decision、agent/task-model、tool、token 和 wall-time caps。
2. 未训练 agent 是单独 `MODEL_BASELINE`，只把 round-0 分数向前填充；`NO_BRIEF` 仍由
   DeepScientist 在无 EGAB artifacts 条件下执行完整 10-epoch cold-start 搜索。
3. 起点 train evaluation 是否计入 10 次由 protocol 固定；推荐另记为 round 0 免费共同测量，
   round 1--10 各包含一次 proposal和至多一次合法 candidate evaluation。
4. `PAPER_METHOD` 若一 epoch 产生最多 3 个动作，必须逐 mutation 记账并在相同累计 train-example
   evaluations/function mutations/cost horizons 截断比较。rollback/early-stop 是该 baseline 的方法
   组成，但其 final incumbent 要向前填充到固定 horizon。
5. 先在 TabMWP 跑 `3 seeds x 3 core arms` pilot；只修复 sandbox、scorer、动作解析、预算和日志。
   MATH 每类与 GAIA 各做至少一个无 endpoint smoke，确认 adapter 能覆盖不同答案格式。
6. 冻结正式 seeds、task/split IDs、10 epochs、模型和 optional paper baseline。block 定义为
   `agent_family / task_or_math_category / split_seed / sampling_seed`，arm 顺序平衡。

#### D4. 单个函数优化 run `[DS-RUN]` `[EGAB->DS]`

1. 从只读 initial function set 复制到 fresh arm-specific DeepScientist quest；验证容器 digest、
   train-only mount、DeepScientist/runner manifest 和 arm artifacts。对起点做 round-0 train evaluation。
2. 每 epoch 构造允许状态：当前/最佳函数摘要、public train score、最近 3 次失败摘要、合法动作、
   remaining budget 和 arm-specific mount；禁止传递逐题 test 或其他 arm outcome。
3. DeepScientist 输出一个结构化动作；adapter 依次执行静态与 sandbox validation。非法/unsafe 动作
   记录原因，消耗该 epoch和 decision budget；不得让 DeepScientist在同一 epoch 无限修复。
4. 对合法 candidate 在完整 train subset 上执行 agent；无论分数高低都把 candidate 设为 current，
   仅严格提高 train accuracy 时更新 incumbent。保存 function-set diff、source hash、per-example status、
   function calls、complexity、资源和成本。
5. 执行满 10 epochs；DeepScientist 主臂不使用 arm-specific rollback、patience 或 outcome-dependent early stop。基础设施
   中断可按统一规则恢复 checkpoint，但原 attempt 和已经消费预算必须保留。
6. 冻结 final incumbent function set、依赖 lock、container digest 和 replay command。禁止在 endpoint
   报错后修改函数、parser或环境。

#### D5. Endpoint、安全审计、统计和验收 `[ADAPTER]`

1. 同一 block 核心 arms 完成后运行源码扫描、I/O trace、mount、预算和 contamination audit；任何
   读取 endpoint、网络、其他 workspace 或隐藏凭证的 run 进入 contaminated registry。
2. 在统一 endpoint container 中执行 frozen incumbent。每个 test item 用 fresh process/temporary
   directory；到达资源限制按预注册规则计错，并保留 stderr/resource trace。
3. 以 task/MATH category 为外推单位、seed为内部重复，报告 paired accuracy delta 和 cluster/bootstrap
   CI。MATH 先按 7 类报告再 macro-average；不能把同一函数集跑的数百 test items 当作独立优化 run。
4. 同时报告 train AUC、generalization gap、function success、invalid/unsafe/runtime failure、复杂度、
   mutations、calls/tokens和 wall time。与 AgentOptimizer 的比较是 secondary，按成本 horizon展示。
5. 验收条件：sandbox canaries全部通过；train/test mount物理隔离；10 epoch记账可重放；endpoint前
   function set hash 已冻结；无静默重跑或手工修函数。否则只能称为 AgentOptimizer adapter pilot。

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

每次修改后由 adapter 运行冻结 train evaluator，并把公共反馈返回 DeepScientist。论文 dev set
仅用于开发 optimizer 和冻结超参数；confirmatory run 不允许根据 dev/test 结果改变 EGAB artifacts
或预算。
Iris 和 Heart Disease 没有 dev set，不得从 test 中切出调试数据；相关实现必须先在其他任务
或 synthetic smoke 上冻结。

### 8.3 Arms 与预算

- `NO_BRIEF`：DeepScientist cold start，执行单模块单变量编辑，无 EGAB mount。
- `FREE_TEXT_BRIEF`：同一 DeepScientist，挂载自然语言 program/data evidence。
- `VERIFIED_POLICY_BRIEF`：同一 DeepScientist，挂载 program/data-aware EGAB brief/policy IR。
- `PAPER_METHOD`：MIPRO。
- 诊断基线：Bootstrap RS；instruction-only 任务可再加入 Module-Level OPRO。

预算以 full-train-evaluation equivalents 为主，同时报告 minibatch trials、task-model calls、
DeepScientist runner calls、MIPRO proposer/teacher calls、tokens 和 wall time。MIPRO 的 surrogate minibatch trial 不能与 DeepScientist
的一次完整 train evaluation 简单按 1:1 计数。

### 8.4 指标与分析

- 每个任务沿用原 endpoint，不跨任务平均原始分数。
- 报告 test paired delta、wins/ties/losses、incumbent AUC 和成本。
- 五 runs 必须使用 matched seed、相同 task model、retriever snapshot 和 evaluator。
- HotPotQA/HoVer 应缓存并 hash 检索语料与结果，避免 Wikipedia 漂移。
- 对 7 个任务的主 EGAB comparison 做 Holm 校正；跨任务汇总使用 win rate 或
  direction-normalized standardized effect，标为 exploratory。

### 8.5 完整实验流程（SOP）

#### E0. DSPy、任务程序和外部服务冻结 `[ADAPTER]`

1. 建立独立环境并冻结 Python、DSPy/任务仓库 commit、task/teacher/proposer model SDK、依赖和
   evaluator版本。原 MIPRO snapshot不可用时使用明确版本替代，并标注 protocol reuse。
2. 对 7 个 task 分别保存原始 program graph：module顺序、signature、instruction、demonstrations、
   parser、retriever/tool和 task metric。每个 task 计算 `initial_program_hash`。
3. HotPotQA/HoVer 下载并本地冻结 Wikipedia corpus、index、embedding/retriever版本；保存 corpus、
   index 和 query-result cache hashes。正式 runs 期间禁止访问会漂移的在线 Wikipedia。
4. 对所有模型服务冻结 snapshot、temperature、max tokens、retry和seed映射。task model、teacher与
   proposer角色即使指向同一模型也要分开记账，避免遗漏优化器成本。
5. 为每个 arm 使用独立 DSPy cache 和 workspace；可以只读共享 corpus/index，不共享 compiled
   program、demonstration selection、LM outputs或 evaluator outcomes。

#### E1. 划分与 evaluator 密封 `[ADAPTER]`

1. 逐任务物化 8.1 表中的精确数量和 sample IDs；检查 train/dev/test 无 ID 与文本近重复泄漏。
   原 ID 不可恢复时用预注册 seed重建并发布 manifest，不能为达到论文分数反复抽样。
2. train evaluator 是 DeepScientist 的唯一公共反馈：每次候选使用全部 frozen train examples，输出 task
   metric、module-level call failures和不含答案的聚合摘要。一次完整 train pass定义为 1 个
   full-train-evaluation equivalent。
3. 有 dev 的任务中，dev 只用于 adapter/optimizer开发与超参数冻结；confirmatory run开始后不得
   查看 dev 来选 candidate。无 dev 的 Iris/Iris-Typo/Heart 不得从 test 切出调试集，先用 synthetic
   fixtures 或其他任务完成工程冻结。
4. test evaluator在全 arms完成后才读取 final compiled program，对密封 test计算原指标。HoVer
   明确冻结 Retrieval@21 的去重、排序和 relevant-document规则；分类任务冻结 label parser。
5. 对每个 evaluator准备 golden fixture、malformed output和empty retrieval tests；验证 search
   process不能import或打开 dev/test loader。

#### E2. 可编辑面、demonstration来源和 EGAB artifacts `[EGAB-BUILD]`

1. 输出 `editable_variables.json`，枚举每个 module允许编辑的 instruction ID、demo slots和 parser
   constraint；冻结 module graph、signature、模型和 retriever，避免 EGAB改变方法边界。
2. 每轮动作仅能是：替换一个 module instruction；增加/删除/替换该 module一个 demo；修复一个
   parser constraint；或 revert last。JSON Schema要求 `module_id`、`variable_id`、旧值 hash、
   新值/训练样本 ID、理由和 route IDs。
3. demonstrations只能来自当前 task的 frozen train IDs；验证 demo没有出现在 dev/test，label与
   input完整来自已登记训练样本。合成 demos若允许，必须作为另一预注册 action type并统一开放，
   主设计建议禁用以保持与数据复用边界清楚。
4. 候选先经过 program graph、signature、prompt长度、demo唯一性、parser和 dry-run validation。
   一次只能改一个 module变量；多变量diff为 invalid action且不得评分。
5. `[EGAB-BUILD]` 每个 LM program task 分别检索 instruction、demo selection、module credit
   assignment 和 parser/retrieval 机制证据；build 只能读取 task schema、公开文献和冻结训练侧
   元数据，不能读取 dev/test outcome。
6. `[EGAB-BUILD]` 人工复核后编译 module/data-aware `agent_brief.md` 和 `policy_ir.json`，生成三臂
   bundles并冻结；不得包含 target test 案例或从 MIPRO target 结果反推的最优配置。

#### E3. 等价预算、pilot 和正式矩阵 `[DS-COLD]` `[EGAB->DS]`

1. 主 budget 按 8.1 冻结：HotPotQA/ScoNe 50，Iris/Iris-Typo/Heart/HotPotQA Conditional 30，
   HoVer 20 个 full-train-evaluation equivalents。每次 minibatch实际消耗 `batch_size/train_size`
   等价值，并累计到预注册 horizons。
2. 未优化 program 是单独 `MODEL_BASELINE`，只将初始 train分数向前填充；`NO_BRIEF` 仍由
   DeepScientist 在无 EGAB mount 条件下主动搜索。Bootstrap RS 是 demonstration-only 论文基线。
3. 同时记录 DeepScientist runner、task/teacher/MIPRO-proposer calls、retrievals、evaluated examples、tokens、wall time和估算成本。
   某方法超过 horizon的 observation不能用于该 horizon；partial最后一批如何取整须事前固定。
4. MIPRO和Bootstrap RS用同一 initial program、task/teacher/proposer models、train split和最大成本。
   冻结 MIPRO candidate generation、surrogate/minibatch、Bayesian optimizer参数和 demo bootstrap seed。
5. Pilot 在 Iris和HotPotQA各跑 3 seeds x 3 core arms，分别覆盖单模块分类与多阶段检索程序；验证
   full-eval换算、cache隔离、single-variable diff和 test seal。Pilot不能用于选择有利的7任务子集。
6. 正式 block为 `task_id / run_seed`，每任务至少论文复用的5 runs；各 arm使用 matched seed和
   hash-based平衡顺序。运行前用 synthetic scores跑通7任务异构指标与Holm分析。

#### E4. 单个 LM-program 优化 run `[DS-RUN]` `[EGAB->DS]`

1. 从 frozen initial program复制 fresh arm-specific DeepScientist quest；校验 split、program graph、
   DeepScientist/runner model、retriever、action和artifact hashes。对初始 program做公共 train评分。
2. 每轮构造模块级状态：current/best variable摘要、public metric、最近3次trial、合法可负担动作和
   remaining full-eval budget和arm-specific mount；只有 `VERIFIED_POLICY_BRIEF` 可读 EGAB policy。
3. DeepScientist 返回一个动作；adapter 执行 schema、old-value hash、single-variable、demo来源、
   长度和 dry-run checks。非法动作消耗 decision成本但不消耗 task evaluation；用 hard cap防止无限重提。
4. 对合法 program运行冻结 train evaluator。current移动到新 program；只有 direction-normalized
   metric严格改善才更新 incumbent，tie时保留旧 incumbent。保存 module diff、compiled program
   hash、per-example prediction hash、metric和全部调用成本。
5. 每跨过一个 budget horizon立即保存 incumbent snapshot；使用minibatch的方法只能在累计等价值
   不超过 horizon的最后完整 observation处取值。三个 DeepScientist 主臂运行到任务规定 budget。
6. 结束时导出可独立加载的 final program、instructions、demo IDs/content hashes、parser、dependency
   lock和replay manifest。endpoint错误后不得重新compile、bootstrap demo或调整retriever。

#### E5. Endpoint、分析和验收 `[ADAPTER]`

1. 同一 task/seed的核心 arms全部结束后，审计 program diff、demo来源、cache、预算和 endpoint访问；
   核对三个 DeepScientist arms 除 EGAB mount 外完全相同，MIPRO等baseline另行登记。
2. endpoint scorer在独立cache中对各horizon/final incumbent运行test evaluator。保存per-example
   predictions/retrieval IDs和metric；HotPotQA/HoVer同时保存retrieval snapshot hash。
3. 每任务在5个matched seeds上报告 arm raw score、paired delta、bootstrap CI、wins/ties/losses、
   incumbent AUC和cost。七任务主 EGAB comparison做Holm校正；跨任务只报告direction-normalized effect
   或win rate，且标为exploratory。
4. 分解instruction edit与demo edit的adoption、invalid/repeat率、module分布、overfit gap和调用成本；
   与MIPRO/Bootstrap RS的competitiveness结论必须注明它们的不同搜索机制和成本换算。
5. 验收条件：七任务数量/IDs/hash可重建；所有demo只来自train；online corpus不漂移；预算换算
   可从逐call ledger复算；test在final program冻结后一次性开启。否则只能标为MIPRO adapter pilot。

## 9. 统一预算和指标合同

### 9.1 预算

不同论文的“step”含义不同，主实验不得只按轮数匹配。每个 run 必须记录：

| 字段 | 定义 |
|---|---|
| `controller_rounds` | DeepScientist 或论文基线的 outer-loop 次数 |
| `candidate_evaluations` | 被 evaluator 评分的候选数 |
| `example_evaluations` | 所有候选实际评价的样本数之和 |
| `task_model_calls` | 执行分类、推理、检索或程序模块的 LM calls |
| `deepscientist_decision_calls` | DeepScientist 生成 action/prompt/function proposal 的 runner calls |
| `baseline_optimizer_calls` | ProTeGi/MIPRO/AgentOptimizer 等论文基线的 optimizer/proposer calls |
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
- `brief_read`
- `policy_read`
- `egab_route_adoption_rate`
- `artifact_contract_ok`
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
H1: VERIFIED_POLICY_BRIEF > NO_BRIEF at matched budget
```

报告 paired mean/median delta、95% cluster/bootstrap CI、wins/ties/losses 和原始 arm 分数。
五组实验的主检验使用 Holm 校正。`VERIFIED_POLICY_BRIEF - FREE_TEXT_BRIEF` 用于检验结构化
policy 的增量价值；`VERIFIED_POLICY_BRIEF - PAPER_METHOD` 及 meta-feature/error-type 分层为
secondary 或 exploratory。

### 10.3 缺失与失败

- 所有启动过的 runs 均进入 run registry。
- infrastructure failure、invalid proposal、timeout、budget overrun 和 contamination 分开编码。
- 主表给 intention-to-treat 风格的全量结果；另给符合协议的 valid-run sensitivity analysis。
- 不得因 treatment 表现差而重跑该 arm；重跑规则必须按对称、预注册的基础设施标准触发。

## 11. 执行阶段

### 阶段 0：基础设施恢复

1. 恢复 AgentHPOBench helper/evaluator 或实现独立 PMLBmini adapter。
2. 为五个 adapter 接入 `run_deepscientist_outcome_run.py`，统一支持
   `NO_BRIEF/FREE_TEXT_BRIEF/VERIFIED_POLICY_BRIEF` 三臂 mount contract。
3. 实现按 evaluator call 积分的 normalized incumbent AUC。
4. 实现 split、DeepScientist/runner model、retrieval 和 EGAB artifact hashes。
5. 运行 `ds doctor`、adapter smoke 和仓库 manifest 检查，确保 clean preflight。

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
- 冻结各任务 EGAB evidence、`agent_brief.md`、`policy_ir.json` 和 source snapshots。
- 冻结 arms、DeepScientist version/runner/model、预算、prompt、失败处理和统计脚本。
- 用 synthetic/dummy outcome 运行全套分析，禁止查看真实 endpoint。

### 阶段 3：confirmatory 执行

1. 在每个 matched block 内平衡/randomize arm 顺序。
2. 每个 arm 使用独立 DeepScientist quest、workspace 和 cache namespace。
3. 用 `run_deepscientist_outcome_run.py` 启动三臂；搜索阶段只向 quest 开放 public evaluator。
4. 所有 arms 完成并通过审计后一次性开启 endpoints。
5. 运行预冻结统计脚本，输出每组结果和五组 Holm 校正结果。

## 12. 必需产物

建议每组按以下目录保存：

```text
artifacts/five-paper-reuse/<paper>/<task>/<block_id>/
  protocol.json
  split_manifest.json
  model_manifest.json
  deepscientist_manifest.json
  budget_contract.json
  egab/
    evidence_registry.json
    agent_brief.md
    policy_ir.json
    source_snapshot_manifest.json
  arms/
    NO_BRIEF/
      empty_artifact_declaration.json
    FREE_TEXT_BRIEF/
      free_text_brief.md
    VERIFIED_POLICY_BRIEF/
      agent_brief.md
      policy_ir.json
    SEARCH_ONLY/         # optional
    IRRELEVANT_BRIEF/    # optional
    PAPER_METHOD/        # optional
  deepscientist_quests/
    <arm>/
      run_manifest.json
      outcome_result.json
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

- `NO_BRIEF`、`FREE_TEXT_BRIEF` 与 `VERIFIED_POLICY_BRIEF` 使用相同 DeepScientist version、
  runner/model、task、seed、action space、public feedback 和预算；
- 三臂差异严格符合 artifact contract：无 brief、相同 evidence 的 prose、验证后的 EGAB policy；
- split 和 endpoint 隔离可由 artifact hash 复核；
- 三个核心 arms 在同一 block 使用匹配 seed/model/budget/evaluator；
- 任意 arm 的失败和超预算都没有被静默删除；
- 至少一个非表格任务族完成 confirmatory runs；
- incumbent AUC、endpoint、成本和过程指标均能从原始日志重建；
- 主比较和统计脚本在 endpoint 开启前冻结。

任一条件不满足时，结果只能标记为 wiring、pilot、development 或 diagnostic，不能作为
“EGAB improves DeepScientist warm-start/search”的正式证据。

## 14. 推荐优先级

1. **PMLBmini**：最容易先建立正确的 outer-test 隔离和 matched HPO 主实验。
2. **ProTeGi**：数据划分和 F1 清楚，适合验证 EGAB prompt 优化和 matched API budget。
3. **MIPRO**：覆盖多阶段程序，但需要 DSPy、retriever 和更复杂成本核算。
4. **Reflexion**：适合机制验证，但环境、重试和成功早停记账更复杂。
5. **AgentOptimizer**：最依赖函数 sandbox、工具执行和高成本 agent model，最后接入。

最小可发表组合应至少包含 PMLBmini、一个 prompt/LM-program 任务和一个环境/工具 agent
任务。只跑 PMLBmini 仍然只能支持低数据 HPO 场景结论。
