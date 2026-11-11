# B09：单条协作建议的延迟信用归因——拒绝泛方法，保留证据边界

结论：**reject**。这轮没有支持一个值得直接启动的新归因方法。
“终局稀疏奖励→单条建议反事实→重跑下游→分配信用”已被近期原始方法直接覆盖。
最决定性的近邻是 C3 **v4**，不是其旧版摘要：
《The Trace Is the State: Exact Credit Assignment for LLM Agent Teams》，2026-10-07。
它已经固定同一历史前缀、替换具体消息、重新生成所有下游，并研究归因噪声与可靠性。
不把本轮结论外推为“归因没有研究空间”；这里只淘汰这份具体候选及其窄 pivot。

E=读到正文/真实原始记录；I=据此推断；?=尚未验证。
已按合同完成一次实质 pivot，没有用新术语强行保留正结果。

## 实际问题与初始机制

初始对象：一个 episode 内某次 helper 消息，而非整位 helper、整段经验库或 source 摘要。
初始机制：把最终成功/失败拆成每条建议的净贡献，避免“整个成功轨迹里的所有消息都获奖”。
单条建议被采用，并不保证它必要；多条同义建议也可能竞争同一后续动作的信用。
这些是有效的测量问题，但不是空白机制。

| 原始方法 | 已实现的重叠 | 本候选剩余区别 |
|---|---|---|
| COMA，§4 Eq.4 | critic 条件于联合状态/动作，边际化单个 agent 动作，固定其他同时动作 | 改成文字建议不构成增量 |
| BEAM，Eq.8–9 | 对每条检索记忆执行 actual-utility LOO，再构建记忆级证据 | 归因单位从 memory 改成 helper 消息不足 |
| CMI，§3.2–3.4 | no/with/perturbed memory，逐条 causal utility/stability；实验使用 role 标签 | 加“因果”或“稳定”命名不足 |
| CCPO，§4–4.1 | agent deletion/solo counterfactual、实际回报差、role-sensitive advantage | 同前缀局部替换更好，但 C3 已做 |
| C3 v4，§2–3 | 同 prefix、on-policy 消息替代、下游自由重跑、LOO peer baseline、无偏条件和可靠性 | 初始机制被正面覆盖 |

补充：已回读 MAPoRL Definition 1，奖励明确包含当前回答对所有 agent 未来回答的影响。
因此“帮别人纠错/自己未来纠错”也不能作为本 lane 的新机制。
没有重新审核 SCoRe，沿用合同中已经确认的 correct→wrong 惩罚碰撞。

## 决定性正文：C3 最新版本

E：§2.3 Eq.2 定义“trace is the state”的干预分布等价条件。
原句：“Only the prefix is held fixed; downstream contexts diverge freely after different messages”。
因此“删掉一句后把后续动作原样冻结会错过替代/纠错路径”的改进，已经在它的方法中。
E：它还区分 recorded、resampled、hidden state；外部状态不能恢复时不承诺识别。
E：§2.4 采样同一 context 下的消息替代，真实继续到 terminal reward。
LOO 是“其他替代消息的平均回报”，不等于 BEAM 的“删去一条记忆”。
不要把这两种 LOO 误写成完全相同的 estimand。
E：Proposition 2 要求 alternatives 与续跑独立、rollout 次数非自适应。
E：§3 给出固定每决策预算下的噪声律，并比较 split-half reliability。
本 lane 不复现其性能数字，不把作者报告当 EGAB 增益。

## 实质 pivot：有限重放预算下，是否能可靠地归责

从 C3 的非自适应次数假设 pivot：少量二元反馈可能把噪声当贡献，能否自适应分配重放并拒绝不可靠归因？
这比普通 utility gate 更具体，但本轮仍拒绝作为新机制候选。
E：CAR §4 已有单步 run-forward 效应的 Wilson/Bootstrap 区间、point-of-commitment 定位。
E：同节已有交互步骤的预算受限 Monte-Carlo Shapley，不应改称“多建议交互归因”重新申报。
E：CAR §7 明确 direct effect/common-random-numbers 仍待改进；真实有副作用工具不在其演示范围。
这些限定是潜在研究入口，不能把论文未来工作写成它已解决。
I：置信区间、顺序检验、自适应抽样是必须打过的简单统计基线；包装它们本身不成立。
?：本轮没有找到“普通 C3+区间已失败，而特定自适应机制应改善”的自然重复数据。
Pivot 检索出现 GACA 等未读线索，未据 snippet 宣称它们已覆盖或未覆盖该问题。
两条检索含 DDG challenge/arXiv 超时，不能用结果不足证明文献不存在。

