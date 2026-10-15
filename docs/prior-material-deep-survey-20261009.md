# 先验材料研究：第二轮深度调研

本轮交付物：检验上一轮“补齐规范后，先验还帮助什么”的建议，补齐直接近邻、真正受控的内容比较、迁移与材料适用性证据，给出继续或放弃的明确理由。本轮不跑模型、不重写论文。

范围：截至 2026-10-09 的公开一手论文和官方资产；沿用上一轮已读证据，不重复全文读取。E=已读直接证据，I=从 E 得到的推断，?=未核验。搜索摘要和受阻页面不作为正文证据。

必答问题：

1. 已有研究是否在同一任务上分离流程、示例、参考知识与代码资源？正文必须说明条件如何构造、信息/预算如何匹配、结果和样本量；组件消融近邻优先找合法公开镜像，不继续重试验证页。
2. 相近材料为何可能正收益或负收益？核对技能选择、适用性、已有信息、模型/工具配置及持出测试，区分相关性、构造干预和真实自然任务证据。
3. “缺任务规范”究竟是有效知识需求还是评价混淆？查有澄清/充分上下文/规格控制的直接研究，检查原任务与技能的具体边界；不把我们的解释当既有因果结果。
4. 什么现成数据能低成本检验剩余问题？读数据单元、真值、划分与评分源码；必须能支持多实例/迁移，不能把一个 trace 的多行作为多个任务，先检查是否需要重做整个 harness。

## 1. 本轮结论与选题决定

**“哪种格式的先验最好”已经不是一个足够清晰的新问题。现有证据更支持研究材料新增了什么、在什么条件下有效，而不是结构化、短文本或人工编写这些表面属性。** 但“信息增量、适用性、可执行性决定收益”仍是综合解释（I），不是已被单一受控实验验证的普适定律。

本轮补充核对了八项直接相关工作，并对照了 S3FIFO 原始论文和两个公开任务族的评分实现。对上一轮建议的修正有三点：

1. 组件消融、技能检索、适配、失败分类、自动修订和跨实例复用，都已有直接近邻，不能继续当作新贡献。
2. 公开技能可能同时提供领域知识、流程和评分所需的任务约定。有无完整技能的差值是**整个材料包的效果**，不能直接解释成可迁移执行能力的提升。规范补充可以是合法的知识收益；只有约定未公开、与外部标准冲突或评分不接受合理替代时，才进一步涉及评价有效性。
3. 当前最值得保留的候选是：**同一任务的技能增益，是否依赖任务规范没有充分公开？在规范相同后，还剩多少收益？** 这适合先做小型评价分析，但尚没有实测结果或充分创新性保证。上一轮三组设计不足以估计规范与技能的交互，应改为四组。

没有找到一个可以立即开跑、同时满足轻依赖、多独立实例、规范无歧义和可靠判分的已核验任务集。继续换 benchmark 名字或先搭新 harness，不会解决这个问题。

## 2. 最直接的新增近邻

以下数值保留各论文自己的版本、模型与指标；跨论文差值不作为因果证据。pp 表示百分点。

