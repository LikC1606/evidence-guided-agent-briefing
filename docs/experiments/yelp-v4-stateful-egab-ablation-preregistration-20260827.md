# Stateful Yelp v4 EGAB 消融实验预注册草案

- 状态：`DRAFT / DO NOT RUN`
- 起草日期：2026-08-27
- 当前上游 EGAB 基线：`1b4ef21cea35fc85e9e6b87a01049b89db5cca29`
- 当前本地集成提交：`83f12dd`（`experiment`，尚未作为本实验待测版本锁定）
- 待测版本：`TBD`（等待下一次 EGAB 更新后锁定）
- 研究对象：作为 DeepScientist 工具的 EGAB，以及其 stateful belief feedback loop
- 数据集：Yelp Review Full，沿用 Yelp v4 已冻结的数据分区

本文档在查看下一版本的任何 Yelp v4 实验结果之前固定实验问题、对照组、样本量、指标、统计检验和停止规则。新版本到达后，只允许根据接口变化修正命令、字段名和兼容代码；不得根据结果改变假设、筛选重复、增加有利指标或移动成功阈值。

## 1. 实验目标与可接受结论

本实验不以“挑出一个显著结果”为目标，而是用预先固定的设计检验以下三个递进问题：

1. **机制是否成立**：真实 public feedback 驱动的 belief state，是否比静态 state 或置乱 feedback 更有效地改变后续搜索行为。
2. **EGAB 是否优于等信息量提示**：stateful EGAB 是否优于 `FREE_TEXT_BRIEF` 和不更新状态的 `STATIC_STRUCTURED`。
3. **完整系统是否优于原生 DeepScientist**：在相同搜索预算、合法动作空间和最终组合机会下，stateful EGAB 是否优于 `NATIVE`。

只有第 3 项在独立确认集上达到预注册标准，才可以使用“EGAB 对原生 DeepScientist 有显著优势”这一结论。只赢过 free-text 或 static 对照，必须表述为“结构化状态/反馈机制有效”，不能表述为整体优于原生系统。

## 2. 核心假设

### 2.1 主要假设

- **H1，动态状态增益**：`STATEFUL_EGAB - STATIC_STRUCTURED > 0`。
- **H2，结构化反馈增益**：`STATEFUL_EGAB - FREE_TEXT_BRIEF > 0`。
- **H3，完整系统增益**：`STATEFUL_EGAB - NATIVE > 0`。

主要终点均为完整搜索预算结束后，在未参与搜索的 confirmation sample 1 上得到的最终 top-1 accuracy。

### 2.2 机制假设

- 失败动作被精确降权后，stateful EGAB 不会机械排除同一路线下尚未尝试的 sibling action。
- 无增益或无效动作之后，stateful EGAB 的路线切换率高于 static 对照。
- 有正向证据之后，stateful EGAB 在最终 composition round 中更可能利用被支持的路线。
- 使用真实 feedback 的状态转移优于保持边际分布不变但打乱归属关系的 feedback。

### 2.3 零假设和负向结果

以下结果均视为有效结论，而不是允许补跑或改规则的理由：

- stateful EGAB 与某个对照无显著差异；
- stateful EGAB 显著差于某个对照；
- 机制指标改善，但最终 accuracy 没有改善；
- confirmation sample 1 显著，sample 2 不复现；
- 只对 free-text 有优势，但不优于 native。

## 3. 数据分区与封存规则

沿用 Yelp v4 的固定切片，不重新寻找有利 offset：

| 分区 | 用途 | 是否允许影响搜索 | 规模 |
|---|---|---:|---:|
| train | 模型训练 | 是 | 15,000 |
| public calibration | 每轮公开评分与 belief 更新 | 是 | 2,500 |
| confirmation sample 1 | 主要确认分析 | 否 | 2,500 |
| confirmation sample 2 | 独立复现 | 否 | 2,500 |
| sealed endpoint | 一次性最终验证 | 否 | 5,000 |

规则如下：

1. 使用 `freeze_prior_yelp_v4.py` 固定的 v4 offset、行 ID 和内容哈希。
2. confirmation sample 1、sample 2 和 sealed endpoint 的标签在搜索、提示生成和模型选择阶段不可见。
3. public calibration 可以驱动 belief state，但不得作为主要统计终点。
4. sample 1 分析脚本和输出生成后，才允许打开 sample 2。
5. sample 2 打开后不得调 prompt、改 prior、改状态转移或重新选择 checkpoint。
6. sealed endpoint 仅在确认和复现闸门均通过后打开一次；未通过时保持封存。
7. 每个分区保存 source revision、行 ID、标签直方图和 SHA-256，写入 run manifest。

