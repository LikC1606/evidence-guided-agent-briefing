# B07：新记忆写入对旧查询的间接影响

结论：**NEEDS_EVIDENCE；保留一个窄候选，尚未证明自然任务损害或方法收益。**
候选：对自然、证据支持的新记忆，按旧查询实际检索暴露的变化决定少量回放，再决定准入或沿用旧 bank。
潜在论文价值来自“内容未损坏、旧事实未删除，任务仍可能退化”的可复现现象及低成本修复。
回归测试、缓存准入、受约束选择本身均不是新概念；当前不能宣称新算法成立。
E=正文或真实代码/数据直接支持；I=推断；?=未检验。

## 起点与实质 pivot

E [S1] ReasoningBank Appendix A.2 明确采用直接追加，没有 pruning，merge/forgetting 留给未来。
E [S2] Mem0 §2.1 已用新事实与相似旧记忆的关系选择 ADD/UPDATE/DELETE/NOOP。
因此“不要无限追加”“检查新旧记忆冲突”不能作为本候选贡献。
E [S3] OAS 已学习 Retain/Merge/Abstract/Rewrite 的任务 utility，并校准有害替换。
E [S4] OSL-MR 已把跨步 cache 保留、延迟 miss、reacquisition、stale 成本纳入目标。
E [S5] TrustMem 已学习逐 transition 的 coverage/preservation/faithfulness，并结合终态 task reward。
因此“学会更新”“遗忘长期不相关项”“保护已有信息”“惩罚未来损害”均有直接近邻。

pivot：从单记忆内容正确性/显式替换，转到**新事实加入对其他旧查询的检索竞争**。
E [S3] 正文明确只分析一个 query–cluster，repeated updates 在 guarantee 之外；retrieval 被固定隔离。
E [S5] verifier 只看 current chunk、actions 和 touched/retrieved entries 的紧凑视图。
I 合法新事实既不删除也不改坏旧事实，仍可占据检索预算，使另一个查询少看到旧事实。
I OSL-MR 的 coverage 模型把证据命中与缓存可用性相连；真实 top-k/字符打包下，stored 不等于 surfaced。
这不是证明这些系统一定失败：其完整下游 reward 或 LLM 可能学会避免影响。
第一轮 SkillDAG/STRATA 的 pair conflict 已记录；此处不要求两条经验同时被加载或动作相反。

## 自然数据与 CPU probe

E 使用 root 明确授权的同一开发冻结：
`egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/`。
只读 run 中 40 个 q 文件的 public prompt、bank、检索快照和检索事件；不取 result.json、终态评分或正确标签。
使用该冻结自带 `source/scripts/experience_memory.py` 和 `database_evidence.py`，没有混用当前实现。
这是 typed public-property bank，**不是 operation_memory 的 BM25 bank**。
预动作 brief 的 RetrievalIntent 包含实际公开任务、固定 brief 请求、空候选与空当题观察。
先复原各题初始快照：q1–q39 的首个 experience_retrieved 全部逐对象精确一致（39/39）。
初版把关闭时的最后快照误当初始快照；源码定位后改用首个检索事件，最终结果可复算。

E 全程使用原生 max_facts=48、max_chars=8000；原生 host extraction 已跳过完全相同 typed knowledge。
E 排除 pre→post migration 边界，只比较同 stage 的真实 bank 更新；没有插入、改写或捏造记忆。
E 29 个有实际 fact 状态/内容变化的更新，对此前同 stage 的公开查询形成 269 个配对。
E 其中 **65 个配对的选中事实 ID 集合改变**，涉及 11 个更新。
E 其中 **58 个配对失去至少一个仍 current、内容完整未变的旧事实**；涉及容量退休损失的配对为 0。
E 这些暴露变化配对中新加入的事实均带 public_receipt_projection 的 observed_property 验证。
该字段不等于语义正确或源任务解决；原始 `semantically_verified=false` 保留。
CPU 总耗时约 2.0 秒；模型/GPU/训练/API 成本为 0；40 个输入原文件及投影均保留 SHA-256。
详见 `probe.py` 与 `raw-result.json`；输入 manifest SHA-256 为
`fcd2ec78408e2e806ff5375e40c985acbfacee8da9407b375dc071a93890c38b`。

这只是**数据资格与暴露竞争**：269 对来自一个40题序列，不能当269个独立样本。
65 包含新增与替换后的集合变化；58 特指仍 current 且未改写的旧事实落选，两数不能混说。
ID 集合统计未覆盖顺序、excerpt 或相同 ID 内文本变化；不能把其余204对认定为全部 prompt 不变。
没有读取旧任务成功标签，没有重放 actor，也未证明任何一个落选会造成答错。
跨任务 query 独立性、哪些事实对旧查询有用、哪些源更新已解决任务，仍未核验。

## 两个具体定位与解释边界

