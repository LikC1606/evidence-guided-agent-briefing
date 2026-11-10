# a04 原始来源与实际阅读范围

日期：2026-11-11（本地时区）；工具抓取 UTC 2026-11-10。E=已读正文，I=推断，?=未证。
只列五个直接近邻与一处本地实现。全文获取不等于逐页精读；以下逐项限定实际读取段落。

## S1 STRATA

- 标题：STRATA: Self-Maintaining Structured Experience Graphs for Self-Evolving Language Agents。
- 原始及本轮读取 URL：https://arxiv.org/pdf/2610.19386v1
- 版本/日期：v1，PDF 印刷 14 Oct 2026。
- 获取：19 页原始 PDF，全文提取 73,407 字符，未截断；本轮读引言、检索/反思、contrast 方法、结论限定。
- 本地快照：`.deep-research/sources/REF-1DAC2BC3EBB6BEF6/fcc7f62693f22529a5f13a18b3221bf253bc6280264c5407f6ae05a3a187321b.txt`
- 定位：pp.1–2 / lines 99–124，实际负迁移描述。
- 摘录：“on ScienceWorld a production agent’s native flat memory scores −100 on a task family that a memoryless agent solves outright.”
- 定位：p.4 / lines 456–475，Contrast Edges against Negative Transfer。
- 重叠摘录：“instantiated by rule over a fixed lexicon of opposite operator pairs, {heat, cool} and {create, delete}.”
- 定位：p.10 / lines 989–998，结论未解问题。
- 缺口摘录：“recovering opposition without a predefined vocabulary would make the mechanism general rather than domain-fitted.”
- 边界：此处是相反操作误检索，不证明两条各自正确经验组合时失败。

## S2 SCALAR

- 标题：SCALAR: Learning and Composing Skills through LLM Guided Symbolic Planning and Deep RL Grounding。
- 原始身份 URL：https://arxiv.org/html/2603.09036v1
- 本轮实际读取缓存：[scalar.html](/home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a02-auto-abstraction/scalar.html)
- 版本/日期：v1，HTML 文本显示 10 Mar 2026。
- 获取：缓存 HTML 被本轮工具重新提取为 111,663 字符、4,923 行，未截断；不是重新在线验证版本。
- 本轮读 §3.2、§4.2–4.3、§5.5、结论、Appendix B.5 和 D.2 的相关窗口。
- 快照：`.deep-research/sources/REF-A1A7C4B6D37C5491/b983d30147fef99f7dafec514d14bfccf167e6ee4a136d44acedf9107e377a4f.txt`
- 定位：§4.2 / lines 935–959。
- 重叠摘录：“A STRIPS planner computes a sequence of already-trained skills that achieves this.”
- 定位：§4.3 / lines 1020–1070。
- 重叠摘录：“an earlier skill’s advantage includes future rewards from subsequent skills in the composition.”
- 定位：Appendix D.2 / lines 3022–3067，临时效果和资源需求替代。
- 摘录：“This ensures the frontier reflects persistent capabilities rather than transient intermediates.”
- 定位：Appendix B.5 / lines 2777–2787。
- 缺口摘录：“Both FC and TRXL execute skills in a fixed order”。后文给 explore entrance / kill 8 orcs 例。
- 边界：SCALAR 已通过跨技能回报处理部分未符号化状态；不得说它完全忽略接缝质量。

## S3 SPEM

- 标题：SPEM: Structure-Aware Procedural Memory for Efficient Skill Use in LLM Agents。
- 本轮读取 URL：https://arxiv.org/abs/2610.26995 （工具解析为原始 PDF）。
- 版本/日期：PDF 显示 arXiv:2610.26995v1，19 Oct 2026。
- 获取：9 页、40,633 字符，未截断；读摘要、完整方法、DAG 模板效果分析和结论。
- 快照：`.deep-research/sources/REF-A7CAF59272B369AC/56312285a2a718580e414151b04fbe13657908c7f0d446e4dab56971d5cf9d4e.txt`
- 定位：pp.2–3 / lines 190–325，模板检索、state-aware 候选图。
- 重叠摘录：“capturing relevance, state compatibility, semantic relatedness, and available dependency cues.”
- 定位：pp.4–5 / lines 488–527，Trajectory-DAG Extraction。
- 缺口摘录：“Failed template executions only update reliability statistics.”
- 定位：p.7 / lines 762–789，模板命中与 exact-template 分析。
- 摘录：“Among template-hit tasks, the success rates are 74.68% and 85.88%, respectively.”
- 边界：这不能证明模板失败来自组合关系，exact-template re-execution 也不是新任务泛化。
- 读取缺口：正文反复引用 supplement A.1–A.5、D；当前获取的 9 页不含这些附录，未冒称读取。

