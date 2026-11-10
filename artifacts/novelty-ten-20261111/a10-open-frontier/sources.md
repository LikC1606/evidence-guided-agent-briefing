# 原始来源与读取范围

检索日期：2026-11-11（工具时间戳为 UTC 2026-11-10）。
E=实际正文/本地回执已读；I=推断；?=未取得方法正文。
四篇原始论文取得全文；只核验下列方法/讨论范围，不声称逐句读完整篇。
.deep-research/sources 保存正文、版本、页码映射、快照与 hash。

## S1 — AgentRR / Get Experience from Practice

- URL：https://arxiv.org/html/2505.17716v1
- 实际解析：https://arxiv.org/pdf/2505.17716v1
- 标题：Get Experience from Practice: LLM Agents with Record & Replay。
- 版本：arXiv:2505.17716v1；arXiv 页脚 2025-05-23，正文标题日期 May 26, 2025，保留差异。
- 已读范围：§3.2 pp.10–11；§4.2–4.3 pp.13–14；§5–§6 pp.15–16。
- 快照：4717f3370dc8b83d5bd1d199394705db2332b1b7e7251c4520e15f62b353cd41。
- 正文 hash：528c1375f88eceb07722e5cbabe7451f4b0e7f8497377b5e946e60cb53f01e40。
- E，重叠：§4.2 lines 842–866，已有轨迹→经验图、分层抽象、check function。
- 原句：“This phase transforms one or more raw execution traces into a generalized, reusable experience graph.”
- E，原轨迹验证：§5 p.16 lines 913–916。
- 原句：“In the summary stage, the system first replays the recorded traces to verify their reproducibility.”
- E，具体剩余边界：§5 p.16 lines 927–932。
- 原句：“the call f3(date=xxx) in figure 4 is technically feasible, but is rejected since none of the valid previous traces demonstrated filling the “date” field after the “gate” field.”
- E，限制：§6 p.16 lines 938–955，incomplete summarization、生成脚本失败、conservative generalization。
- I：该原型的记录顺序不等价于必要顺序；不意味着任意未见顺序均安全。

## S2 — Skill-Pro（发现卡片亦称 ProcMEM；正文标题为准）

- URL：https://arxiv.org/pdf/2602.01869
- 标题：Skill-Pro: Learning Reusable Skills from Experience via Non-Parametric PPO for LLM Agents。
- 实际正文版本：arXiv:2602.01869v3，2026-05-28（p.1 footer）。
- 已读范围：§3–§4.3 pp.3–6；Appendix F p.22。
- 快照：519b2729a0fee0e8c0a0f460061af4341b48419824e35f9df9dfb51b4d82a74e。
- 正文 hash：39ff37deab76ab83caec2ee2bec4338f3f08a4929c3976453b3eeb87fd8dc253。
- E，重叠：§3/§4.1，技能包含 activation、execution、termination，语义梯度自动修订。
- E，验证机制：§4.2 p.5 lines 521–584。
- 原句：“we compute an importance ratio” 后定义 ρ_t=π_LLM(a_t|s_t,ω′)/π_LLM(a_t|s_t,ω)。
- 原句：“This verification functional favors candidate Skills that assign higher probability to high-advantage actions observed in past trajectories, while limiting large deviations from the behavior policy”。
- 原句：“Since the PPO Gate is based on advantage estimates, a positive score indicates that the candidate is expected to outperform the previous Skill under the trust-region constraint”。
- E：这里的 counterfactual advantage 是历史状态上的 surrogate；该段不是环境动作删减实验。
- E，明确未来工作：Appendix F.1 p.22 lines 2022–2035。
- 原句：“A natural direction for future work is to move beyond explicit representations toward genuinely implicit or directly executable Skills.”
- I：不能据此宣称全文没有任何运行验证；报告仅比较 §4.2 的候选 gate。

## S3 — MemP / Memp: Exploring Agent Procedural Memory

