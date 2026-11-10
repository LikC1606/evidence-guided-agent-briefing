# A08 sources：原始方法正文与证据边界

读取日：2026-11-11（北京时间）；只把实际读取窗口用于方法证据。
E = 已读原始正文；I = 推断；? = 尚未核验。没有外部效果复现。
下面主比较为五篇；SEAgent 是额外早期排重阅读，SCALAR 为决定性补充碰撞检查。
缓存 body_path 保存完整提取文本，但本轮只阅读这里列出的相关章节/窗口。

## S1 SCOPE

- 标题：From Local Skills to Long-Horizon Web Tasks: Progressive Skill Exploration for LLM Web Agents。
- 成功 Read URL：https://arxiv.org/abs/2611.03116v1 。解析到同版本 PDF。
- 版本/日期：v1，2026-11-02；提取 99,912 字符、2,325 行、未截断。
- 快照：7c5247aa1475d74481e76dbb8b83c3b7e17ccdcf8bffd0f04157b4b5d5fc8345。
- body：`.deep-research/sources/REF-104E07DF5E6FFD33/5d709346a127706d51be1720da0434548fd0846d4dae31442ede5d4ea2e4d6a2.txt`。
- 阅读：§3.1–3.4（lines249–348，pp3–5）、Appendix C 部分（1307–1321）、预算表（1677–1704）、SELECT/INTERVENE 提示（1833–1898）、Limitations（1946–1953，p24）。
- 重合原句，§3.2：“In the next rollout, this skill chain is invoked to restore the environment to the frontier state s⋆”。
- 已有机制原句，§3.2：“we maintain a visitation count for each frontier state and prompt the LLM to downweight frequently visited states”。
- 已有鲁棒执行：从原始标识提取元素名称，并在当前 AXTree/HTML grounding。
- 剩余限制原句，Appendix I：“a small number of previously acquired skills may still become inapplicable under changed Web contexts.”
- 成本定位：Table7 附近写 “The total number of rollout attempts is matched between RFT and SCOPE.”
- I：attempts 对齐不证明 true frontier exposure 或总 token/tool cost 对齐；未声称其实际成本有不公平。

## S2 CAMA

- 标题：Beyond Memory Majority: Latent-Source Reasoning for Multi-Agent Memory Arbitration。
- 成功 Read URL：https://arxiv.org/abs/2608.19701v1 。解析到同版本 PDF。
- 版本/日期：v1，2026-08-20；78,293 字符、2,573 行、未截断。
- 快照：3558769b12a200570611998dccd550a0db7622a398f7e7d2860af98956594b18。
- body：`.deep-research/sources/REF-869A19CF4D51621D/1404b1a017131499b14754ec37c0734965d201593338fed83674bc19e58b1ad0.txt`。
- 阅读：问题与摘要；Query-Conditioned Evidence Decoupling、Factor-Level Arbitration、Active Independent-Evidence Recovery、optimization（lines270–630，pp3–5）。
- 重合：effective independent evidence、source reliability、有限 recovery budget、Expand/Trace/Stop。
- 原句，Active Recovery：“We formulate recovery as a finite-horizon sequential decision process over the memory store”。
- 原句，Expand：“This action recovers independent evidence that may be missing from the current retrieval view.”
- 方程定义：C(t+1)=C(t)∪Retrieve(q′,M;Kadd)，Trace 跟记录的 parent edge。
- 剩余对象差异 E：读到的动作是检索/追源，没有执行新环境行为来建立程序技能。
- 边界：这不证明其框架不能扩展到新经验，也不证明 A08 调度有新意。

## S3 SKILL.nb

- 标题：SKILL.nb: Selective Formalization and Gated Execution for Durable Agent Workflows。
- 成功 Read URL：https://arxiv.org/abs/2606.08049v1 。解析到同版本 PDF。
- 版本/日期：v1，2026-06-06；115,077 字符、2,223 行、未截断。
- 快照：13fa356115a07bf9de6df3ec7fb79bf9a5b5e0da3e753f8643bde7c0440a2b0a。
- body：`.deep-research/sources/REF-11DA002279AFBE9E/5bece02de4e794afd1d78824ee3a5fe9098ecb35aa05173c51ec355263629ca3.txt`。
- 阅读：§3.1–3.4（lines175–388，pp4–6）；复验协议定位（1774–1779，非完整附录审查）。
- 重合：creation/formalization 支持计数，accepted repair 次数及 token-weighted burden，demotion/retirement，Wilson upper bound 与 group thresholds。
- 原句，§3.2：“The full objective is not directly solved, since lifecycle actions change future repository state, trace distributions, and maintenance opportunities.”
- 原句，§3.3：“runtime effects of suppressed actions are not reliably counterfactually observed”。
- §3.4 已有本地 repair 与 C_i→P_i→I_i 的回退，不得把失败恢复当新贡献。
- 协议：成功 frozen artifacts 进行三次 independent resets；后续失败者进入 bounded repair。
- 剩余范围 E：实现优化 replay-supported lifecycle threshold；I：未见本轮候选的 shared-downstream acquisition budget 规则，但不是全篇不存在性证明。

## S4 SCALAR（决定性追加近邻）

