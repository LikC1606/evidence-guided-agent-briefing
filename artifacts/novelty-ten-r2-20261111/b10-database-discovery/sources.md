# B10 来源、版本与实际阅读范围

读取日期2026-11-11。4篇原始方法正文，另1篇摘要；未把下载全文等同全文精读。
线上SQLens/MRSQLGen读取超时后，实际读取B06已保存的公开论文正文缓存。
复用路径、body SHA256与metadata路径在 reused-source-provenance.json；未改B06文件。
检索仅发送通用公开研究词；search-plan.json与.deep-research保存发现和失败。
DuckDuckGo挑战、arXiv API超时/429不证明没有近邻；本轮没有进行无穷追索。

## S1 SQLens：最强直接近邻

- 题名：SQLens: An End-to-End Framework for Error Detection and Correction in Text-to-SQL。
- 原URL：https://arxiv.org/pdf/2506.04494 。缓存PDF自报arXiv2506.04494v1，4 Jun 2025；不外推后版。
- 已有缓存content_hash：a22483c1ed0a6802e9709d5337e72cd92f8006804ce3807f588d8ea56167446f。
- 原快照：89fd919e32a4f6e29f62a42f067c328a775b6d3277dcc93225a41988e0be4d24。
- 本lane实读：§3.1–3.4，p.4–6，缓存行170–405；附录B相关DB信号及表7起始p.14–16，行1200–1420。
- §3.2原句：“carefully crafted signals”；包括数据库查询计划、schema/meta-data与LLM对NL/SQL的联合理解。
- §3.4原句：“the final revised query and the original are both evaluated by an LLM-based SQL Auditor”。
- 附录B原句：“Incorrect filter in subquery signal detects the problematic filtering in a subquery.” 实际规则针对column=(SELECT...)返回多行。
- 附录B原句：“Incorrect GROUP BY signal detects any standalone GROUP BY clause without accompanying aggregate functions”。
- 限定：其具体这两条规则不等于已实现所有粒度/名称捕获检查；但整个NL语义诊断框架直接覆盖宽问题。
- 本lane未读完整训练实现、全部提示、后续版本，也没运行其系统；不能宣称SQLens在q36必然失败。

## S2 MRSQLGen：通用变形验证已重叠

- 题名：Validating LLM-Generated SQL Queries through Metamorphic Prompting。
- 作者：Li Lin, Qinglin Zhu, Jintai Hong, Chong Wang, Yang Liu, Rongxin Wu。
- 版本：Proc. ACM Softw. Eng.3, FSE, Article FSE019，July2026。
- 原URL：https://matafeiyanll.github.io/paper/FSE26-MRSQLGen.pdf 。
- 缓存content_hash：a5ce1352d8078d6c7b4af456336ec782a3d6327ca4e123060d9ff6cc75241715。
- 原快照：bf8ec7c3bb9f9b9dd2bee8f25f5ca37a7eef763f434e73788b7a9788f7308dc7。
- 本lane实读：§5.3–6，p.14–15/16开头，缓存行875–1000。
- 原句：“we design 26 targeted metamorphic rules”；四类含Intent Perturbation/Reversal、Logical Decomposition、Constraint Explicitization、Error-Type Reflection。
- 原句：“Complex or compound prompts are rewritten into step-by-step instructions ... filtering, grouping, or joining.”
- §6原句：“A hallucination is flagged only if the proportion of violated relationships exceeds a threshold ... 80%”。
- 对候选的约束：不能声称逻辑分解、限制显式化、结果关系检验是新的。
- 未读本lane全部26条实现、补充材料、训练配置；没有本轮复现检测效果。

## S3 EquiTrace：语义保持优化已有明确正文

