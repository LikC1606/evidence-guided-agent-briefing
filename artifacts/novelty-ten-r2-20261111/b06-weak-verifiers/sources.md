# B06 来源与真实阅读范围

读取日期：2026-11-11，mixed source policy；检索词均为公开通用研究词。
正文来源3篇；全文取回不等于全文精读。以下结论只覆盖列出的段落。
检索正文缓存保留本lane `.deep-research/sources/`；未将snippet当方法证据。

## S1 ReasoningBank：无真值经验和噪声稳健的边界

- 题名：ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory。
- 版本：arXiv:2509.25140v2，PDF首页16 Mar 2026。
- 成功读取URL：https://arxiv.org/html/2509.25140v2 。实际回退到对应v2 PDF。
- SHA256：`41abbbdb564d3dec3fd21fd1fdf4c80efa94069a8e180eac9e0a9bfbaff070a3`。
- 快照ID：`fc1674a974d00fe2dc6927afee5666ecf8863bbaabf3f977b836e7d921f89535`。
- 实读：§3.1–3.3，p.4–6；p.11/Fig.8及解释段；未审完整提示附录或官方运行代码。
- 方法正文行248–310：部署时无真值，judge为轨迹给success/failure，再按结果抽取不同经验。
- 原句：“we adopt an LLM-as-a-judge ... to label outcomes as success or failure ... without any ground-truth reference.”
- p.11行1130–1154：WebArena-Shopping原judge准确率72.7%，用标签随机翻转模拟不同验证准确率。
- 原句：“a 90% accurate verifier is simulated by using the correct (ground-truth) label 90% of the time and the incorrect (flipped) label 10% of the time.”
- 界限：不能从该实验推出SQL关系适用性或家族集中误验的稳健性；也不能反称作者方法对此必然失败。

## S2 MRSQLGen：最直接近邻与自然失败分析

- 题名：Validating LLM-Generated SQL Queries through Metamorphic Prompting。
- 作者：Li Lin, Qinglin Zhu, Jintai Hong, Chong Wang, Yang Liu, Rongxin Wu。
- 版本：Proc. ACM Softw. Eng. 3, FSE, Article FSE019，July 2026，作者公开PDF。
- 成功读取URL：https://matafeiyanll.github.io/paper/FSE26-MRSQLGen.pdf 。
- SHA256：`a5ce1352d8078d6c7b4af456336ec782a3d6327ca4e123060d9ff6cc75241715`。
- 快照ID：`bf8ec7c3bb9f9b9dd2bee8f25f5ca37a7eef763f434e73788b7a9788f7308dc7`。
- 实读：§4.3、§5.1–5.3、Table2、§6，p.12–15；§7.2–7.3相关解释及§8.1–8.2，p.17–19。
- §5.3行909起：26条规则分为intent perturbation/reversal、logical decomposition、constraint explicitization、error-type reflection。
- §6行970–987：用结果关系比较，违反比例超过80%时标记hallucination；不是所有不一致都算失败。
- 原句：“A hallucination is flagged only if the proportion of violated relationships exceeds a threshold, which our experiments identify as 80%”。
- §8.2行1381起：100个随机失败案例，类型检索错会FN；变形SQL引入新hallucination会FP。
- 原句：“the auxiliary LLM may introduce new hallucinations during metamorphic query generation ... lead to false positives.”
- 原文没有给这两类的数量占比；本lane没有重新标注这100个案例。
- §8.1 Table5：额外tokens/latency已计；本lane不将“检查更少”自动写成净收益。
- 初读ACM DOI PDF仅获得OpenAlex摘要，URL：https://dl.acm.org/doi/pdf/10.1145/3797146 。方法结论依据后来成功取回的作者全文。
- 未读：全部26条supplement规则、完整输入/输出数据、真实调用主链和完整论文复现实验。

## S3 SQLens：相关信号、健康误改和保留原查询已有先例

- 题名：SQLens: An End-to-End Framework for Error Detection and Correction in Text-to-SQL。
- 版本：本次成功读的未版本化URL，PDF自报arXiv:2506.04494v1，4 Jun 2025；不外推后续版本。
- 成功读取URL：https://arxiv.org/pdf/2506.04494 。
- SHA256：`a22483c1ed0a6802e9709d5337e72cd92f8006804ce3807f588d8ea56167446f`。
- 快照ID：`89fd919e32a4f6e29f62a42f067c328a775b6d3277dcc93225a41988e0be4d24`。
- 实读：§3.1–3.4，p.4–6；§4.1–4.2，p.7；Appendix C数据库信号相关项p.14。
- §3.3行279–308：“learns their accuracies and correlations to better approximate ground truth”。
- §3.4行360起：“the final revised query and the original are both evaluated by an LLM-based SQL Auditor”。
- §4.1行455起：报告Nfix、Nbreak、Nnet=Nfix−Nbreak；混合正确/错误输入下评估。
- Appendix C行1240–1255：“false positives when the PK/FK relationships are not fully documented”；“false positives when an empty predicate is intentional”。
- 对本lane的约束：相关性校准、健康控制、保留原查询、空结果适用性都不能声称首创。
- 未读：完整所有提示、训练实现、五折划分代码；没有本轮复现SQLens效果。
- alphaXiv页面包含AI Overview，未将其中AI概述当原始方法证据，后续结论均以PDF为准。

## C1 公开MRSQLGen代码和probe

- 读取分支：main，2026-11-11抓取；GitHub tree API rate limited，未取得commit SHA。
- 因此文件内容身份由本地SHA256冻结，不宣称与论文实验版本完全相同。
- 4个实际读完并用于probe的源URL/文件哈希见 `code-provenance.json`。
- `BasicMRChecker._check_select_result` 行18–21：任一执行error返回字符串 `error`。
- `BugDetector.check_bug` 行74–103：只有bool计入effective，最终以count/threshold/effective返回未检出标志。
- 公开函数文档把True定义为hallucination存在，False只是未检出；没有“认证语义正确”承诺。
- 本lane没有检查完整下游接受逻辑，不把零有效返回False定性为已证实系统故障。
- `probe.py`只移除包相对import，实际执行原类和factory，使用一次性SQLite；输入/代码SHA256和全部输出见raw。
- 三个零有效边界输入均未检出；六个APIcase全部是本lane构造，不能充当自然任务效果。

## 本地材料与停止原因

- 读第一轮A02/A06报告以去重；未把其提案当外部已实现方法。
- 读 `docs/database-experience-benchmark.md` 的相关开发记录；q03/q07仅报告级，不用作原始prompt证据。
- 7B36 host改写更正按共享合同接受，本lane未重做此审计或调用确认集。
- 两次宽分支未形成新算法证据后停止扩展，转读MRSQLGen明确局限和公开代码。
- 检索3+3条，DuckDuckGo挑战/arXiv API超时不等于无近邻；3篇正文足以淘汰宽主张，但不能证明窄改进优先权。