- 标题：SCALAR: Learning and Composing Skills through LLM Guided Symbolic Planning and Deep RL Grounding。
- 成功 Read URL：https://arxiv.org/html/2603.09036v1 。
- 版本/日期：v1，2026-03-10；本 lane 在线提取119,884字符、6,008行、未截断。
- 快照：d476462ebce6250440299b257f39b4ca75234365a31996b7d1ba4463fba95649。
- body：`.deep-research/sources/REF-5B4F5A503607BF01/e116852c969d7d8f3fb973a291045d4cc816a73dbe5976cc61b4b77605a7b0de.txt`。
- 阅读：§4.3、Algorithm2、§5.2/5.3、Appendix B.2/B.3.1/B.3.2 和 limitations 相关窗口。
- 先从 A04 缓存读相关窗口，后成功在线 Read；没有写入 A04/A02 lane。
- Frontier Checkpointing 原句：“saving the environment state s* when preconditions first hold”，以 α_reset 重置。
- 原句：“Frontier Checkpointing assumes the ability to serialize and restore environment state”。
- 已有联合训练：“Rather than freezing prerequisite policies, joint updates prevent catastrophic forgetting.”
- B.3.2（本 lane lines2692–2738）：α_grad 是推进下个技能前提的成功率，比较0.1–0.5。
- 决定性原句：“The optimal threshold depends on where the bottleneck lies.”
- 机制分析区分目标技能瓶颈与 prerequisite quality；磨先决技能可经 positioning/health 改善后续战斗。
- B.3.1（lines2596–2691）：测量 conditioned-on-reaching success、target frames；极高 reset 报告12–18% train-eval gap。
- 不能把“目标曝光不足”“复验/拓展取舍”“毕业阈值”包装为 A08 原创。
- 剩余限制：无原生 serialization 的设置仍需额外机制；固定技能顺序与 checkpoint 泛化限制已有明确讨论。
- 文内存在30%毕业描述与D.4 80%描述不一致；本报告只用阈值存在及B.3.2取舍，不推断其准确默认值。

## S5 MemSkill

- 标题：MemSkill: Learning and Evolving Memory Skills for Self-Evolving Agents。
- 成功 Read URL：https://arxiv.org/pdf/2602.02474 。实际 PDF 标记v3，2026-11-06。
- v3身份链接出现在读到的PDF：https://arxiv.org/abs/2602.02474v3 。引用以成功Read URL为准。
- 123,460字符、3,115行、未截断；快照253438a6a745c28deffde143d8a40d8ad43af3fe62d1d5d388b1e9caf9c91cc5。
- body：`.deep-research/sources/REF-34B8D50352BFAC36/a5cb44aac720fc26733026a7ba87270362cc9d1a2b62aaacbcea45ff5aaa9fd1.txt`。
- 阅读：§3 overview 与§3.3–3.5相关方法（lines385–493，pp4–6），未完整审查效果表。
- 重合原句，§3.4：“we cluster cases (e.g., KMeans) into groups that naturally reflect different query or error types.”
- 接着按低任务表现与重复失败的difficulty score选代表困难案例，designer修技能或新增技能，性能下降可rollback。
- 差异 E：这里的skill是抽取/整理/修剪 memory 的routine；hard-case-driven redesign已经存在。
- I：A08必须在原环境新采集缺失过渡，不能仅换困难案例评分或聚类。

## S6 SEAgent（早期宽泛 curriculum 排重）

- 标题：SEAgent: Self-Evolving Computer Use Agent with Autonomous Learning from Experience。
- 成功 Read URL：https://arxiv.org/pdf/2508.04700 。实际PDF v2，2025-08-12。
- 84,163字符、1,749行、未截断；快照6cb2771129f0d740ff68b1a64e8f8f60c651cb34fb81fa6cb6f16d3617d049a5。
- body：`.deep-research/sources/REF-3728F881C9D8661E/df275c84fc98258366c4f0aaa1f1a29f06aa79b0f9267567c1f92cc8b4748ae1.txt`。
- 阅读：§3/3.1（lines155–285，pp3–5）以及limitations（859–874，pp9–10）。
- 自更新软件guidebook、依据step judgments生成更难/更多样任务、从成功/失败训练已存在。
- 原句：“The gradually enriched guidebook U enables Mtask to progressively generate increasingly diverse and challenging tasks in a curriculum learning fashion.”
- 明确限制：奖励仍依赖GUI-Judge而非真实环境信号；本报告未把它计作采集机制的效果依据。

## 读取失败、范围及本地依据

- 初始SEAgent命中alphaXiv页，实际包含AI Overview；没有把它当原始方法证据，随后读取原PDF。
- 初始MemSkill DOI被解析为OpenAlex abstract；仅作导航，随后读取原PDF，不把摘要算正文。
- SCALAR在线读取有一次failed attempt，随后成功HTML；未重复等大型PDF。
- DDG初始数条查询挑战页，其他渠道返回结果；不把挑战页当零命中或方法不存在。
- 读过的EGAB本地文件：paper/novelty-screen-20261111.md、docs/operation-memory.md、docs/egab-action-knowledge-research-20261016.md。
- 本地文档说明来源绑定不是语义验证，已有负结果不变；未从它们推断新采集机制有效。
- 未核验Go-Explore、经典active curriculum/cascading bandit的完整最近邻；这是novelty限制，不是不存在证据。
