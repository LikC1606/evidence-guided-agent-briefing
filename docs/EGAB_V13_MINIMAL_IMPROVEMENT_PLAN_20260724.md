# EGAB V13 简化改进方案：参考类预测先验

日期：2026-07-24

## 1. 改进目标

EGAB 只做一件事：在科研智能体第一次接触任务时，从外部资料中构造一个冻结的贝叶斯任务先验，并直接提供给 AutoResearch 或 DeepScientist。

必须保持：

- 假设和程序空间开放，不设置有限候选集合；
- EGAB 不重排 Native 候选；
- 不在线更新先验；
- 不替代科研智能体做优化；
- 所有先验都能追溯到本地资料库中的来源。

本轮不再增加多智能体投票、候选控制器、动态 prior、复杂 action bridge 或更多 fallback 规则。

## 2. 当前 V12 为什么需要替换

V12 给出 latent factor 概率后，要求 LLM 自己完成：

`任务状态概率 -> 无限行动空间中的期望效用 -> 一个实现方案`

这一步无法可靠审计。SATLIB 和 Robertson 已经显示，LLM 容易把“状态更可能”误读成“相关机制收益更高”，从而选择低风险路线并压制 Native 的高收益探索。

V12 的第二个问题是概率来源不够像真正的贝叶斯先验。单篇相似论文只能说明某种机制存在，不能可靠估计它在新任务中被激活的概率。当前 generalized-Bayes directional support 因此容易产生缺少参考类基础的数值。

只修改提示词或加入 Native fallback 能减少损失，但不能解决这两个科学问题，也不能增强论文的理论主张。

## 3. 选择的方案

### 3.1 Reference-Class Predictive Prior

对每个 latent factor，EGAB 从相邻论文、仓库实验或历史任务中抽取独立的参考实例：

`D_E = {(c_j, z_j, source_j)}`

其中：

- `c_j` 是任务开始前可见的条件，例如数据生成方式、测量设置、领域和输入结构；
- `z_j` 表示资料中某个机制是否出现；
- `source_j` 是原文证据和定位；
- 目标任务只有公开的 `c_*`，没有标签、验证结果或 hidden 信息。

`z_j=true` 和 `z_j=false` 都必须由来源明确支持。论文没有提及某机制时只能记为 unknown，不能当作 false；重复数据集、同一实验的多篇论文或互相引用的复述只能算一个独立实例。

最小实现使用 Beta-Binomial：

`theta_k ~ Beta(1, 1)`

`P(z_* = 1 | c_*, D_E) = (n_true + 1) / (n_matched + 2)`

只统计满足预先冻结参考类规则的独立实例，同时报告 posterior mean、credible interval 和 leave-one-source-out 结果。不进行不透明的 LLM 概率手调。如果匹配实例不足、来源不独立、移除一个来源就改变方向或结论冲突严重，系统输出 abstain，而不是勉强生成非中性概率。

以后可以扩展到分层模型，但首版不需要。

### 3.2 先验描述预测，不描述算法

每个 factor 只保留：

```json
{
  "factor": "目标任务存在局部时间依赖",
  "probability": 0.75,
  "credible_interval": [0.48, 0.94],
  "reference_count": 10,
  "observable_if_true": "短时滞残差相关为正，随机切分可能高估泛化",
  "observable_if_false": "时间顺序特征不应稳定改善留出性能",
  "scope": "相同测量协议与采样频率的任务",
  "sources": ["S001:...", "S004:..."],
  "limitations": "参考实例未覆盖明显类别缺失"
}
```

不能包含：

- 推荐算法名称；
- 候选路线列表；
- “优先选择 X”一类 policy；
- Native 提出的候选；
- 根据 public/hidden 结果写入的事后信息。

这样，资料改变的是智能体对任务现象的预测，而不是直接替智能体选择方向。

### 3.3 直接、轻量地提供给科研智能体

任务开始时只挂载一个不超过 2--4 KB 的 `predictive_prior.json`，以及每个 factor 最多一个必要原文片段。完整论文和仓库保留在本地证据库中，仅在智能体主动查询时读取。Evidence Only、Uniform、Literature 和 Permuted 必须共享完全相同的资料访问面；它们只在 factor 表达和概率赋值上不同。

