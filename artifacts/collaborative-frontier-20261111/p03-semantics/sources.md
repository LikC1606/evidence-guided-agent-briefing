# P03 原文证据与真实阅读范围

E=本轮或前一轮亲自读到的原文；I=推断；?=未验证。未将全文下载等同全文精读。
本轮用deep-research检索公开词，2条query；新取1篇方法全文；另读root共享的2篇缓存指定方法窗口。旧SQL正文范围明确复用。

## S1 Semantic Evaluation for Text-to-SQL with Distilled Test Suites

- 原URL：https://arxiv.org/abs/2010.02840 ，实际读取PDF；未版本化URL，不猜版本。
- Ruiqi Zhong, Tao Yu, Dan Klein；正文题名已核。
- 快照9be6a884010f27c972ba6e59dc52096d336fe9b71b51747553605535ff079687；content hash f5b46b5729425f56912276326cb161604bc38f5cbea24e13d6ea8070ddcf56d6。
- 实读：摘要/引言窗口、§2–4.1，缓存行200–395，p.3–4；未读全部实验、人工验证或代码。
- E：“our objective is to search for a small test suite ... distinguish as many neighbor queries as possible”。
- E：邻居通过改变gold SQL的常数、比较、列名或drop span产生；随机数据库按类型、外键拓扑顺序生成。
- E：目标是比较预测query与gold query在test suite的denotation；gold g明确为输入。
- I：P03初始两世界SQL见证与此强重叠；不能把反例生成当空白。在线残余检查需不依赖不可获得gold，但也不能因此自动声明创新。
- ?：未评其实现是否可直接适配两候选无gold查询，不声称不能适配。

## S2 PLANFENCE / Fresh Memory, Stale Plans

- 原URL：https://arxiv.org/html/2609.03340v1 ，root缓存实际对应PDF。
- content hash26aab4b9f6fd6a29bd07a48fd97554b0a76e4311dbbc75eed65334f39d69a358。
- 缓存：shared/root-research/.deep-research/sources/REF-E8617E098479E9C9/。
- 本轮实读：§4.1–4.3与Algorithm1，缓存行295–365；limitations行805–820。未读全部实验或代码。
- E：tool wrapper声明D(a)，traverse exact parents，owner heads不匹配则fetch/replan一次再检查；不完整则block。
- E：“This dependency contract is part of the trusted computing base”。
- E：limitations：“does not address ... inferred dependencies, semantic merging”。
- I：只是把检验槽放进DAG或action gate没有创新。P03剩余差值必须是actual observation对某槽的部分支持和残余探测，而非版本freshness。

## S3 RAG-Repair / Repairing Tool Calls Using Post-tool Execution Reflection and RAG

- 原URL：https://arxiv.org/pdf/2510.17874 ，未版本化URL不猜版本。
- root缓存hash c2d66efd5ab4246eb0626deb79edf0142f73f2fc9438176b0ceac316074242c6。
- 缓存：shared/root-research/.deep-research/sources/REF-C7FA2B0DC9EBC617/。
- 本轮实读：§4.2行288–302与Limitations行534–577；未读完整算法与实验表，不用于其效果比较。
- E：large-scale pass rate定义为return code0；limitations明确“not the semantic correctness”。
- E：作者小规模人工评价处理语义正确性并讨论等效合法命令。
- I：宽泛执行成功≠目标正确已被明说，不是候选贡献；只把字符串不同当失效也会误伤健康改写。

## S4–S6 旧轮本人已读原始方法，避免重复检索

- SQLens：https://arxiv.org/pdf/2506.04494 ，缓存PDF自报v1；§3.1–3.4、附录B相关信号；DB/LLM信号与原/改query auditor是强直接baseline。
- MRSQLGen：https://matafeiyanll.github.io/paper/FSE26-MRSQLGen.pdf ，FSE2026；§5.3–6；逻辑分解、约束显式化、跨结果关系已有。
- EquiTrace：https://arxiv.org/html/2610.30100v1 ，§2.2–3.5；SQL对SQL等价和约束检查，UNKNOWN不证明不等价。
- 精确旧轮hash/快照/读scope见 /home/lzh/workspace/outputs/research/egab-discovery-ten-r2-20261111/b10-database-discovery/sources.md 。本轮未重新阅读全部这些正文，不新报独立来源数。

## 同行提供但本轮尚未读正文

- P02指出VERIMAP（EACL2026）已有planner生成verification functions、结构化I/O和retry/replan；目前只作为待核近邻，不能据此完整宣称重叠或差异。
- root将安排后续P09近邻复议；P03不把未读消息当方法正文。

## L1 真实本地证据

- q18：/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-18.json 。
- SHA2568b0ab94b8f1a393456cb893329bdf67a8248c0e388b160b2fda6878dfca20e60；只提取prompt、consultations[0:2].reply.message、receipts[3:5]公开交互；保存public-q18-extract.json。
- Q18:O4有额外office/price筛选，结果空；O5原样无筛选sample非空，有7499/74.99及2349/23.49两对。
- I：这些是数值不等及观测ratio100的正面见证，不能证明全表cents意义、总体分布、NULL覆盖或最终答案。
- q07/q36来自上轮已读公开交互；不新增最终分数/因果推断。q36不用作新机制效果样本。

## 同行最后补充：semantic data caching（本轮P03未亲读）

P01提供Dar等VLDB1996 https://www.vldb.org/conf/1996/P330.PDF §2.4/§3.1，称predicate region probe Q∧V/remainder Q∧¬V已实现只补残余。仅作为必须核验与baseline线索，P03不把消息当自己原文阅读；已据此撤回“只补残余”单独创新。
