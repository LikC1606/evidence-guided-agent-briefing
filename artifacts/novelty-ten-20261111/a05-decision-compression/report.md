# a05：按动作区分信息压缩经验与证据

日期：2026-11-11。范围：agent context / experience compression。
结论：**drop 当前独立创新主张；联合区分事实只保留为 low 优先级预检题。**
宽泛的“按下一动作需要保留信息”已有直接方法覆盖。
这轮没有发现经验证的自然反例，支持把两两联合效用做成新算法。
未运行 GPU、付费 API、模型实验或环境任务；未修改 EGAB 仓库。

## 1. 第一想法为何不能成立

[E] LongLLMLingua 已用问题条件下的分布变化决定 token 重要性。
其 contrastive perplexity 对应 conditional pointwise mutual information。
因此，“比一般摘要更任务相关”不构成这里的新差异。[S1 §4.1]

[E] LLMLingua-2 将压缩建成保留/删除 token 分类，并使用双向上下文。
它是 task-agnostic 强对照，不能把旧的单向熵裁剪当成唯一压缩基线。[S2 §4]

[E] ACON 联合处理历史和观察压缩，用 agent 失败分析优化自然语言压缩指南。
目标包括保留环境状态、因果依赖、前提和 decision cues，而非仅缩短文本。[S3 §3]

[E] CICL 明确定义加入证据前后下一动作的 argmax 变化、outcome uplift、
necessity 和 negative-transfer risk，并把证据做成 trigger/evidence/action/scope 卡片。
它正面覆盖“保留会改变动作的少量条件”。[S4 §3.1–3.5]

[E] Coca-Cola 以任务、当前 reasoning state、工具观察为条件产生 latent tokens。
训练目标为 KL(p_full || p_latent) + CE(recorded next action, p_latent)。
原文明确称其学习 action-sufficient 表示，不重建工具观察。[S5 §3.3–3.4]

[I] 因而不能把“decision-focused / action-sufficient / information bottleneck”
重新命名为 EGAB 方法，也不能把 typed cards 当作本方向的机制创新。

[E] 补读 CIB 理论工作后，同样不能把“最小充分统计量”当新贡献。
该工作还强调 decoder 可直接访问 prompt 时应考虑 side information，
研究对象是 CoT 压缩，不能直接冒充 agent memory 的实证。[S6 §3]

## 2. 有界 pivot：显式保留联合动作区分事实

具体候选：在固定 token 预算下，为两个竞争动作保留最小的**联合原始证据片段**。
它针对的是“两个事实合起来改变动作，但单独加入任一事实不改变动作”的情形。
不提出新卡片格式、证明卡片、充分统计量定义、条件 gate 或状态撤销系统。

[?] 例子仅用于说明：一条工具规则说 `force=true` 只在账户允许时可用；
另一条账户观察给出允许状态。两者共同区分普通提交与强制提交。
这不是已采集的 benchmark 失败，也不能作为自然表现证据。

[?] 拟议流程固定 actor、检索候选池和压缩预算：

1. 从完整公开上下文的同一 actor 取得两个竞争动作 a、b。
2. 用强普通压缩器得到初稿 z；保留原始证据单元的来源与偏移。
3. 仅检查检索图中最多 8 个有关系的单元对，不枚举整个候选池。
4. 对单元对比较它们联合加入与分别加入时对 a/b 分数差的影响。
5. 优先保留能修复完整与压缩上下文动作排序差异的联合原始片段。
6. 从其他位置释放相同 token 数，最终仍由同一 actor 产生环境动作。

[?] 若有公开 action log-probability，可记 m(C)=log p(a|C)-log p(b|C)。
交互项为 m(C+i+j)-m(C+i)-m(C+j)+m(C)。
它只筛选可能需要联合保留的单元；最终目标是减小 |m(full)-m(z)|。
无 log-probability 时用相同预算动作比较；其估计噪声是实质阻碍。

[I] 这比“摘要里记住重要事实”多了联合扰动和实际动作排序的可测约束。
它仍是候选改进，不是已建立的算法或优于既有方法的结论。

## 3. 最接近工作与剩余差异

| 原始方法 | 已覆盖内容 | pivot 可能增加什么 | 当前判断 |
| --- | --- | --- | --- |
| LongLLMLingua | question-aware token importance、分布变化、subsequence recovery | 动作对的联合证据保留 | 目标不同，尚无收益证据 |
| LLMLingua-2 | 双向 token 保留分类、faithful extractive compression | 显式用同一 actor 的动作对约束压缩 | 仅“task-aware”不足以新颖 |
| ACON | 失败驱动指南优化，保留状态/因果/前提/参数 | 推理时对有限证据对做联合扰动 | ACON 很可能经提示学习解决 |
| CICL | 条件边际动作效用、图扩展、预算 packing、typed cards | 显式二阶单元联合保留 | 差异很窄，不能声称原法必败 |
| Coca-Cola | task/state-conditioned latent tokens、next-action KL+CE | 可审查的联合原始片段选择 | KL 本身可隐式保留联合信息 |

[E] CICL 的 C− 是“考虑候选前已组装的上下文”，不是规定为空集。
其图还含 precondition、conflict 等边，并有一跳扩展。[S4 §3.2–3.3]
[I] 因此，不能用一个 singleton-only 贪心器的构造反例，证明完整 CICL 失效。
若已有上下文包含另一半事实，普通条件边际效用就可以发现联合价值。