Agent prompt 缩减为五条：

1. 这是关于任务状态的冻结概率，不是算法建议。
2. 只有当 factor 产生可证伪预测时才使用它。
3. 可以接受、修改或拒绝先验。
4. 从完整开放空间自由提出一个假设，不枚举或接收 EGAB 候选。
5. 记录使用了哪个预测，以及什么观察会否定该预测。

删除 V12 中“对完整 factor distribution 计算行动期望效用”“与 Native default 对比”等长指令。Native hypothesis 不挂载到 Literature arm。

### 3.4 保留探索能力

先验不能硬约束输出。系统不要求 hypothesis 必须使用先验，也不因拒绝先验判 invalid。

为了观察先验是否造成收缩，只记录而不控制：

- 首轮机制类别；
- 与 Native 路线的语义距离；
- 不同调用之间的路线多样性；
- prior used / modified / rejected；
- 是否给出了 factor 的反证条件。

不采用固定的 exploration quota，也不强制 Native/Prior 双候选。这些做法会重新形成候选控制系统。

## 4. 理论支撑

令 `H` 为任意开放或无限假设空间，`Z` 为任务状态，`p*` 为真实任务状态分布，`p0` 为 Native 隐含先验，`pE` 为资料构造的参考类先验。

对任意 belief `p`，理想 Bayes action 为：

`h*(p) = argmax_{h in H} E_p[U(h, Z)]`

定义该 belief 在真实任务上的决策遗憾：

`R(p; p*) = max_h E_{p*}[U(h,Z)] - E_{p*}[U(h*(p),Z)]`

如果科研智能体对两个 belief 的近似决策误差分别不超过 `epsilon_0` 和 `epsilon_E`，先验上下文成本为 `c_E`，则资料先验的净增益下界为：

`Gain >= R(p0;p*) - R(pE;p*) - epsilon_0 - epsilon_E - c_E`

这个命题不要求 `H` 是有限候选集。它说明只有当资料降低了 decision-weighted regret，且降低量超过智能体近似误差和上下文成本时，EGAB 才应产生正效果。

对二元 factor，可以得到更直观的阈值推论：当 Literature prior 与真实概率位于正确行动阈值同一侧，而 Native prior 位于另一侧，并且决策 margin 大于误差与成本时，首轮收益应为正。实验应验证这个“跨越正确决策阈值”的条件，而不是只验证概率发生了变化。

## 5. 简化后的 admission

一个任务进入 efficacy 实验只需满足五项：

1. **真实参考类**：至少 5 个独立、可追溯且显式标注 true/false 的相邻实例；
2. **非中性**：Beta 后验均值与 `0.5` 至少相差 `0.1`；
3. **预测可分**：factor 真/假产生方向不同的可观察预测；
4. **可验证**：该预测能够在既定轮数和公开预算内影响实验设计；
5. **有 headroom**：Native 不在第一轮直接达到 evaluator ceiling。

另外要求概率方向通过 leave-one-source-out 检查；任意一个来源被移除后方向翻转时必须 abstain。

Native 第一假设不再决定 factor 是否合格，避免用一次随机 Native 输出筛选任务。Native 是否已经知道该机制改为实验中的解释变量和 predicted-null 分层。

禁止使用：单篇论文直接给高概率、手工设定概率、任务结果反推 probability、看到 treatment 后修改 reference class。

## 6. 实验设计

### 6.1 先做 0-to-1 机制实验

- 任务：2 个全新、未用于调试的快速任务；
- 每次 evaluator 小于 3 分钟；
- Agent：先 AutoResearch；
- Arms：Native、Evidence Only、Uniform Prior、Literature Prior；
- Permuted Prior：仅当至少有两个 factor 时加入；
- 调用：每 arm 3 个独立模型调用；
- 轮数：3 轮；
- 第 1 轮无 public feedback，后两轮所有 arm 接收完全相同形式的 public feedback；
- hidden evaluator 只在所有 artifact 冻结后由 owner 运行。

Primary metric：

- 配对的首轮 hidden normalized improvement；这是任务起始先验最直接的效应。

Secondary metrics：