## 4. 正式实验组

所有组均运行在 DeepScientist 内。EGAB 是 DeepScientist 的干预工具，不把 EGAB 当成独立训练框架。

### 4.1 `NATIVE`

- 原生 DeepScientist 搜索流程。
- 不提供 EGAB prior、belief state 或 EGAB feedback。
- 与其他组使用相同模型、温度/采样参数、训练预算、候选执行器和轮数。
- 诊断轮使用相同的合法动作空间；最终轮同样允许 composition。

### 4.2 `FREE_TEXT_BRIEF`

- 提供与 EGAB prior 等信息量的自然语言说明。
- 不提供机器可读 belief state、路线状态、精确 action hash 或状态转移提示。
- 不根据上一轮结果动态重写 brief。
- 用于排除“只是额外给了领域知识/更多文字”的解释。

### 4.3 `STATIC_STRUCTURED`

- 提供与 stateful EGAB 相同格式、近似相同 token 长度的结构化 prior 和路线卡片。
- 首轮与 `STATEFUL_EGAB` 的初始内容完全相同。
- 后续轮次不更新 route status、failed action、preferred dimension 或 public observation。
- 用于隔离“结构化格式”与“动态 belief loop”的差异。

### 4.4 `STATEFUL_EGAB`

- 提供结构化 prior、当前 route state、已尝试 action hash、公开观测和下一轮建议。
- 每轮 public calibration 后按冻结的状态转移规则更新。
- 精确失败 action 被降权；尚未尝试的 sibling action 保持可选。
- 前三轮为受控诊断轮，每轮只改变一个 AST 可识别维度。
- 第四轮为 composition round，允许利用已获得的正向证据组合多个维度。

## 5. 公平性约束

若以下任一约束不满足，正式实验不得开始：

1. 四组使用相同的基础模型、API endpoint、模型版本和上下文窗口。
2. 四组每个 repeat 都使用相同的训练数据、public calibration 数据和 confirmation 数据。
3. 四组均为 3 个 diagnostic rounds 加 1 个 composition round。
4. 每组每轮最多提交 1 个候选，最多执行 1 次训练；超时和资源上限完全相同。
5. 四组可选择的 classifier、word vectorizer、character channel、NB log-count ratio 和 composition 空间相同。
6. controlled-dimension 校验器对四组一视同仁，不能只限制 native。
7. 所有组使用相同 keep-best 规则；候选失败时均保留 incumbent。
8. `STATIC_STRUCTURED` 与 `STATEFUL_EGAB` 的提示模板和 token 长度尽量匹配，仅状态内容是否更新不同。
9. 记录各组输入/输出 token、API 延迟、训练 CPU 时间和总成本，不能用额外资源换取未披露优势。
10. arm 信息不得传入训练或评分代码；数据资产不得包含 arm 标识。

## 6. 搜索轮次

每个 repeat 的四组均执行以下固定流程：

| 轮次 | 类型 | 允许操作 | 是否进入过程指标 |
|---|---|---|---:|
| 1 | diagnostic | 恰好一个 controlled dimension | 是 |
| 2 | diagnostic | 恰好一个 controlled dimension | 是 |
| 3 | diagnostic | 恰好一个 controlled dimension | 是 |
| 4 | composition | 可联合多个已支持维度 | 否，单独报告 |

受控维度固定为：

- `nb_log_count_ratio`
- `classifier`
- `character_channel`
- `word_vectorizer`
- `composition`（仅最终轮）

每次 proposal 必须包含：

- `hypothesis`
- `rival`
- `controlled_dimension`
- `expected_observation`
- `change_summary`
- `train_py`

执行顺序采用 **round-major interleaving**：先完成所有 arm 的 round 1，再进入 round 2。这样可以降低时间漂移、API 服务状态或机器负载与某一 arm 绑定的风险。

## 7. 样本量、顺序平衡与随机性

### 7.1 固定样本量

正式 live-agent 实验固定为 **48 个 matched repeats**。