## 真实日志 CPU 检查：可识别性，而非效果验证

只分析开发 run 的 q10/q18/q27；不是随机抽样、不是新模型实验，也不重审 40 题更新外部性。
`probe.py` 按 collaboration_events 的 sequence 对齐建议与后续 receipt，避免把 actor_calls 当执行动作号。
只规范空白和末尾分号；保留字符串/标识符大小写，不把语义相似算 exact match。
输入路径、SHA-256、原始运行成本及本次成本均在 `raw-result.json`。

E：q27 的唯一建议提供完整 UNION ALL 计数 SQL；紧随其后的动作按相同 SQL 执行成功。
Evaluator 的 native success=true，reward=0.8667；不能把这个连续 reward 写成二元 1。
Actor 的终局 receipt 是 “Terminal feedback withheld.”。
I：这证明公开采用顺序与最终结果，不能证明没有这条建议时 actor 必然失败。

E：q18 的 reply-000001 与 reply-000002 提供完全相同的 SELECT…LIMIT 10。
第一次建议后，actor 先执行带额外 WHERE 的查询；第二次建议后，执行原建议并成功。
两条消息都对应同一后续 Q18:O5；该题 native success=false、reward=0。
I：单轨迹既不能把 SQL 采用归给第一条还是第二条，也不能用终局失败判两条都无用。
这是真实歧义，但 C3/CAR 的干预正是为这种问题设计；不是新的识别机制。

E：q10 有三次自然语言建议，15 个 QUERY 后失败；没有显式 SQL，probe 不强行认定精确采用。
这说明 matcher 的范围，不能把“未匹配”当“没影响”。
三个问题不构成同一 prefix 的独立续跑，不能估计信用方差或有效样本量。
本次 probe 约 0.007 秒，新增模型调用/GPU/付费 API/SQL 执行均为 0。

## 若以后重开：最小可证伪实验与停止规则

最强简单基线：C3 v4 的同 prefix on-policy 替代与真实续跑，配普通区间；memory 场景另比 BEAM Eq.8。
不能仅与全局奖励、LLM judge 或“删 agent 后冻结错误下游”的弱基线比较。
仅当另有自然开发 prefix 的重复续跑能暴露稳定误归因，才值得实现自适应方法。
? 可证伪预测：同 token 预算下，新方法对独立高重复参考的信用符号错误率低于 C3+区间，且覆盖率达标。
例如 12 个冻结开发 prefix、每个 4 个替代消息、每替代 4 次续跑；另用 16 次独立续跑建参考。
这需要 960 个续跑 episode，当前既未运行，也不建议因这份拒绝报告立即申请预算。
必须冻结 policy、工具/数据库快照、可见记忆和奖励定义，参考续跑不能与估计器复用。
若自然 prefix 没有可复现的非零信用，或相同预算下普通区间已经解释误判，停止该方向。
若只改善 authored fixture、字符串采用率或自报置信度，也停止论文机制主张。

## 可行性与交付

E：开发 raw 有 helper 原文、actor actions、receipts、事件顺序；与缺 helper 原文的公开结果不同。
I：原始日志适合选开发案例；静态文本不能替代反事实分支或保证外部状态恢复。
?：本轮没有验证端到端重放恢复，也没有行为策略概率、独立续跑或增益证据。
不需改仓库，不触 reserved/confirmatory，不启动模型/GPU/训练/安装/生产 SQL。
交付：report.md、sources.md、candidate.json、probe.py、raw-result.json、source-provenance.json。
研究状态：五篇近期方法相关正文，加 COMA/MAPoRL 先例；一次实质 pivot 后因正面重叠且无新增自然识别问题停止。
