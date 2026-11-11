# B07 原始方法及实际阅读范围

日期2026-11-11。已获取全文不等于逐页读完；正文证据仅限下列定位。
五篇均为作者原始 arXiv 论文；URL 为成功Read返回的原始引用地址。

## S1 ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory

- URL：https://arxiv.org/html/2509.25140v1；实际回退到同版本PDF；首页v1 / 29 Sep 2025。
- 阅读：§3.2 integration，Appendix A.2 implementation（pp.18–19附近），Appendix E limitations；未逐页读实验和其他附录。
- 决定性摘录："newly generated items are directly added without additional pruning"（A.2，lines1584–1590）。
- §3.2，lines274–288：top-k embedding相似检索并注入system instruction，任务结束后构建/追加。
- A.2，lines1527–1531：以task query embedding检索；lines1591–1597：按query/trajectory/items持久保存。
- E，lines1897–1911：简单检索/整合与judge噪声是明确边界；高级forgetting不是已实现功能。
- 碰撞：追加式经验学习已经存在；潜在差别仅是跨其他旧查询的实际写入收益/损害。

## S2 Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory

- URL：https://arxiv.org/pdf/2504.19413；PDF显式v1 / 28 Apr 2025。
- 阅读：§2.1 extraction/update（pp.3–4，lines117–164），Appendix B Algorithm1（p.21，lines1104–1175）。
- 摘录："the system first retrieves the top s semantically similar memories"；然后ADD/UPDATE/DELETE/NOOP（lines149–164）。
- 更新为新事实与相似旧记忆的语义关系判断，包含去重和冲突删除，不可把这些功能当新贡献。
- 本轮未读全套实验/graph variant，不依据未读部分宣称不存在跨查询评估。

## S3 Retain or Consolidate? Budget-Dependent Operator Selection for Language Agent Memory

- URL：https://arxiv.org/html/2607.17545v2；同版PDF首页v2 / 21 Jul 2026。
- 阅读：introduction，formalization，OAS完整方法相关段落，实验设置/结果限制及Supplement相关页。
- 明确scope（lines280–285，p.3附近）："interactions among repeated memory updates are outside the present guarantee"。
- 同段："does not claim to solve query-agnostic background consolidation"。
- OAS（lines487–520）：四动作paired utility离线监督，11维pre-generation features，query-time packing。
- harm阈值（lines570–594）：校准split零观测harm，允许abstain-all；作者明确不是population safety certificate。
- 结果限制（lines145–150）：full-history variant没有超过最强固定策略。
- 实验设置（lines613–623）：所有动作获得同gold evidence以隔离representation，不能把结果算成真实在线检索改进。
- 碰撞：预算感知utility门控、有害替换校准、保留原始材料均已存在。
- 潜在差别：相同有效内容加入persistent bank后对其他旧query的间接影响；原文明确未覆盖repeated updates保证。

## S4 Learning What to Remember: Observability-Safe Memory Retention via Constrained Optimization for Long-Horizon Language Agents

- URL：https://arxiv.org/html/2606.10616；返回PDF显式v6 / 29 Jun 2026，版本以该快照为准。
- 阅读：摘要/introduction，§2.2，§3.1–3.4相关完整段，microbenchmark讨论及EC.7/EC.8交界submodular Remark。
- cache转移（lines292–314）：newcomers与旧cache合并，选保留集，淘汰项只能经延迟代价重新获得。
- reward（lines330–389）：hit、full coverage、storage、miss、reacquisition、stale构成多步目标。
- Mixed-Score（lines428–474）：recency/query overlap/entity/session/speaker及size penalty，部署禁用answer overlap。
- learner（lines482–510）：以per-memory evidence membership为监督，作者承认不严格等价于累积reward。
- 摘录（§2.2，lines149–156）："The corresponding known-coverage objective is monotone submodular"。
- Remark EC.1（lines1800–1816）：known coverage下的greedy保证；plain utility/cost并不自动有knapsack的1−1/e保证；真实coverage不可在线获得。
- 碰撞：长期cache准入/淘汰、forgetting、非未来可见特征学习、submodular coverage均有强先例。
- I 差别：候选关注未被淘汰的有效旧事实因retrieval打包而不可见；不是声称该论文忽略长期影响。
- 未逐页读全部成本sweep/引用或证明；未验证其官方repo许可和可重放成本。

## S5 TRUSTMEM: Learning Trustworthy Memory Consolidation for LLM Agents with Long-Term Memory

- URL：https://arxiv.org/html/2606.25161；返回PDF显式v1 / 23 Jun 2026。
- 阅读：introduction自然错误示例，§3.1–3.3完整相关段，Limitations，附录transition verifier prompt。
- 自然错误（lines26–38，82–110）：Mem1/Mem-T真实输出出现corruption/omission/hallucination；这是内容错误，不是正确新增导致竞争的证据。
- verifier输入（§3.2，lines264–272）："current chunk, the generated memory-editing actions, and the memory entries touched or retrieved by these actions"。
- preservation（lines269–271）检查旧信息未被无故删除或扭曲；不能误称它完全不保旧知识。
- task reward（lines250–254、285–287）：终态memory由fixed retriever与answerer评估，多粒度训练确实含下游任务reward。
- 附录prompt（lines1155–1180）：只根据给定chunk/pre/post/touched actions判断。
- Limitations（lines945–950）：作者主要强调text-only边界；“未检测检索竞争”是本报告的机制推断，不是作者自述实验失败。
- 碰撞：逐transition学习和faithfulness/preservation监督已存在；候选须证明内容均合法时仍有间接task harm。

## 本地证据与 provenance

- 实际probe版本：`pilot-v11-ordered-fixes-20261025/source/scripts/experience_memory.py`，SHA256 `8ee6f8cf113ebb873ea41865542e31407081ca2cfc7e6c0256cd4af88ec0c0fd`。
- 实际read：初始化/容量退休、snapshot排序/打包、_append/_host_extract、to_dict；精确initial brief intent来自该冻结collaboration_agent.py与domain代码。
- `_host_extract`跳过相同typed knowledge；`_retire_excess`先stale再较旧current；满bank非无限追加。
- 仅public task、memory与experience_retrieved；JSON解析整文件是为访问白名单字段，不检查/使用任务终态标签。
- 早期定位时读过repo ScienceWorld source-summary（官方训练expert、非自然模型写入）与FIRE历史报告（fixed source bank、非写入前后比较），未把其负结果充作本候选自然损害。
- 历史SciCode memory仅作路径/格式定位；没有用于probe，不读取其原始hidden tests。
- 五篇Read返回的body_path/content_hash/snapshot_id分别保存在对应同名JSON；下面另有machine-readable `source-provenance.json`。
- search初批3条，后续2条追查学习/retention；DuckDuckGo challenge、arXiv timeout已保存。搜索命中不充作正文证据。
- 未完成全领域优先权/官方代码许可/权威题库查重，因此仅能NEEDS_EVIDENCE。
