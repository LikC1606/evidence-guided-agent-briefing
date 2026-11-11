# P01 原始证据、范围与碰撞

E=本lane实际读到原文；I=机制推断；?=未检验。全文获取不等于通读。

## S1 STALE / CUPMEM

- 成功Read URL：https://arxiv.org/html/2605.06527v1（回退同版PDF，v1 7 May 2026）。
- 本lane读：introduction TypeII例与任务定义，§4.4/§5 CUPMEM，Appendix A scope/data limitations。
- body L130–165、L568–650、L830–852；元数据 `stale.json`，hash d505284cc33e843b27d64fd3d7ed0cd6e96833fd397dc2dd987994fcd6965ce3。
- §5：“KEEP, STALE, REPLACE, UNKNOWN”；topology-triggered affected region search与authorized readout均已有。
- §4.4直接诊断新旧证据均可检索却行为未更新；不能把“retrieval≠action”当新发现。
- Appendix A：单conflict pair、LLM生成并人工验证；不称自然工具轨迹或一般非平稳环境结果。
- I 该方法更新belief状态，不直接给出实际被执行probe对两候选解释的残余证据；不是全文不存在该能力证明。

## S2 StateAuditor

- 题名：When Memory Updates but Behavior Does Not: Repairing Implicit Stale Dependencies in Personalized Agent Responses。
- URL：https://arxiv.org/abs/2608.01619；PDF v1，元数据 `stateauditor.json`。
- 本lane读L229–310、L310–383相关dependency/transition/typed repair，L445–480设置，L810–842成本/限制。
- hash 8c3a1581651103ffd4e99207a601b199e3359b7b570f638daa2102d09a87ccb9。
- 定位L235–242：“Dep(d) is a counterfactual definition, not a direct observable”；运行时是LLM consistency判断而非state intervention。
- L354–364：引用匹配+chronology验证；L377–383：material STALE repair，UNKNOWN verify。
- L830–837：verified只表示provenance/chronology，路径仍可能语义错误，hard set未带来accuracy gain。
- E 依赖推断、有效/过时/未知状态和按需修复均有强近邻；不能换工具领域就假称新概念。
- 未读完全部表格/补充材料或复现训练，成本/效果不作本方案预算保证。

## S3 PLANFENCE

- 题名：Fresh Memory, Stale Plans: Dependency-Scoped Validation for Distributed LLM-Agent Memory。
- 原成功Read URL：https://arxiv.org/html/2609.03340v1；由root取得原始快照，本lane直接读相同PDF提取文本。
- 快照 `shared/root-research/.deep-research/sources/REF-E8617E098479E9C9/26aab4b9f6fd6a29bd07a48fd97554b0a76e4311dbbc75eed65334f39d69a358.txt`。
- 实读L120–210、L262–330、L793–829；完整获取不等于通读其网络实验。
- §3.2 L267–269：“tool wrapper declares D(a)”且属application code，不是generated prose。
- §4 L303–325：exact parents、owner heads、一次refresh/replan、再验或block。
- §6 L813–817：明确不覆盖inferred dependencies、semantic merging及私有推理。
- E 标准依赖/版本gate、旧plan不能靠fresh memory自动变新，已直接碰撞初版。

## S4–S6 先前本agent已读的直接记忆方法，本轮复用边界

- OAS：https://arxiv.org/html/2607.17545v2，formalization L280–285；此前B07已实读query-time packing、four-action utility和harm校准。repeated updates不在当前guarantee。
- OSL-MR：https://arxiv.org/html/2606.10616，实际v6，§3.1–3.4与Remark EC.1；长期cache、延迟miss/reacquisition/stale以及submodular coverage不能当新机制。
- TrustMem：https://arxiv.org/html/2606.25161，v1，§3.2 L264–272；touched/retrieved局部transition的coverage/preservation/faithfulness及终态task reward已实现。
- 实际范围、hash和正文元数据在旧B07 sources.md/source-provenance.json，本轮未再次冒称新阅读。
- 强简单控制含冻结bank、exact-query snapshot cache、去重、容量、utility门槛；本轮不能因加入“依赖”而删去。

## 同行自然证据与未核验边界

- P02具名提供q18实际建议a与执行a'差异，已读其proposal；原日志/更多健康改写由P02/P03核查。
- P03具名提供q07成功观察矛盾与q36单位错误，已读其proposal及回应；本lane未独立重放DB或计算真实答案。
- 所以本lane将其记作“同行已定位的开发资格”，不声称已证task因果损害。
- 初始Skill-Pro OpenReview read只获得browser challenge（7行）；不计正文方法，禁止据此判断新颖性。
- 另有MRSQLGen/SQLens、VMAO与verification-aware planning近邻待专门核验；P03/P02负责正文接力。
- 传统semantic query caching的coverage/remainder query是明确反方，本轮若读未完将保持UNKNOWN。

## S7 经典强控制：Semantic Data Caching and Replacement

- Dar/Franklin/Jonsson/Srivastava/Tan，VLDB1996，URL：https://www.vldb.org/conf/1996/P330.PDF 。
- 本lane实读§2.1.2 L229–253、§2.4 L330–358、§3.1 L359–400；摘要亦读，非全篇精读。
- 原文以constraint formula描述缓存region；probe为Q∧V，remainder为Q∧¬V，不必重新取全query。
- 原文scope L363–368是single-relation selection；不据此宣称后续30年未支持join/aggregate。
- content_hash 2b50f76df172089f78b648d136d6d8d52149edc6438ac5c04068c4101cc83567，元数据semantic-cache.json。
- E 只补残余/coverage不是新思想；候选须测试样本和聚合证据强度、实际跨agent改写的健康/失检队列，给其相同translator。
