# B05 原始来源、版本与实际阅读范围

2026-11-11。E=读到原始正文；不把抓到全文当全文读完。
本lane新抓三篇正文；另两篇读取前轮缓存原文及provenance，不改写原缓存。
以下共五个最近方法；只比较列出的段落，不宣称方法在全文不存在。

## S1 Memp: Exploring Agent Procedural Memory

- URL：https://arxiv.org/abs/2508.06433v4；实际PDF同版本，页脚2026-04-15。
- 读到：§4.3 pp.6–7，缓存lines755–805，尤其Validation/Adjustment。
- 决定性原句：“only the trajectories that terminated in successful task completion are extracted, abstracted into compact, symbolic procedural memories.”
- 同段原句：“the erroneous trajectory is combined with the original memory and then revised in place”。
- E：成功筛选与失败修订都已有；未把成功筛选当EGAB现行约束。
- 缓存：`/home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier/.deep-research/sources/REF-B1A180D6E7199EE4/c8bbe9e4b1006769a95857ac70b9c5e3ecae5467e1bee3f3c045752f17126f48.txt`。
- content_hash `c8bbe9e4b1006769a95857ac70b9c5e3ecae5467e1bee3f3c045752f17126f48`；snapshot `daa352a6366d28737e062f38c09ede9098d2e67ee30669c43f8fcc194f659b7f`。
- 没有完整重审其效果表或所有附录。

## S2 Skill-Pro: Learning Reusable Skills from Experience via Non-Parametric PPO for LLM Agents

- 成功原Read URL：https://arxiv.org/pdf/2602.01869；实际页脚v3，2026-05-28。
- 本轮读到：§4.2 pp.5，缓存lines510–595，及§4.3开头。
- 原句：“we compute an importance ratio”；Eq.6是 `π_LLM(a_t|s_t,ω′)/π_LLM(a_t|s_t,ω)`。
- 原句：“favors candidate Skills that assign higher probability to high-advantage actions observed in past trajectories”。
- E：历史动作likelihood ratio与PPO-clipped gate已实现；不是新算法空白。
- I：历史动作surrogate不能仅从未执行分支产生该分支回报；不是论文声称的定理。
- 缓存：`/home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier/.deep-research/sources/REF-04479C407549929B/39ff37deab76ab83caec2ee2bec4338f3f08a4929c3976453b3eeb87fd8dc253.txt`。
- content_hash `39ff37deab76ab83caec2ee2bec4338f3f08a4929c3976453b3eeb87fd8dc253`；snapshot `519b2729a0fee0e8c0a0f460061af4341b48419824e35f9df9dfb51b4d82a74e`。
- 没有声称复现PPO gate或重审所有实验。

## S3 ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory

- URL：https://arxiv.org/abs/2509.25140；实际PDF页脚v2，2026-03-16。
- 本laneREF `REF-24293FD5820F4591`；content_hash `41abbbdb564d3dec3fd21fd1fdf4c80efa94069a8e180eac9e0a9bfbaff070a3`；snapshot `7115813e160c7e7a26eb4eb20fe47d1dc4e0ff46bc8ce710ce99aabcd9c00164`。
- 本轮读到：§3.1–3.3 pp.4–6，lines245–382；§4.3–§5相关分析pp.9–10，lines852–1075；Appendix E pp.29–30，lines2216–2258。
- §3.2原句：“successful experiences contribute validated strategies, while failed ones supply counterfactual signals and pitfalls”。
- §3.3原句：“we generate multiple trajectories for the same query under the guidance of retrieved memory items”。
- E：成败记忆、多轨迹探索与对比已经存在；全部平行轨迹受当前检索记忆指导是读到的具体机制。
- Fig.7 E：ReasoningBank success-only46.5、w/Failure49.7；不把它当本lane结果。
- Appendix E E：judge噪声、简单检索/合并边界；没有把未来改进当现成实现。
- 没有完整逐页读全文，也未核查作者代码/重跑性能。

## S4 Causal Intervention-Based Memory Selection for Long-Horizon LLM Agents (CMI)

- URL：https://arxiv.org/abs/2605.17641v1；PDF同版本，页脚2026-05-17，正文Preprint May19保留日期差异。
- REF `REF-C72DFD6BDFAB1FC7`；content_hash `ff0115b43d0e49c4f7fe1d79049dadfe02167b7dff8bd077c4d4f1a5cdb8319c`；snapshot `1538e47821b1f5b0659f1139079967c9c32e9b7d4680cb54952fef245584e657`。
- 读到：§3–§3.4 pp.4–5相关段，lines300–415；§8 p.10，lines995–1030。
- 原句：“CMI compares model behavior under three controlled conditions”，随后no-memory、with-memory、perturbed-memory。
- §3.2原句：“The implemented CMI agent uses this information as a risk signal”；指useful/irrelevant/harmful角色标注。
- §8原句：“some methods use these annotations during selection”。
- E：该论文不能被概括为无标签部署已解决；其label-free causal-role predictor在此为未来要求。
- E：其对象是当前回答的记忆包含效应；I：不等同采集策略对未来记忆覆盖的效应。
- 未读完整效果表和代码，未使用其性能数字。

## S5 Memory as Belief: Bayesian Evolution of Memory for Self-Evolving LLM Agents (BEAM)

- URL：https://arxiv.org/html/2610.25119v1；实际PDF，页脚2026-10-18。
- REF `REF-6983EB97A4E6B2C7`；content_hash `b9d7f17a4714f0245604a5cc6162d277263ea151d6845d62a0cdd2c9738c8dde`；snapshot `62dd7a3ba8c7b85d69d211e1266e0fd0cbe62ae42a997a15cb3883a75907dbfa`。
- 读到：方法pp.3–5，lines275–490；Continual Self-Evolution p.8，lines925–953。
- 原句：“To strike a balance between exploitation and exploration, we adopt Thompson sampling”。
- 原句：“we introduce leave-one-out counterfactual credit assignment to derive memory-level evidence”。
- Eq.8 E：有/无单条已检索记忆的实际任务效用差；Eq.6的价值估计器为LoRA-adapted LM，不是无需训练的现成基线。
- 原句：“continual experience accumulation alone does not guarantee sustained improvement”。
- E：作者承认stage难度与有限样本；不能把阶段性负增益等同自然自确认偏差。
- 没有完整重审训练超参数、效果表或代码。

## 本地直接证据与CPU审计

- `scripts/operation_memory.py`：lines70–85、99–109、130–195、591–604；执行/失败/假设与成功标签的区别。
- `docs/operation-memory.md`、`docs/scienceworld-operation-memory.md`：组件来源约束、当前反馈与历史经验边界。
- `artifacts/research-records/scienceworld-13target-20261027/source-summary.json`：八条新官方训练来源成功，但非在线memory feedback证据；不使用其target结果。
- `artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run/*--notice_*.json`：已看过开发回执108份；raw-result.json逐一SHA256。
- 本轮只读schema、既有动作计数和概率字段；没有原生重置、新任务或确认集模型调用。

## 检索与缺口

- 初始3条公开查询，pivot后3条，均保留search-plan与research缓存。
- ReasoningBank最初OpenReview返回“Verifying your browser”，工具虽标full_text，内容只有challenge；已弃用，改读原arXiv。
- Pivot的memory dropout/exploration bias查询有AnySearch/DDG超时、arXiv429，结果不足以排除已有同机制研究。
- 因此只说当前5篇相关方法的实质重合，不说“首次发现”或“文献无此方向”。
