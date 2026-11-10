# A03 原始来源与阅读范围

研究日期：2026-11-11（Asia/Shanghai）。没有使用搜索摘要证明方法。
以下均已通过 research.py Read 获取完整 PDF 提取文本；实际阅读范围按条列出。
精确抓取时间、最终 PDF URL、内容 hash 和本地 body_path 保留在各 `read-*.json`。
只读取最近方法及相关限制，未逐页阅读全文；不以未发现来证明整篇没有某机制。
arXiv 月份用于标识预印本，不捏造精确提交日。UAC 的读取 URL 未固定版本，应在正式引用前冻结版本。

## 1. SynAct: Synergistic Active Feedback Learning for LLM Agents

- 原始 URL：https://arxiv.org/abs/2610.12651v1
- 精确读取 URL：https://arxiv.org/pdf/2610.12651v1
- 预印本月份/版本：2026-10 / v1；缓存：`read-synact.json`。
- §3 problem setup、§3.1 Acquisition、Limitations；提取文本行290–309、311–361、396–438、779–784。
- 原文：“We capture this contrast with the mutual information I(A; O) between the action at a decision and the rollout’s terminal outcome class.”（307–308）
- 原文：“The expert is available during training only, leaving the agent to operate alone at test time.”（294–295）
- 限制原文：“the consistency gate can miss confidently wrong but behaviorally consistent failures”（782–783）。
- 结论：关键决策上的有限专家 acquisition 已有明确方法；本候选只保留在线异质来源选择的未验证差异。

## 2. Ask Less, Ask Better: Allocating User Attention in Proactive LLM Agents with Interruption Budgets

- 原始 URL：https://arxiv.org/abs/2610.24411v1
- 精确读取 URL：https://arxiv.org/pdf/2610.24411v1
- 月份/版本：2026-10 / v1；缓存：`read-askless.json`。
- §4 Memory-Guided Review Agent（357–445），baselines（558–574），Limitations（967–993）。
- 原文：“MGR … uses self-review and persistent memory to choose which questions to ask.”（361–363）
- Figure 2 原文：“Approve ask as proposed / Substitute ask a clearer one / Block use memory or tools”（432–437）。
- 限制原文：“Future evaluations can test how budgets transfer to users with different knowledge and communication styles.”（976–978）
- 结论：已有预算、问题替换、历史检查以及工具替代；不能声称此工作没有来源替代行为。

## 3. Ask or Assume? Uncertainty-Aware Clarification-Seeking in Coding Agents

- 原始 URL：https://arxiv.org/abs/2603.26233v3
- 精确读取 URL：https://arxiv.org/pdf/2603.26233v3
- 首发月份/读取版本：2026-03 / v3；缓存：`read-askassume.json`。
- §3.3 Task Design（292–338）、multi-agent 方法（345–365）、Limitations（553–596）。
- 原文：“a simulated user who possesses the fully specified issue”（314–316）。
- 原文：“The Intent Agent monitors the state history at each turn to determine if the user’s intent or repository context contains missing information.”（357–359）
- 限制原文：“unnaturally cooperative and failing to reflect the nuance and variance of real human users”（563–565）。
- 结论：独立缺失信息检测器及主执行器分工已有；不能把多加一个 question agent 当创新。

## 4. Structured Uncertainty guided Clarification for LLM Agents

- 原始读取请求：https://arxiv.org/html/2511.08798v2
- 最终精确读取 URL：https://arxiv.org/pdf/2511.08798v2
- 首发月份/版本：2025-11 / v2；缓存：`read-structured.json`。
- 摘要；§4 EVPI/成本与§5 SAGE-Agent（595–718）；Limitations（1225–1238）；附录C.1.2（2300–2328）。
- 原文：“For question q targeting A(q), we compute EVPI by simulating perfect resolution”（692–694）。
- 原文：“User responses are treated as constraint updates on parameter domains”（636–637）。
- 附录原文：“The user simulator U maintains access to the true intention I and background knowledge K … clarification (if answerable from K, I)”（2305–2314）。
- 限制原文：“Our approach assumes access to tool descriptions that can be used to augment tool schemas.”（1226–1227）
- 结论：工具域 grounding、问题选择与重复惩罚均已存在；模拟器已有可回答性限制。
- 剩余差异仅限多来源及访问变化下的联合决策，不能概括为该文假设用户无所不知。

## 5. Uncertainty-Aware Clarification in LLM Agents with Information Gain

- 原始读取请求：https://arxiv.org/html/2606.03135
- 最终精确读取 URL：https://arxiv.org/pdf/2606.03135
- 月份：2026-06；读取 URL 未固定版本；缓存：`read-uac.json`。
- 读取§3.1–3.3（175–280）、Strict User Simulator（339–351）、附录6.3.4（1448–1484）。
- 原文：“we … train a clarifier to propose questions that are expected to reduce uncertainty about the user’s latent goal G*”（246–250）。
- 式(1)显式使用回答分布 `P(A | Q,x)`（258–266）；非信息回答可包含在一般定义中。
- 原文：“our strict simulator reveals task-specific information only when the question Qt is specific and relevant.”（347–348）
- 附录原文：“Do not invent details that are not in the instruction; if something is unknown, say you do not remember it.”（1468）
- 结论：EIG、精确问题学习、严格模拟器以及无信息回答问题均已有；可回答性概率不是新理论。

## 本地直接证据

- 冻结访问协议：`/home/lzh/workspace/projects/agents/research/egab/scripts/benchmark_alfworld.py:344`。
- public evidence pack 的投影范围：同文件612–655；该函数的注释明确旧冻结 campaign 没有它。
- 自然案例：`artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run/pick_and_place-control-04--notice_tail.json`。
- 两个 campaign 的216份 receipt 及各自 SHA256 完整列于 `raw-result.json.input_sha256`。
- 脚本结果为描述性词面审计；没有语义真值标注、没有来源干预或新任务收益测量。

## 检索范围与剩余边界

- 完成三条初始查询；`search-result.json` 保留成功结果和 DDG challenge 等失败记录。
- UAC 曾等待后成功读取，未将等待失败当作“没有相关研究”。
- 没有继续扩展 active sensor acquisition、expert routing 全文检索；全局 novelty 尚未确立。
- 这里保留的是明确设定与可淘汰机制，而不是“文献中不存在”的结论。