| 工作 | 已读方法与直接结果（E） | 对我们选题的约束 |
| --- | --- | --- |
| [Do LLM-Generated Skills Make Better AI Data Scientists?](https://arxiv.org/html/2607.07504v1)，v1 | 56 题、四阶段、9 个模型配置；四份单次生成的技能。对同一 Full 机械删除段落，比较 NoSkill、Core、Core+Examples、Core+Refs、Full，主实验每格三次。Full 67.5%，NoSkill 68.3%；等长度无关办公技能 66.9%。主要对照均不显著，p≥.396。Full 平均输入 token 1293，对无技能 287。方法与结果正文。 | **组件消融已有直接近邻。** 但 routing 与 core 一起保留，没有独立估计 core；仅单轮回答，没有工具执行与反馈，且只有四份技能。不能推广成专业 terminal agent 不需要技能。无关材料也不是无害安慰剂。 |
| [SWE-Skills-Bench](https://arxiv.org/abs/2603.15401)，v1 | 49 个公开技能、565 个构造任务实例；真实 repo 固定 commit、明确验收要求、pytest。单一 Claude Code + Haiku 4.5；成功率 89.8%→91.0%，token +10.5%。39/49 技能净成功率不变，24/49 两组均 100%。§3–5。 | 高基线与天花板会压缩可见增益；净成功率相同不代表逐题行为相同。技能相关的任务构建也不是自然 issue 的随机抽样。不能用它与 SkillsBench 的差值证明“明确规范消除了技能收益”。 |
| [How Well Do Agentic Skills Work in the Wild? / WildSkills](https://arxiv.org/abs/2604.04323)，v1 | 34,198 技能，84 个旧版 SkillsBench 任务，三个模型，每条件三次。Claude：无技能 35.4%，强制 curated 55.4%，常规 curated 51.2%，curated+干扰 43.5%，检索含 curated 40.1%，检索不含 curated 38.4%。§3–4。 | 理想材料可用与现实选择是两件事；检索、干扰与技能适配已经被系统比较。Kimi/Qwen 的现实检索组甚至低于无技能，不能承诺检索到相近技能就有帮助。 |
| [Agent Skills Can Be Harmful](https://arxiv.org/html/2608.11888v1)，v1 | OpenCode 1.15.1 + Opus 4.6；SkillsBench 84 题、SWE-Skills 490 实例。有无技能/不同技能比较，20,664 个潜在比较，665 候选经人工筛为 307 案例：125 功能失败、182 高置信效率回退。§III–VII。 | 适用性、环境不兼容、错误模板、过度流程和验证均有近邻。307 是筛选后的失败案例集，不是总体失败率；人工分类也不是对每条规则的随机干预。只加“兼容检查”不能作为充分新贡献。 |
| [SkillLearnBench](https://arxiv.org/abs/2604.20087)，v1；[官方代码](https://github.com/cxcscmu/SkillLearnBench) | 20 任务、15 子域、100 实例；17 任务由 SkillsBench 改造。纳入要求：每实例无技能十次成功率≤.5，同一或更强模型用人工技能至少成功一次。六个生成模型、四种生成方法，执行器固定 Sonnet 4.6。Table 2：无技能 10.17%，人工技能 74.50%，最佳生成组合 38.83%。 | 多实例复用和不同生成策略已有评价。最佳组合约覆盖人工技能与无技能差距的 44.6%，不是平均方法效果。**任务被按技能有用性预先筛选**，不能估计一般现实任务的平均收益；100 实例也不是 100 个独立任务族。 |
| [Sufficient Context](https://arxiv.org/abs/2411.06037)，v3 | 区分文档相关与上下文足以作答；不依赖 gold answer 的判定器，在 115 个人工标注样本上约 93% 准确。充分上下文仍可能答错，不充分也可借参数知识答对。§3–4。 | “检索相关”不等于“信息充分”；但它是 QA 证据。充分不保证内容正确，更不保证 agent 能执行，因此不能直接移作技能成功判据。 |
| [SWE-Bench Pro](https://arxiv.org/html/2509.16941v1)，v1 | §3.2 人工补充 requirements/interfaces，以消除命名与行为歧义，要求据验证测试完善。 | 规范澄清本身已有先例。正文未提供我们需要的规范×技能对照；不能声称提出了新的评价原则，也不需要为这个问题跑整个长程 benchmark。 |
| [SkillComposer](https://arxiv.org/abs/2606.06079)，v1 | 学习 create/improve/merge，以成功率增量筛训练样本；支持 offline、online、hybrid。Table 1：4B 执行器在 τ²-Bench 无技能 79.5%，训练后 offline 81.0%、online 84.8%、hybrid 85.7%；代码无技能 56.6%，offline 54.7%、online 59.1%。§3–5。 | “具体技能适配当前题、合并技能提高迁移”已有方法和消融近邻。在线组会在目标题上执行、提炼再执行，不是免费静态先验；同 k 轮对照不自动等于相同总 token、构建成本或墙钟时间。 |

数据科学消融与上一轮受阻的 OpenReview 消融线索作者和主题接近，但未确认版本对应关系；这里引用的是已成功读到的 arXiv 正文，不以验证页或搜索摘要替代证据。SkillComposer 的 AlphaXiv AI Overview 也不作为方法证据，已改读原论文。

## 3. 把“有效先验”拆成四种实际作用

同一份 SKILL.md 可以混合以下内容。分类用于研究设计（I），不是对所有材料的天然、互斥划分。

| 材料新增内容 | 可能发挥的作用 | 必须保留的区分 |
| --- | --- | --- |
| 任务/业务规范：单位、边界条件、业务政策、输出约定 | 让目标或正确性条件更明确，减少欠定问题 | 新知识带来的收益是合法收益；任务专属评分约定不是当然可迁移知识。公开标准知识也不需要全部写进用户任务。 |
| 可复用流程：分步算法、异常处理、关键检查 | 在已知目标下减少探索和执行错误 | 只有流程与规范能合理分开，才能估计流程的剩余价值；“更遵循技能”不等于结果更正确。 |
| 示例与参考资料 | 说明接口、提供知识、帮助选择路径 | 内容是否相关、充分、正确、权威是不同维度。删示例可能同时删掉独有规则，不能只称格式消融。 |
| 可执行脚本、模板、求解器 | 把计算或操作直接外包给现成工具 | 文字信息和工具能力同时改变。有无完整包不能单独解释成知识收益；脚本访问应另控。 |

文献支持的是条件性效果，而不是一种万能格式。四个值得分开考虑的条件是：材料相对于任务和已有文档是否新增信息；信息是否正确并适合当前环境；agent 是否选择并使用；使用成本是否挤占执行预算。**它们目前不是可以相加减的已估计效应。**

这也解释为什么不能靠现有论文的分组统计寻找“最有效属性”：人工材料可能经过筛选，专门任务本来更需要知识，短材料可能对应更容易的题。只有同任务受控比较，才更接近属性效应。已有数据科学消融正是这种较强比较，但覆盖的材料数量与执行形态仍很窄。

## 4. 三项更深的证据判断

### 4.1 现实检索收益与理想技能收益不能混用

WildSkills 的 Claude 强制 curated 比无技能高 20.0 pp，但更现实、库中没有 curated 的检索只高 3.0 pp。这不是同一个部署问题。任务特定 refinement 在“检索库含 curated”时 40.1%→48.2%，在“不含 curated”时 38.4%→37.9%，并未一致改善。refinement 先探索尝试解题再改材料，额外执行不能算作离线先验本身的收益。

因此，靠修复我们自己的弱检索器制造方法差距，既难推广，也未超出直接近邻。检索质量、已有材料质量、执行能力应区分；不能把其中一个失败全部归因于先验表示。

### 4.2 多次运行、多实例与跨任务迁移是不同证据

数据科学论文的 7,560 次主运行来自 56题×9配置×5条件×3次，主要结果按三次多数判定；不能当作 7,560 个独立问题，更不能替代四份技能的材料多样性。

SkillLearnBench 每个任务用一个 seed 生成技能，评估包括 seed 及其他实例；正文 Fig.2(c) 确实比较了 seed 与持出实例 2+。这是**同任务族实例迁移**，不是跨任务/环境迁移。持出实例准确率相近，也不足以排除所有形式的模板依赖或证明已经掌握核心知识。训练、构建材料、筛选和最终评价的划分仍需分别报告。

SkillComposer 的跨领域/模型结果与在线再执行共存。它说明训练出的技能组合器可服务未见任务，不能把在线组增益解释成某份固定 Retail 材料跨领域迁移的纯收益。其 §5.4 以相同 k 次求解轮数比较独立采样和技能迭代，这是有用控制，但比严格总成本匹配弱。

### 4.3 负收益分类已经丰富，内容规则的因果证据仍有限

Harmful 的功能失败案例中 86/125 被归为 Task Implementation Fault；效率回退中 114/182 属于 Excessive Procedure，其中包括 67 个过度验证和 30 个重流程案例。这些支持具体失败机制值得关注，但分母仅是已筛选案例。自动 triage 的三次多数判断也不是三次独立 agent 复现。

SWE-Skills 的 Linkerd 案例中，技能给接近但不匹配当前 gRPC/mTLS 的旧模板；无技能成功，有技能出错。数据科学论文也有 task 的 median/“Unknown”与参考段的 forward-fill/“UNKNOWN”冲突。它们是自然诊断线索；没有分别随机修改相关规则，不能据此证明“具体材料普遍比抽象材料差”。再写一套危害 taxonomy 的增量很小。

## 5. 源码审计发现：技能与评分可能共享未充分说明的约定

### 5.1 S3FIFO：与原始算法存在直接阈值差异（E）

固定 SkillsBench 快照 `9a1f4dd5f7659f75707435da3ce854b6e48321d1`。`llm-prefix-cache-replay` 的任务指定 S3FIFO，但 agent 任务部分没有明确声明以下晋升阈值变体：

| 位置 | small queue 的晋升条件 |
| --- | --- |
| [原始 SOSP 2023 论文](https://www.cs.cmu.edu/~rvinayak/papers/s3-fifo-sosp-2023-fifo-queues-are-all-you-need-for-cache-eviction.pdf)，Algorithm 1，evictS | `t.freq > 1` |
| 任务的 [SKILL.md](../artifacts/research-reset-20261009/skillsbench-source/tasks/llm-prefix-cache-replay/environment/skills/prefix-cache-replay/SKILL.md) | `freq >= 1` |
| 任务的 [verifier helper](../artifacts/research-reset-20261009/skillsbench-source/tasks/llm-prefix-cache-replay/verifier/oracle_helpers.py) | 同技能：一次后续命中即可晋升 |

技能与 helper 将相关实现归于 Yang et al. 的 canonical 算法，但这个阈值确实不同。另有作者 [解释博客](https://s3fifo.com/blog/2023/08/01/fifo-queues-are-all-you-need-for-cache-eviction/) 供复核；计数重置的文字与伪代码不完全等价，因此这里以清楚的阈值差异为主证据。

**可支持的结论：材料在这里包含评分采用的特定算法约定，不能把得到该约定后的收益全部称为通用算法能力提升。** 它不是本题数值答案泄漏。尚未执行真实 trace，不知道该差异对最终分数有多大影响；也未证明论文某个增益由此造成。论文版本和当前代码快照不得混为一体。

### 5.2 地震任务：一处方法约定线索与一处直接规范矛盾（E）

固定 SkillLearnBench 快照 `726e1f79b96b0cb3d729d0e55a1c847e0b5353ae`；只审计该族两个实例。

实例 1 的 [任务](../artifacts/research-reset-20261009/skilllearn-source/tasks/earthquake-plate-calculation/earthquake-plate-calculation-1/instruction.md) 要求太平洋板块内离边界最远的地震，写“Use GeoPandas projections”，没有指定 CRS。人工 [技能](../artifacts/research-reset-20261009/skilllearn-source/skills/human_authored/earthquake-plate-calculation/geospatial-analysis/SKILL.md) 多次给出 EPSG:4087；[评分](../artifacts/research-reset-20261009/skilllearn-source/tasks/earthquake-plate-calculation/earthquake-plate-calculation-1/tests/test_outputs.py) 固定期望 3878.27 km、容差 0.01 km。这是评分可能依赖材料中实现约定的线索；未计算其他投影，不能断言所有合理方法均被拒。

实例 2 的 [任务](../artifacts/research-reset-20261009/skilllearn-source/tasks/earthquake-plate-calculation/earthquake-plate-calculation-2/instruction.md) 主文要求全球距任一板块边界最近事件，`distance_km` 字段却要求距 Africa 边界的最大距离，二者直接矛盾。[评分](../artifacts/research-reset-20261009/skilllearn-source/tasks/earthquake-plate-calculation/earthquake-plate-calculation-2/tests/test_outputs.py) 期望 0.08 km，仍保留旧 Pacific/furthest 注释。这里能确认任务描述问题，但不能从一个实例推算数据集缺陷比例或整体论文效果。

两者都不宜直接作为马上跑分的主任务；实例 2 尤其不能在规范矛盾未解决时解释无技能失败。

### 5.3 DBSCAN：规范较完整，但评分有边界（E）

只审计 `dbscan-parameter-tuning-1`。[任务](../artifacts/research-reset-20261009/skilllearn-source/tasks/dbscan-parameter-tuning/dbscan-parameter-tuning-1/instruction.md) 明确 weighted distance、greedy matching、100px 范围、逐图宏平均、无匹配处理、F1 筛选与 Pareto 前沿，比上述任务更适合检查“已知目标下的流程价值”。参数网格为 7×11×11=847 组合，CPU 能否低成本完成仍未测。

[评分器](../artifacts/research-reset-20261009/skilllearn-source/tasks/dbscan-parameter-tuning/dbscan-parameter-tuning-1/tests/test_outputs.py) 对 expected frontier 的参数和数值逐点匹配，也检查输出点之间不被支配；但它要求所有预期点被找到，并不完整重算每个额外点的真实性，也不是严格集合相等。只能报告它实际验证的正确性，不能直接宣称完整算法结果已被核验。该族五实例尚未逐个审计，Docker 也未构建。

以上是定向静态检查，不是自然随机样本，不提供缺陷发生率。未改任务、评分器或历史冻结实验。

## 6. 数据与 harness：真实可用性，而非名称推荐

| 候选 | 适用之处 | 当前障碍与决定 |
| --- | --- | --- |
| SkillsBench 原生 BenchFlow task 包 | 真实文件/工具任务；不少 CPU 任务；可保留 task、skills、environment、verifier 的原始关系 | 四个任务已读，prefix-cache 最适合开始静态审计，但只有一个 trace 且存在上述约定差异。上一轮临床/制造评分为代理，GDP 不能据此证明公式正确。先筛评分可靠的小任务，不移植新 harness。 |
| SkillLearnBench 原生 evaluator | 每任务多实例、生成 seed 与评估实例可区分，适合复用问题 | Docker/dataclaw，部分任务需要额外凭据；默认论文执行器 Sonnet 4.6。按技能有用性筛选，且局部任务发现矛盾。保留为候选资产，不能称已跑通或直接估计现实平均收益。 |
| SWE-Skills-Bench | 明确验收与 pytest，内容相关且判分相对直接 | 论文指向的 GitHub 本轮请求 404，HF 读取未成功；资产未确认就绪。单模型、高基线也限制分析。暂不接入。 |
| 数据科学消融任务 | 单轮成本低，有同内容组件对照和等长度控制 | 只有四份材料，未确认公开可下载完整任务/评分资产；单轮不足以回答 agent 执行问题。适合比较设计，不直接继承为主实验。 |
| τ-Knowledge / τ² / AppWorld | 政策、工具、多轮与真实终态更完整 | 检索/用户/执行/反馈耦合，直接近邻密集，成本更大。不符合当前优先简单、可信、易产出结果的限制。 |

SkillLearnBench 的 `evaluate_skills.py` 已核对：构建基础环境时排除完整 skills，生成空 stub，运行时再注入材料。因此不能仅见 Dockerfile 的 COPY 就宣称 no-skill 泄漏。服务 `47.114.62.223` 可用不代表其 DeepSeek/GLM 与候选 native agent 路径、工具格式及评分已兼容；本轮没有 API 调用或运行验证。

“现成 benchmark 已存在”与“对我们问题已有可靠可用实验”之间还差一层规范/评分筛选。这层成本目前小于重新设计弱任务和新框架后反复试错的成本（I）。

## 7. 推荐保留的问题与最小可识别设计

候选问题：**任务规范公开程度会改变我们测到的技能收益吗？** 它比泛泛比较文本格式更具体，也能连接当前发现。不过这里的新空间是对技能评价的受控分析，不是首次发现任务歧义、材料冗余或技能危害。

先对一小批候选任务做静态审计，按依赖轻、实质判分、规范可独立澄清来纳入；不能先看我们的模型是否出现增益再选题。逐项记录规范所在位置：原任务/输入/公开资料/仅技能/仅评分；把公开标准与任务私有实现约定分开。算法规范与操作步骤无法合理分离的样本标记不可识别，不强拆成两个因素。

真正估计规范×技能，需要以下四组；这是对上一轮三组建议的修正：

| 条件 | 原任务描述 | 公开澄清后的描述 |
| --- | --- | --- |
| 无技能 | A | C |
| 同一冻结技能 | B | D |

原始增益 `B−A`，澄清后增益 `D−C`；`(B−A)−(D−C)` 衡量增益对规范公开的依赖。它是交互量，**不是“多少百分比收益被规范解释”的中介分解**，更不能自动叫“剔除虚假收益”。澄清本身会提供合法知识、增加文本长度，并可能与技能冗余。

澄清依据应来自独立公共标准或任务所有者确认，在模型评估前冻结。评分代码可供研究者发现冲突，但不能把 gold 数值、隐藏测试阈值、参考实现或解题代码变成 agent 澄清输入；在缺乏独立依据时剔除该样本。评分采用无依据的变体时，应先按原版本单列审计发现，不能暗改评分后拼接旧结果。

四组保持模型、工具、harness、执行上限一致，同一组内重复次数一致，报告输入/输出 token 与总成本；先限于无额外可执行技能脚本的任务。以后若研究 scripts，再控制代码访问。只有进一步回答“表示形式”时才需要等信息文本对照，当前不叠加所有消融。

若有多个实例，按任务族聚合，实例和重复运行嵌套在任务内；少量任务族只支持探索性结论，不能靠大量行数或重复运行制造样本量。多实例最好保留技能构建 seed 与评价实例分离。先报告数值/行为正确性，再单列格式与资源成本。

可产出的三种结果均应接受：规范公开后技能增益下降；相同规范下流程仍有稳定收益；或者四组差异不足以得出结论。只有出现跨任务的受控证据，才能写较强结论；零散源码缺陷最多先形成透明审计报告，不足以支持普遍性论文。

本轮不启动该实验。已经读到的近邻不足以承诺选题新颖或投稿档次；确定实验前还应对这个收敛后的具体问题检查重合，不能继续用“先验缺陷”这个宽题目推进。

## 8. 对 EGAB 的直接影响与停止事项

对 EGAB，目前最有依据的改变是**把新增任务约定、复用流程和工具资源分别记录，明确 briefing 的收益究竟来自哪一类输入变化**。这会改变对实验结果的解释；还没有证据支持立刻加新的模块或长模板。

停止优先推进：普通摘要换结构摘要、按短长分组宣称最优长度、单题检索继续加回合、按失败轨迹自动修订技能、另写技能危害 taxonomy。前两项现有内部证据不足，后三项已有强直接近邻。历史 full/summary/structured 与 task_024 记录保留为开发诊断，不升级成研究收益。

当前选择是保留规范公开程度这一受控分析问题，先决定数据是否能支持，随后才决定是否做实验或转成复现/审计文章。没有再启动新的框架、模型评测或论文重写。

## 9. 证据入口与未核验范围

新增论文的本地正文：

- [数据科学组件消融](../artifacts/research-reset-20261009/data-scientist-skills-v1.txt)、[读取记录](../artifacts/research-reset-20261009/data-scientist-skills-read.json)
- [SWE-Skills](../artifacts/research-reset-20261009/swe-skills-v1.txt)、[读取记录](../artifacts/research-reset-20261009/swe-skills-read.json)
- [WildSkills](../artifacts/research-reset-20261009/wildskills-v1.txt)、[读取记录](../artifacts/research-reset-20261009/wildskills-read.json)
- [Harmful](../artifacts/research-reset-20261009/harmful-skills-v1.txt)、[读取记录](../artifacts/research-reset-20261009/harmful-skills-read.json)
- [SkillLearnBench](../artifacts/research-reset-20261009/skilllearn-v1.txt)、[论文读取记录](../artifacts/research-reset-20261009/skilllearn-read.json)、[官方仓库读取记录](../artifacts/research-reset-20261009/skilllearn-repo-read.json)、[源码清单](../artifacts/research-reset-20261009/skilllearn-source/manifest.json)
- [Sufficient Context v3](../artifacts/research-reset-20261009/sufficient-context-v3.txt)
- [SWE-Bench Pro 正文读取记录](../artifacts/research-reset-20261009/swe-pro-spec-read.json)
- [SkillComposer](../artifacts/research-reset-20261009/skillcomposer.txt)、[原论文读取记录](../artifacts/research-reset-20261009/skillcomposer-primary-read.json)
- [S3FIFO 原始论文](../artifacts/research-reset-20261009/s3fifo-original.txt)、[原论文读取记录](../artifacts/research-reset-20261009/s3fifo-original-read.json)、[作者博客读取记录](../artifacts/research-reset-20261009/s3fifo-author-read.json)

未核验：受阻的 OpenReview 正文与上述 arXiv 消融的版本对应；SWE-Skills 数据资产；任务 Docker 构建；模型服务与 native harness 兼容性；S3FIFO 阈值差异的实际 trace 效果；地震合理替代方法的输出；DBSCAN 全族评分与成本；本选题的跨任务效应和完整创新边界。失败读取与 AI Overview 不作为原论文证据。

上一轮工作与旧实验的边界见 [研究重置报告](prior-material-research-reset-20261009.md)。本轮只补充证据和修正设计，没有新增模型实验结果。八项相关工作、原始算法与局部评分源码已经足够收敛当前决定，停止继续泛搜框架与下载无关论文。
