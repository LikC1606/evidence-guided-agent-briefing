# P02 原始来源与实际阅读

E=本lane读到原文；I=推断；?=未验证。下载全文不表示通读。
全部成功Read元数据及hash保留于`research/.deep-research/sources/`；本轮仅3条初始查询。

## S1 Verification-Aware Planning for Multi-Agent Systems (VERIMAP)

- 成功Read URL：https://aclanthology.org/2026.eacl-long.353.pdf 。EACL2026，pp.7528–7546。
- 实读：§2.1–2.4 pp.7529–7530，提取L148–350；Error Analysis及§3.4 p.7534，L830–897；引言局部。
- 原句：“the planner generates VFs by itself and has no access to the unit tests provided by the benchmark”。
- 原句：“For natural language VFs, it issues LLM calls with (executor_output, VF) pairs”。
- §2.4：执行失败后context包含之前结果，有限重试后replan；不是本lane新机制。
- §3.4：必要上游context与Python VF抓到输出错误，说明普通global-context验证是强对照。
- 未读全部实验/附录prompt，未跑作者代码，不使用性能数字。
- REF `REF-4653A1F2D67D36F8`；hash `4dc8818e63ec9fa465121add5ca8a104019663827201512202938ea32c73dc08`。

## S2 Verified Multi-Agent Orchestration: A Plan-Execute-Verify-Replan Framework for Complex Query Resolution (VMAO)

- 成功Read URL：https://arxiv.org/html/2603.11445v1；实际PDF同版本，2026-03-12。
- 实读：§3.3 pp.3–4，L183–312中相关算法/完整性与replan段；Limitations pp.7–8预览，未完整重审实验。
- 原句：“missing aspects, contradictions, and a recommendation (accept/retry/escalate)”。
- 原句：“introduce new queries to address specific missing aspects, or merge results from multiple attempts”。
- E：缺口→新查询、保留旧结果与协作重规划已有。
- E：limitations说completeness不等于accuracy；不把它说成能独立保证事实真。
- REF `REF-87467C0C18DCD263`；hash `d80aa30a0dd3ca955e551dff16bcb6f80e1a2eee60ca8ce5e41cae35f98fe616`。

## S3 Fresh Memory, Stale Plans: Dependency-Scoped Validation for Distributed LLM-Agent Memory (PLANFENCE)

- 成功Read URL：https://arxiv.org/html/2609.03340v1；实际同版本PDF。
- 实读：§3.1–§4方法 pp.4–7，L197–359；§6限制定位L813–816；引言局部。
- 原句：“This declaration belongs to application code rather than generated prose.”（D(a)）
- 原句：“inferred dependencies, semantic merging”（明确不在当前设计范围）。
- E：精确public parents、wrapper dependency scope、owner heads与一次replan均已有。
- I：本lane对实际观察的命题支持范围与版本currency不同，但这不自动成立新颖性。
- 未重审所有系统结果/附录代码，不使用其30流程等效果作为本项目证据。
- REF `REF-E8617E098479E9C9`；hash `26aab4b9f6fd6a29bd07a48fd97554b0a76e4311dbbc75eed65334f39d69a358`。

## D1 真实开发日志

- 路径：`/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-18.json`。
- 实读prompt、consultations[0:2]、actions[3:5]、receipts[3:5]、相应collaboration_events顺序；未执行SQL。
- 建议无WHERE样本；实际动作添加category和price过滤，得空；下一建议重复后才执行原动作并得到NULL/数值样本。
- 具体hash、json pointers、probe成本见raw-result.json。
- E：观测7499/74.99、2349/23.49；I：可反驳全相同，不可推出全表计价语义或比例100。
- 单自然任务；不是新独立重复、不是确认集或因果效果。

## 同行证据与未读边界

- P01提示STALE/CUPMEM与semantic query caching重叠；本lane未读原文，标?，列为后续P05/P09必要查证。
- P03提示MRSQLGen/SQLens/unit-metamorphic重叠；本lane不把其口述当已读方法证据。
- GroundAct正文下载超size限制，未成功读取，不能引用其snippet的性能或机制。
- C3/CAR见上一阶段B09已读证据；本阶段明确不以同prefix credit/replay作为新主张。