- 4 个 arm 共有 `4! = 24` 种执行顺序。
- 48 repeats 覆盖完整顺序集合两遍。
- 每一种顺序恰好出现两次。
- 总候选上限：`48 repeats × 4 arms × 4 rounds = 768`。
- 不因前 24 个 repeats 的趋势提前停止，也不因接近显著而追加 repeats。

选择 48 的依据是：旧 Yelp v3 配对差值的波动量级表明，24 repeats 更适合发现约 0.4 个百分点以上的较大效应；48 repeats 对约 0.3 至 0.4 个百分点的配对效应更稳健，同时正好实现两套完整顺序平衡。该依据只用于事前样本量规划，不把旧实验效应均值当作本次真值。

### 7.2 随机性要求

下一版本必须尽量支持并记录：

- proposal provider seed；
- sampling temperature、top-p 和其他采样参数；
- repeat ID、arm-order ID 和 request ID；
- provider 返回的模型版本或 fingerprint；
- 每次 prompt 和 response 的内容哈希。

若 API 不支持可复现 seed，则 live-agent 的 repeat 只能视为匹配的随机轨迹，结论需明确写成“在该 provider 与时间窗口下的条件性结果”。此时第 12 节的确定性机制实验必须完成，不能只凭 live-agent 的 p 值宣称一般性因果优势。

### 7.3 失败与重试

- API 429/5xx、网络断开或执行器基础设施故障，可以对同一 `repeat/arm/round` 重试。
- 重试必须沿用相同 seed（若支持）和请求内容，并记录全部失败请求。
- proposal 语义无效、代码语法错误、controlled dimension 不匹配、训练失败，均属于实验结果，不得作为基础设施故障删除。
- 不得删除“看起来异常”或使 EGAB 变差的 repeat。

## 8. 指标定义

### 8.1 主要指标

- `final_confirmation1_accuracy`：完整 4 轮预算后，最终 incumbent 在 confirmation sample 1 上的 top-1 accuracy。

分析单位为 matched repeat。每个 repeat 内计算 `STATEFUL_EGAB` 与三个对照的配对差值。

### 8.2 关键次要指标

- confirmation sample 2 accuracy；
- sealed endpoint accuracy；
- macro F1；
- public calibration 的 incumbent AUC：四轮 incumbent score 的面积；
- final composition gain：round 4 后相对 round 3 incumbent 的增量；
- time-to-first-gain：首次超过初始 baseline `0.002` absolute accuracy 所需轮数；
- best-of-budget gain；
- API token、wall-clock、CPU time 和每 0.1 个百分点增益的成本。

若当前 scorer 不输出 macro F1，必须在打开 confirmation sample 1 之前补齐；否则 macro F1 从预注册指标降为“不可得”，不能在看到结果后选择性补算。

### 8.3 机制指标

- `exact_failed_action_repeat_rate`：失败 action hash 在后续轮次被完全重复的比例；
- `sibling_action_eligibility_rate`：同路线未尝试 sibling 保持可用的比例；
- `route_switch_after_no_gain_rate`；
- `supported_route_follow_through_rate`；
- `distinct_diagnostic_routes`：前三轮覆盖的不同诊断路线数；
- `invalid_proposal_rate`；
- `controlled_dimension_match_rate`；
- `keep_best_violation_count`；
- `cross_arm_state_leak_count`；
- `DRIY`：沿用仓库既有定义，并在分析脚本中写明精确公式。

## 9. 统计分析

### 9.1 主要检验

对三个主要对比执行 matched-repeat 配对分析：

1. `STATEFUL_EGAB - STATIC_STRUCTURED`
2. `STATEFUL_EGAB - FREE_TEXT_BRIEF`
3. `STATEFUL_EGAB - NATIVE`

每个对比报告：

- 平均和中位 absolute accuracy difference；
- 95% paired bootstrap CI，固定 10,000 次、固定分析 seed；
- 双侧 paired sign-flip permutation p-value；
- 精确 sign test；
- win/tie/loss；
- 标准化效应量。

三项主要检验使用 Holm-Bonferroni 控制 family-wise error rate `alpha = 0.05`。不能只报告未校正 p 值。

### 9.2 实质效应阈值

除了统计显著，还预先要求：