- 题名：Building SQL Equivalence Proofs from Query Rewrite Rules。
- 作者：Chunyu Chen, Xinyi Huang, Zhengjie Miao。
- 版本：arXiv2610.30100v1。
- 成功Read URL：https://arxiv.org/html/2610.30100v1 。实际获取对应v1 PDF。
- content_hash：5bdf4b9ccef7eaa527a19edd6d26bc177192514aca350d1b013926f5e60fcbb4。
- snapshot_id：36ad41e82106d45326cfba3ccaadb4a1d9183a53c62e4dac553401b5328384ba。
- 实读：p.1摘要/引言窗口；§2.2–3.5，p.2–4，缓存行170–350及410–470；§4.1 p.4至labels开头行470–495。
- §3.2：“Rule validation can therefore be performed once and reused across many proofs.”
- §3.3：“EquiTrace returns UNKNOWN; failure to find a derivation is not evidence of inequivalence.”
- §3.4：“Each SQL query is parsed and validated against the schema”。
- §3.3 running example明确：EXISTS与JOIN等价依赖右侧uniqueness；删去约束返回UNKNOWN，replay拒绝缺约束证书。
- 正文方法是两输入SQL在schema约束下找共同logical expression；不直接验证自然语言任务意图。
- 解释边界：本例源SQL本来错，证明LIMIT版与源SQL相等仍可能保留错误；这是I，不是论文对q36的实验。
- 未读全部proof gap/消融/数据和代码，未运行EquiTrace；不把其UNKNOWN当失败或不等价。

## S4 SWE-SQL / BIRD-CRITIC：真实issue修复与外部资格来源

- 题名：SWE-SQL: Illuminating LLM Pathways to Solve User SQL Issues in Real-World Applications。
- 版本：arXiv2506.18951v2。
- 成功Read URL：https://arxiv.org/html/2506.18951v2 。实际获取对应v2 PDF。
- content_hash：fcba6a29c72f7cfd16d1e357d15377c29c76ddf5585516453bd39a5da789727e。
- snapshot_id：c38be41be930efc7b2c675d4deb456253d4ce5200ed131c4997912fca4c4f41c。
- 实读：§2–5.1 p.3–5，缓存行295–490；§5.2 p.6，行560–650。未精读表2每个模型数值。
- §2：“corrects the fault while preserving the user’s intent.”
- §3：StackOverflow issue经意图/错误提取、schema mapping和执行复现；评估需通过该题全部test cases。
- §5.1：“SQL-ACT treats arbitrary SQL commands as actions”。
- §5.2：f-Plan由给定corrected SQL逆向生成，再由只拿problem和plan的teacher执行验证；最终丢弃plan、保留轨迹。
- 约束：SQL修复、可交互轨迹、用户意图、真实issue基准均非空白；可把公开开发数据作为下一步资格材料。
- 未审其公开轨迹/仓库版本/许可原文件，没读隐藏test或标准答案；不能声明它已复现q36机制。

## S5 只读到摘要：不计方法正文

- 题名：Verified LLM-Based Query Rewriting for Microsoft SQL Server。
- Read URL：https://dl.acm.org/doi/pdf/10.14778/3827998.3828074 。下载失败后仅OpenAlex abstract。
- 快照：51898ce2740268bb20da6c4698ab4f4c6b90b00acd34cb392a3b2e03e6c3d98c。
- 摘要称：输入query、最低改进和time budget，以SQL Server optimizer验证语义等价，并用anytime tuning。
- 仅支持存在这一研究方向；实现细节、正确性范围与效果不用于结论。

## L1 本地原始轨迹与CPU证据

- q03/q07/q27/q36路径、SHA256、stage、QUERY数在raw-result.json.input_provenance/statistics。
- public-q36-extract.json.q36记录prompt、12个QUERY receipts、3个原始delivered_advice及两个公开保留schema。
- probe.py只提取上述公开字段；不引用隐藏评估字段/任务答案。读取JSON容器不代表读取其他字段。
- q36出处JSON pointer：receipts[2]/[3]/[4]/[10]/[11]、consultations[1].actor_advice、experience_snapshot.facts中table_schema。
- 内存SQLite仅用源schema，0行数据，EXPLAIN QUERY PLAN四个原查询；4/4相关子查询，限定内层列4/4编译报错。
- 该证据证明引擎字段绑定和原SQL结构；没有复算原数据库的答案、性能、最终任务分数或新agent收益。