E 在 q10 后自然新增 M26：`attrs_g1` 的完整表结构。
旧 q1（electronics 非零价格中位数）从检索中失去仍 current 的 M8（`fdbk_g3` schema）。
这很可能是**无害变化**：产品价格题未必需要 review schema，不能作为记忆伤害案例。
E 在 q12 后新增 M30（`items_g2.main_cat` 的有界类别 profile）和 M31（缺少 `rtg_ct` 的约束）。
旧 q5 询问 office review 的两个产品标识、低评分筛选和 distinct 差异，失去仍 current 的 M9：
`fdbk_g3` 的 declared primary key `id`；旧 q11 的 reviews 时间查询也失去 M8 schema。
I 后两个查询可能需要 key/schema 信息，但是否对应正确业务表、是否可从其他事实恢复尚未知。
这些是值得固定前缀验证的定位，不是“两起已确认退化”。
每个具体前后 ID、增量 ID、丢失分类与 snapshot hash 均在 raw-result 的 comparisons。

## 具体可检验机制

? 为当前已解决开发查询保存可重放公开前缀、bank版本和当时交付内容，不保存隐藏答案作为检索特征。
? 新写入后先在 CPU 上重做这些查询的原生 retrieval；完整交付字节/语义集合变化者才进入回放候选。
? 使用固定 actor 前缀与相同原生工具预算，对少数受影响查询比较旧/new bank continuation。
? 更新准入依据是新任务收益与旧任务损失的实际净变化；收益不足则保留旧版本。
? 若新条目只在其适用查询有益，可限定其参与检索的范围；先用普通规则，失败后才考虑学习。
不先增加复杂图、critic、RL、缓存体系或训练；也不以“保住所有旧检索项”作为成功指标。
受影响检测是成本削减候选；作用必须以终态任务与总成本验证。

## 最强简单对照及其解释能力

B0：冻结旧 bank；它给零写入干扰上界，但必须同时测新查询收益，防止“全部拒绝”获胜。
B1：同48条容量和8000字符，原生追加/替换；再做较小固定容量与相同总字符预算的简单容量策略。
B2：完全去重与语义近重复合并；当前数据只排除了完全重复，未排除语义冗余。
B3：简单单条 utility 门槛、最近使用/LRU、source成功或适用性门槛；阈值仅在独立开发数据选。
B4：普通 OSL-MR/Mixed-Score 或 OAS 式 utility/伤害阈值，输入相同观察与历史。
B5：查询感知的直接重检索/重新排序、简单每类保留名额；它们可能足以修复所有暴露竞争。
B6：按原query缓存旧snapshot，可机械保持原query暴露；只在原query上保持不是新算法。
后续必须覆盖新的相关查询/真实continuation，允许新事实更优或落选旧事实冗余。
稳定 IDF 是重要普通对照，但**本 probe 是 typed rank + 字符打包，不存在 corpus-IDF 漂移**。
因此稳定 IDF 不能解释这里的数值；将来换 BM25 bank 必须额外比较冻结 IDF/avgdl。
固定容量与完全去重已在自然实现中存在，仍不意味着候选击败了更好的容量/去重基线。
以上仅界定对照；本轮没有运行这些策略的任务效果比较。

## 最小决定性实验与停止规则

阶段0：从已定位 exposure drop 中固定最多4个更新、各2个旧查询，保留相应actor实际前缀。
先确认公共状态可复位、无跨stage变化、旧bank下旧任务能完成，以及新内容的观测范围没有被夸大。
比较旧bank、新bank、简单去重/utility门槛和容量控制；每臂同模型、前缀、工具、解码与预算。
至多8个病例×4臂的一次continuation用于资格；若输出随机性足以改变判断再安排成对重复。
按更新/任务族汇总，报告原生成功、旧损失、新收益、模型/工具token和回放成本。
不得只评价检索重合率、单步动作正确率或 schema 被看到；所有新经验抽取成本计入总账。
若没有至少两处可重现的“内容仍有效但写入导致旧任务失效”，停止方法投资。
若影响都可由语义去重、固定容量、普通utility门槛或查询重排消除，停止独立机制主张。
若门控只是冻结旧bank，或旧任务获益抵不过新任务机会损失/回放费用，也停止。
若真实作用只是已有 stage/missing-column 修订，则归入已有状态管理，不包装新外部性。

? 可证伪预测：在同一容量和总预算下，针对受影响旧查询的回放准入，相比简单utility门槛，
能减少旧任务回退而保留更多新任务收益；受影响检测比全旧任务回放便宜。
当前没有证据支持该预测成立；不请求新GPU/模型预算，先由root选择少数固定前缀。

## 可行性和交付边界

E 数据和CPU原生检索接口可用；冻结版本、输入、结果与5篇方法阅读范围已存本lane。
? 尚缺自然终态因果损害、新经验独立语义资格、可复位actor前缀及强简单基线胜负。
未读 reserved/confirmatory 任务内容；未改主仓库、冻结实验或其他lane。
本轮结论是有真实数据入口的待验证方向，不是已确认新颖性、已完成优化题或性能提升。

供根归档的公开最小重放输入：`public-replay-inputs.json`，仅40题public prompt/bank及initial snapshot。
SHA-256：`f7a6c30d57dd24dbc44a6ce37973232ba87f496c426d8242af6a42e1e8f251cd`；不包含actions、labels、终态评分或未用原字段。