[E] Coca-Cola 用完整观察作为输入，并经 frozen actor 反传梯度。[S5 §3.4]
[I] 它没有被限制为独立 token/单元打分，完全可能学到组合关系。
本候选不能把“显式”直接等同于“更强”，更不能仅凭正文未写二阶项宣称首创。

## 4. 自然失败证据及其边界

[E] ACON 的自然工具观察案例：朴素压缩丢失 JSON 格式与关键 `play_music` API；
优化指南保留了结构和功能。[S3 Appendix D，p.21]
这支持“压缩会丢动作所需细节”，同时也是强基线已修好的例子。
它不证明本候选所需的联合事实失效，更不证明 ACON 无法处理。

[E] CICL 的 100-task RepoBench-R compression suite 在 budget=120 下：
generic summary 的 simulated success 为 0.11，memory card 为 0.06。
这里是源码上下文选择的模拟指标，不是 agent 原生任务成功率。[S4 §5.4/Table 7]
其 limitations 明确承认 cards 会丢 lexical detail，强基线仍有竞争力。[S4 §6]

[I] 上述失败支持对强普通摘要的比较，也反对默认复杂卡片更有效。
[?] 未找到并复核任何“强 task-aware 压缩器已丢两条联合区分事实”的自然 checkpoint。
[?] 未验证 EGAB 日志中存在该类型失败；前五方向的小诊断不能填补这个缺口。

## 5. 最强简单 baseline

必须先击败：同预算的 ACON 风格优化指南或普通 current-task-aware extractive summary，
明确要求保留原始 API 名、参数值、否定、前提及相互依赖条件，并保留相关邻接片段。
actor 使用原生 chat 模板；不复用先前弱 completion 模板做对照。

还应比较 contextual greedy marginal utility：每次在当前已选上下文中重算动作效用，
并把一跳关联证据整体作为普通单元。这是对本候选最危险也最便宜的简单对照。
若额外 actor calls 才有提升，baseline 也得到同数 calls 做复查/压缩修订。

[I] 简单 baseline 可能直接胜出：自然联合事实往往已在相邻句、同一 JSON 对象里；
双向压缩器或依赖保留指令可整体保留，不需要昂贵两两扰动。
[I] 单纯改变动作可能损坏原本正确动作，因此动作一致性与任务正确性必须分报。

## 6. 最小公平证伪实验

Stage 0：先找缺口，不开始训练。
从已有真实 agent rollouts 或公开 ACON 原始轨迹中，最多审查 100 个压缩 checkpoint。
冻结 task、公开 history、完整观察、候选池、raw offsets、预算和原生动作标签。
只纳入完整上下文 actor 正确，且强压缩 baseline 错误的真实状态。
对删单元与删单元对做盲审/原生执行，确认失效确实依赖联合事实。
若跨至少两类任务仍不足 8 个这样的独立 checkpoint，停止该机制方向。
不能向普通成功日志人工插入规则，再把它算成自然失败。

Stage 1：在独立冻结的 32 个真实 checkpoint 上做诊断；不作为论文效果确认。
臂为：full context；强 task-aware summary；条件贪心+邻接片段；联合候选。
各压缩臂相同最终 token 预算、候选池、actor 模型、模板、随机 seed 和最大 calls。
让简单方法使用节省的 pair-probe calls 做普通上下文复查。
记录下一动作正确性、原生任务后续结果、完整上下文动作保持率及新增错误。
同时记录压缩器+actor 的全部输入/输出 token、calls、wall time、预算溢出。
报告联合成功/失败的逐例原始证据；禁止只报告选中单元 F1 或摘要长度。

预注册证伪条件：若联合候选没有额外修复任何强简单 baseline 的错误，立即 drop。
若收益来自额外 calls、分组候选池、泄露正确动作或更长输出，立即 drop。
若在当前诊断中新增错误与修复数相当，停止扩规模。
有正信号后也需要更大独立任务集及成对不确定区间，不能把 32 例当确认结论。

## 7. 资源与交付决定

[E] 本轮已读 5 个主要原始近邻的相关方法正文，另读 1 个 CIB 理论背景。
有来源提取缓存与 query log；搜索阶段 AnySearch 超时、DDG 部分超时/挑战页。
未把 timeout 当作无结果；有直接可读原文后停止扩展文献树。

[I] 原始片段方案可在现有 actor 上加少量推理检查，不要求模型训练。
[?] 但最多 8 对也有明显额外推理成本；本轮没有可用延迟/成本实测。
[?] Coca-Cola 属于 latent 接口，需要 frozen actor embedding/gradient；
它不适合作为这轮无 GPU 条件下的临时复现，未假装实现。

未写 probe.py：构造 AND/XOR 小例子只能说明独立选择器的数学局限，
不能区分完整 CICL、ACON 或 Coca-Cola，更不能改变缺少自然失败的判断。
不为“可运行”增加一个无法支持关键论断的 CPU 演示。

最终建议：drop 宽泛主张；联合事实 pivot 为 low，仅允许先做 Stage 0 数据预检。
当前不建议训练、扩大模型、拼装为 EGAB 新算法或撰写主要贡献。
主要 blocker 是自然失败缺失、条件边际强基线可能已解决，以及额外成本未计入。

来源、实际阅读范围和引用定位见 [sources.md](sources.md)。
结构化交付见 [candidate.json](candidate.json)。