- URL：https://arxiv.org/abs/2508.06433v4
- 实际解析：https://arxiv.org/pdf/2508.06433v4
- 版本：arXiv:2508.06433v4，2026-04-15（p.1 footer）。
- 已读范围：§3 pp.3–4；§4.2 pp.4–5；§4.3 pp.6–7。
- 快照：daa352a6366d28737e062f38c09ede9098d2e67ee30669c43f8fcc194f659b7f。
- 正文 hash：c8bbe9e4b1006769a95857ac70b9c5e3ecae5467e1bee3f3c045752f17126f48。
- E，表示：§4.2，Trajectory 与 Script 比较，后者将 gold trajectories 写成抽象程序知识。
- E，成功筛选：§4.3 pp.6–7 lines 782–790。
- 原句：“only the trajectories that terminated in successful task completion are extracted, abstracted into compact, symbolic procedural memories.”
- E，失败后修订：同段 lines 790–795。
- 原句：“When a retrieved procedural memory results in a failed execution, the erroneous trajectory is combined with the original memory and then revised in place”。
- I：失败反馈修订与成功验证本身已被覆盖；本轮不能以它们为新机制。

## S4 — SkillEvolBench

- URL：https://arxiv.org/html/2605.24117v1
- 实际解析：https://arxiv.org/pdf/2605.24117v1
- 标题：SkillEvolBench: Benchmarking the Evolution from Episodic Experience to Procedural Skills。
- 版本：arXiv:2605.24117v1，2026-05-22（p.1 footer）。
- 初读 DOI 仅获得摘要；随后上面 arXiv 原文成功，以下引用均来自全文快照。
- 快照：ef0d98fa8633e7876bf3d82bd2327b620b78f8324968dae5819261498c05cefe。
- 正文 hash：00f67f9192169c99ac7b3099dabf5c4103c5d34bf50563241b7c30d24372a84c。
- 已读范围：§1–§3 pp.1–5；§5 pp.8–11 相关分析；§6 p.14；Appendix C.2 pp.26–27。
- E，controls 与冻结部署：pp.1–3，SelfGen/CuratedStart/NoSkill/RawTrajectory；context shift、adversarial shortcuts、composition。
- E，备选直接重叠：§5 p.9 lines 1644–1652。
- 原句：“Raw trajectories reveal a lossy abstraction bottleneck.”
- 原句：“distilled skills may recover behavior near the original episode while losing contextual and procedural cues needed for transfer, robustness, and composition.”
- E，作者证据已有 verifier：C.2 p.26 lines 3866–3890。
- 原句：“The compactor is deterministic and does not call an LLM.”
- 原句：“It preserves agent messages, tool calls, observations, verifier summaries, and available reasoning_content when the harness records it.”
- E，剩余问题：§6 p.14 lines 2473–2477，selective procedural abstraction。
- 原句：“agents must preserve the details that support future invocation, verification, robustness, and composition while filtering out local repairs and episode-specific noise.”
- I：该论文支持问题存在，不支持本轮提出的环境反事实方法已有效。

## U1 — 无法取得方法正文的潜在近邻

- 搜索命中标题：Counterfactual Evolution Credit: Causal Selection for Self-…；题目后半截未独立核验。
- 原链接：https://openreview.net/pdf?id=fzQdKAKL9B
- 唯一备用：https://api.openreview.net/pdf?id=fzQdKAKL9B
- 两次结果都重定向到浏览器挑战，只有 270 字“Verifying your browser”。
- 工具把挑战页标 full_text；本报告明确把它识别为无方法正文，不算已读论文。
- 精确标题搜索未得到原作者可读版本；按两次读取无新证据规则停止。
- ?：不能比较其方法，不能凭 snippet 断定 novelty 已被占据或未被占据。

## L1 — 本地自然回执与原生测试

- 只读源：/home/lzh/workspace/projects/agents/research/egab/artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/
- plan.json 固定 36 tasks；本轮按 family/ID 选择首个 notice_absent 成功，不按压缩效果选择。
- frozen-cases.json 逐案例保存原回执路径、SHA256、原动作/观察、gamefile。
- probe.py 与 raw-result.json：12 unique native resets、75 actions；未改源回执。
- probe-state-baseline.py 与 raw-state-baseline-result.json：1 additional native reset、8 actions。
- E：原轨迹 6/6 原生成功且全部初始/逐步观察与历史一致。
- E：普通禁止跨状态修改的 loop baseline 成功 6/6；这是规则对照，不是自动技能学习。
- I：样本只说明当前六源，不提供全 benchmark 效果、因果治疗效应或显著性。