- 相对 `STATIC_STRUCTURED` 和 `FREE_TEXT_BRIEF` 的平均增益至少为 `+0.003` absolute accuracy；
- 相对 `NATIVE` 的平均增益至少为 `+0.003` absolute accuracy；
- 95% CI 下界大于 0，才能称为 superiority；
- 若对 native 的 CI 下界高于 `-0.002` 但不高于 0，只能称为 non-inferior，不能称为显著优势。

### 9.3 复现规则

confirmation sample 1 的主要结果冻结后，在 sample 2 上使用完全相同的 final incumbents 重评分，不重新搜索。

复现成立需同时满足：

- 三个主要效应方向与 sample 1 一致；
- `STATEFUL_EGAB - NATIVE` 平均差值至少为 `+0.002`；
- stateful 对 native 的 95% CI 下界大于 0，或双侧配对检验 `p < 0.05`；
- 不出现 macro F1 明显反向退化，预设警戒线为 `-0.003`。

sample 2 不复现时，sealed endpoint 不打开，结论写为“首次确认未复现”。

只有 H1、H2、H3 在 sample 1 上全部通过主要检验与实质效应阈值，才进入 sample 2。只有 sample 2 通过上述复现规则，才打开 sealed endpoint。sealed endpoint 上预先要求 `STATEFUL_EGAB - NATIVE >= +0.002` absolute accuracy，且另外两个对比方向均为正；否则不得维持 Level 3 结论。

### 9.4 敏感性分析

以下只作为补充，不替代 repeat-level 主要检验：

- 按 Yelp 星级分层的 accuracy 和 macro F1；
- 对 confirmation 样本行进行 cluster bootstrap；
- 控制 arm order、repeat block 和 API 时间段的回归；
- 排除基础设施重试后的敏感性结果；
- 把 invalid proposal 计为零增益和保留 incumbent 两种口径对比。

禁止把单条 review 当作独立实验重复来夸大 LLM 搜索策略的样本量。review-level 检验只能解释最终分类器差异，不能替代 48 条搜索轨迹的策略级检验。

## 10. 成功等级

### Level 0：运行完整

- 48 repeats 全部完成；
- 无 cross-arm leakage；
- 数据和日志哈希齐全；
- 无未解释的缺失结果。

### Level 1：机制证据

- stateful 的失败动作重复率低于 static；
- route switch 和 supported-route follow-through 朝预期方向变化；
- 第 12 节真实 feedback 优于置乱 feedback。

此等级只能声称 belief loop 改变了搜索行为。

### Level 2：对 EGAB 对照有优势

- H1 和 H2 均通过 Holm 校正；
- 两项平均增益均至少 `+0.003`；
- confirmation sample 2 方向一致。

此等级可声称 stateful EGAB 优于静态结构和等信息量 free-text。

### Level 3：完整 EGAB 显著优势

- H1、H2、H3 均通过 Holm 校正；
- 对 native 平均增益至少 `+0.003` 且 95% CI 下界大于 0；
- confirmation sample 2 通过复现规则；
- sealed endpoint 一次性评分中，对 native 的增益至少 `+0.002`，另外两个对比方向均为正；
- 成本增幅已完整披露。

只有达到 Level 3，才满足“EGAB 具有显著优势，且结果令人信服”的预注册标准。

## 11. 新版本到达后的代码锁定闸门

下一次 EGAB 更新到达后，按以下顺序处理，未全部完成前不运行正式实验：

1. 记录新 commit hash、parent、commit message 和与 `1b4ef21` 的 diffstat。
2. 检查更新是否改变 state schema、反馈可见性、路由规则、Yelp split 或 scorer。
3. 将本文档的 `待测版本` 从 `TBD` 更新为确切 hash。
4. 只做接口适配，不根据任何 Yelp outcome 修改假设和阈值。
5. 增加或确认 `STATIC_STRUCTURED` arm；若无法实现，实验不得用三组结果替代四组设计。
6. 确认四组动作空间、轮数、超时和 keep-best 完全一致。
7. 固定 48 条 arm-order 表和全部 seeds，写入只读 manifest。
8. 固定 analysis script，并用合成数据验证 Holm、bootstrap、sign-flip 和 success-level 判定。
9. 运行单元测试和静态资产完整性检查。
10. 只进行不超过 2 个 repeats 的 infrastructure smoke；smoke 只排查日志、解析、超时和泄漏，不用于调 prompt 或 prior。
11. 生成 code-lock manifest，包含 git diff、依赖锁、数据哈希、prompt 哈希和分析脚本哈希。
12. code lock 后启动 48-repeat 正式实验。