- 3 轮 best-so-far AUC；
- 最终 endpoint；
- rounds/time/tokens to target；
- invalid rate；
- 路线多样性和 prior-use trace。

### 6.2 四个主要比较

| 比较 | 回答的问题 |
|---|---|
| Literature - Native | 整个资料先验系统是否有效 |
| Evidence - Native | 原始资料是否已经足够 |
| Literature - Uniform | 非中性贝叶斯概率是否有额外价值 |
| Literature - Permuted | 概率与 factor 的正确匹配是否重要 |

Fallback 后的最终分数不能作为 primary metric。必须同时报告原始 candidate 分数和 fallback 分数，否则负迁移会被工程保护掩盖。

### 6.3 0-to-1 通过标准

两个任务都必须满足：

- Literature 首轮均值同时高于 Native 和 Uniform；
- 对 Native、Uniform 均至少 2/3 配对获胜；
- Literature 的 3 轮 AUC 不低于 Native；
- 结果不是由 invalid、超时或单个极端 route hit 造成；
- 资料中的预测在 agent trace 与最终方案之间存在可审计联系。

未通过时不扩大实验。

### 6.4 论文级确认

只有 pilot 通过后再做：

- 3 个任务，至少两个领域；
- AutoResearch 与 DeepScientist；
- 每 arm 至少 6 个独立调用；
- 固定 3 轮和完整 controls；
- 预注册任务、来源、prior、模型、预算、metric 和停止规则；
- 主结论使用跨任务配对效应与 bootstrap CI，不要求每个任务都显著；
- 至少 2/3 任务方向为正，且 Literature 对 Native 与 Uniform 的总体 CI 不跨 0，才支持主张。

## 7. 结果诊断规则

| 观察结果 | 结论 |
|---|---|
| Evidence > Native，Literature 不 > Evidence/Uniform | 检索资料有用，贝叶斯概率编译无效 |
| Literature > Uniform，但 Literature < Native | 概率分配有信息，但上下文成本或 agent 决策近似抵消收益 |
| Literature > Native，但 Literature 不 > Uniform | factor 语义有用，不能证明概率有用 |
| Literature > Native、Uniform、Permuted | 支持完整贝叶斯先验主张 |
| Literature 降低路线多样性且 endpoint 下降 | 先验锚定和探索收缩 |
| fallback 避免损失但 raw candidate 变差 | 只有工程保护效果，不是先验效果 |

## 8. 实现范围

保留现有模块：

- 资料下载、解析、本地存储和哈希；
- arm 隔离；
- AutoResearch/DeepScientist runner；
- public/hidden evaluator 隔离；
- token、时间、invalid 和 provenance 记录。

替换或简化：

1. 用 `reference_class_cases.json` 和 `predictive_prior.json` 替换手工 directional-support probability；
2. 用 predictive separation 替换 `factor_decision_bridge` 和 action-separation admission；
3. 将 proposal prompt 缩减为五条核心规则；
4. 删除 treatment 中的 Native-default contrast；
5. 报告 raw candidate 与 fallback 两套结果；
6. 冻结 V13 后停止继续修改协议，先完成两个新任务的 pilot。

## 9. 明确不做的内容

- 不做动态/在线 Bayes；
- 不做候选集合或候选 reranking；
- 不要求 EGAB 选择具体算法；
- 不继续在 SATLIB、Gas Drift、FD003 或 Glass 上调参；
- 不用更多 prompt 规则掩盖先验质量问题；
- 不把稳定性、fallback 或审计成功写成 endpoint efficacy。

## 10. 最终判断

这个方案比 V12 更适合论文，原因不是它更复杂，而是它让“Bayesian prior”成为一个真实、可估计、可证伪的研究对象：

- 概率来自明确参考类，而不是单篇资料的主观方向分；
- prior 预测任务现象，而不是限制算法路线；
- 理论适用于无限假设空间；
- Literature/Uniform/Permuted controls 能直接检验概率价值；
- 失败时能够区分资料无信息、概率无价值、agent 不会使用和上下文成本过高。

若这一版在两个预注册的新任务上仍不能同时胜 Native 与 Uniform，应停止“贝叶斯先验提升科研智能体”的主张，转向更窄的资料检索、审计或负迁移边界论文，而不是继续修改系统。