## S4 SkillDAG（决定性近邻）

- 标题：SkillDAG: Self-Evolving Typed Skill Graphs for LLM Skill Selection at Scale。
- 本轮读取 URL：https://arxiv.org/pdf/2606.03056
- PDF 显式版本链接：https://arxiv.org/abs/2606.03056v5
- 版本/日期：读取的 PDF 链接指向 v5；首页写 2026-09-09。不推断这就是 v5 上传时间。
- 获取：20 页、60,231 字符，未截断；读 §3 全部、§4.3–4.4、Limitations、Appendix C–F。
- 快照：`.deep-research/sources/REF-D0DEF9115C124527/443b557795f667a5d2a45086b61f53c4c707a1e2f7de4b7849e45d9208631f44.txt`
- 定位：pp.4–6 / lines 215–357，关系定义、在线编辑与 guardrails。
- 重叠摘录：“an interference pair observable only when both skills are loaded together”。
- 表示边界摘录：“a pair cannot simultaneously carry conflicts_with and a positive surfacing edge”。
- 定位：p.18 / lines 1011–1014，conflict 的执行语义。
- 摘录：“resource contention, contradictory instructions, state contamination, or protocol conflicts. Symmetry holds.”
- 定位：p.19 / lines 1066–1069，Appendix F。
- 摘录：“Edges are unweighted (present or absent); the LLM decides whether to add, remove, or retype an edge based on execution evidence, not statistical accumulation.”
- 定位：p.10 / lines 671–676，Limitations。
- 缺口摘录：“the long-horizon behaviour of single-observation self-evolution remains an open question”。
- 边界：显式图不含条件字段，不代表 LLM 不能从 reason 或上下文理解条件；这正是强基线。

## S5 Compositional Skill Routing / SKILLWEAVER

- 标题：Compositional Skill Routing for LLM Agents: Decompose, Retrieve, and Compose。
- 本轮读取 URL：https://arxiv.org/pdf/2606.18051
- 版本/日期：PDF 显示 arXiv:2606.18051v1，16 Jun 2026。
- 获取：14 页、54,134 字符，未截断；读 §3–4.3、主要结果相关窗口及 Limitations。
- 快照：`.deep-research/sources/REF-B9448AE94472E9F2/cb0d81ac30dc1a9b0b7add8412957e83d085ca63a2b685c020d7f9656b85fec3.txt`
- 定位：pp.3–4 / lines 274–377，联合 relevance/compatibility 目标和 DAG。
- 重叠摘录：“measured via I/O type coercion, category Jaccard, and keyword co-occurrence”。
- 定位：p.10 / lines 1241–1255，Evaluation Scope。
- 缺口摘录：“its isolated evaluation requires compatibility ground-truth annotations not present in our current benchmark.”
- 边界：正文确实提到 pilot execution；本轮未精读 Appendix I，不据主要 retrieval 结果推导组合性能。

## L1 本地只读可行性审计

- [operation_memory.py](/home/lzh/workspace/projects/agents/research/egab/scripts/operation_memory.py:343)
- 实际读 lines 343–431；`select_operation` docstring：“Select at most one full operation.”
- lines 421–425：已有 selected 后其余项 reason=lower_ranked；未实现多条同时选取。
- [operation-memory.md](/home/lzh/workspace/projects/agents/research/egab/docs/operation-memory.md) 仅检查组件边界和当前状态跟踪保证。
- 此审计仅说明现有证据接口，不证明候选机制有效；没有执行代码、写主仓库或运行环境。

## 检索与失败记录

- 首批三条精确查询见 search-plan.json；追加一条 SkillDAG 定向检索后停止扩展。
- SCALAR 查询 OpenAlex 15s timeout；已有缓存原文可读，没有重试。
- SkillDAG 查询 DuckDuckGo challenge；原始 PDF 已直接读到，没有重试。
- 没有以摘要/搜索 snippet 关闭方法判断；未取得的 supplement 保持未读。
- 另预览缓存 Contract2Tool 的引言/问题定义，未用于候选依据，不冒称其全文已读。