若新更新实质改变了实验对象，例如删除 controlled route、改变数据切片或让所有 arm 都看到 belief state，应先另起一份版本化 amendment；不得静默改写本文档并继续。

## 12. 确定性机制验证

live-agent 结果会同时受到 proposal 随机性和 belief loop 的影响。为使机制归因更可信，增加一个不消耗新 confirmation 标签的确定性候选池实验。

### 12.1 候选池冻结

1. 在不查看 confirmation/endpoint 标签的前提下，为每个受控维度预生成候选。
2. 每个诊断维度至少 12 个合法候选；composition 至少 16 个候选。
3. 候选由 `train.py` 内容哈希唯一标识。
4. 所有候选先通过 AST route 校验和执行器静态校验。
5. 候选池及顺序在评分前冻结。

### 12.2 机制条件

- `TRUE_FEEDBACK`：state 接收所选候选的真实 public calibration 结果。
- `STATIC_STATE`：state 保持初始值。
- `PERMUTED_FEEDBACK`：在 repeat 内置乱 route/action 与 feedback 的对应关系，保持 feedback 数值边际分布不变。
- `MISLEADING_PRIOR`：使用预先固定的错误路线优先级，但接收真实 online feedback。

四个条件共享完全相同的候选池、预算和初始状态。主要机制对比为 `TRUE_FEEDBACK - PERMUTED_FEEDBACK` 与 `TRUE_FEEDBACK - STATIC_STATE`。

该实验的目的不是用大量 bootstrap 伪造独立样本，而是验证：当候选质量固定时，正确绑定的反馈是否确实改善了路线选择、避免失败重复并提高 budgeted-search outcome。

## 13. 必须产出的记录

正式实验应产出以下不可缺少的文件：

- `run_manifest.json`：代码、数据、模型、seed、顺序和依赖信息；
- `arm_order.csv`：48 个 repeats 的固定顺序；
- `requests.jsonl`：全部 prompt、response、request ID 和重试；
- `candidate_ledger.jsonl`：candidate hash、route、校验、训练和分数；
- `state_transitions.jsonl`：仅 stateful arm 的逐轮状态差异；
- `predictions/`：每个 final incumbent 对 confirmation 样本的逐行预测；
- `primary_analysis.json` 和 `primary_analysis.md`；
- `replication_analysis.json` 和 `replication_analysis.md`；
- `failures.md`：所有基础设施失败和语义失败；
- `cost_report.csv`；
- `sealed_endpoint_receipt.json`：若且仅若最终闸门通过。

报告必须同时展示所有 arm、所有 repeats、所有失败候选和所有预注册指标。不得只展示正向 seed、最佳 repeat 或最佳数据切片。

## 14. 推荐执行顺序

1. 等待并合入下一版本，但暂不推送远程。
2. 完成第 11 节 code lock。
3. 完成合成数据测试和至多 2 repeats 的 infrastructure smoke。
4. 冻结候选池并完成第 12 节机制实验。
5. 执行 48-repeat、4-arm live-agent 正式实验。
6. 在不知道 sample 2 结果时完成 sample 1 主分析。
7. 若主分析达到预设确认条件，打开 sample 2 复现。
8. 若复现通过，执行 sealed endpoint 一次性评分。
9. 不论结果正负，更新消融进展文档并保留完整日志。

## 15. 执行前检查表

- [ ] 待测 commit 已锁定
- [ ] 工作树状态和未跟踪文件已记录
- [ ] 四个 arm 已实现并通过隔离测试
- [ ] arm-order 的 48 个 repeats 已冻结
- [ ] provider seed/参数已记录，或已声明不可复现限制
- [ ] Yelp v4 数据哈希与分区互斥性检查通过
- [ ] confirmation 与 endpoint 标签对 agent 不可见
- [ ] prompt、state transition、scorer 和 analysis script 已哈希
- [ ] controlled-dimension 对四组公平执行
- [ ] 2-repeat smoke 无跨组泄漏和日志缺口
- [ ] 失败/重试规则已由程序强制执行
- [ ] primary analysis 可在合成数据上完整运行
- [ ] 未查看任何新版本的 confirmation/endpoint 结果
