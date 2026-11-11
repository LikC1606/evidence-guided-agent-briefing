# B08 原始来源与实际阅读范围

读取日期2026-11-11。正文与原始read响应、snapshot/content hash保存在本lane；下载全文≠通读全文。
5篇主要比较S1–S5；pivot补读1篇S6。均未重跑训练或核验全部代码/附录。

## S1 Complementary RL: Towards Efficient Experience-Driven Agent Learning

- URL：https://arxiv.org/abs/2603.17621v2；reader实际同版本PDF，2026-06-27。
- 实际读：§2.3 pp4–5，lines327–364；Fig.9b与自蒸馏/latency分析pp8–9，lines900–1001。
- 原句：“while this integration initially improves upon Complementary RL, it collapses in later training.”
- 原句：“we propose computing advantages within each subgroup”。
- E：guided/free组内advantage及去经验NTP蒸馏已有；后者晚期collapse已有报告。
- 周期性蒸馏只是作者可能方案；未读出验证结果，不把它当已解决。
- 未重新核验全部训练/效果表或源码。

## S2 MDSKILL: Learning to Internalize Skill Memory through Multi-View Distillation for Efficient Dynamic Agent Self-Evolution

- URL：https://arxiv.org/html/2611.05313；实际PDF页脚2611.05313v1，2026-11-03。
- 实际读：§3 pp3–4 lines248–350；§4.2 pp5 lines418–465；§4蒸馏gate pp6–7 lines618–671；
  §5分析pp9–10 lines1190–1218；Appendix B.2/B.3 pp14–15 lines1503–1523。
- 原句：“this unreliable token-level supervision degrades both skill-view and skill-free behavior.”
- 原句：“Temporal decay gives recent evidence greater weight”。
- 原句：“Reverse distillation uses successful skill-free behavior to correct failed skill-guided trajectories”。
- E：动态时衰、可靠性/相对优势Beta、Thompson检索、知识gain与成败gate、多向蒸馏已实现。
- 没有完整复核理论附录/全部消融；不宣称全文不存在失效撤回实验。

## S3 Sample-Efficient Learning from Agent Experience / Experience Distillation

- URL：https://arxiv.org/pdf/2607.21051；PDF页脚2607.21051v1，2026-07-23。
- 先读alphaXiv页面含AI overview，未将其正文视作原始论文；已改读上述PDF。
- 实际读：§3 pp2–4 lines102–220；§4.1 pp4–5 lines271–314；§4.5–4.10 pp7–10 lines525–766；
  Appendix A.6输出示例pp19–20 lines1260–1281、A.7 pp21 lines1284–1357。
- 原句：“requires no additional environment interaction”。
- 原句：“The current teacher-generation cost remains a limitation of our method”。
- 原句：“The mean normalized score across the six tasks increases from 7.1 at cycle 0 to 47.0 after five cycles”。
- E：continual积累和OOD已测；不能把它们当自然技能失效后的恢复实验。
- Fig.3 corpus61.7M、ratio0.17/0.35/0.87/1.39/2.79；probe只由此计算数据量，不推训练速度。
- 未读完全部SWE个案/附录，也未核验私有基座可复现性。

## S4 Meta-TTL: Meta-Learning Self-Improvement Policies for Language Agents

- URL：https://arxiv.org/pdf/2604.00830；PDF页脚v4，2026-09-28；此前DOI页只含abstract，已补正文。
- 实际读：§3.2 pp4–5 lines228–266；§4参数方法对照p7 lines779–796；Appendix E pp27–28 lines2283–2313。
- 原句：“θ is frozen and all behavioral change is mediated through system prompt rewriting.”
- 原句：“The parameter-updating methods yield smaller average gains and are unstable across games”。
- E：对照同Qwen3-8B、K=3、SFT/GRPO/Reptile-LoRA；不是所有TTT方法的否定。
- 未将其主方法当训练小adapter；没有完整复核全部效果表或训练代码。

## S5 When Memory Updates but Behavior Does Not: Repairing Implicit Stale Dependencies in Personalized Agent Responses

- URL：https://arxiv.org/abs/2608.01619；PDF页脚2608.01619v1。
- 实际读：intro pp1–2相关段、§4.6/§5 pp4–5 lines378–399、445–479；
  §6成本与边界p7 lines758–817、Limitations pp7–8 lines819–842。
- 原句：“our 4B instantiation, trained with construction-derived labels, does not yet match the frontier auditor”。
- 原句：“a harder authored lifecycle set gives no gain”。
- E：训练599合成样本的小auditor不足以替代强auditor；这不证明行为LoRA的撤回残留。
- 未读其补充材料的小auditor完整数表；因此不提供未经核验的4B分数。
- 其“adapter”部分是文本重写模块，不应因词相同误读为PEFT adapter。

## S6（pivot补读）Counterfactual Distillation: Internalizing Reflective Experience into LLM Agent

- URL：https://arxiv.org/html/2603.16843v2；实际PDF页脚v2，2026-11-06。
- 实际读：§3 pp4–5 lines264–350；§4.3 pp8–9 lines643–654、729–740；§5 p10 lines822–832。
- 原句：“To preserve the agent’s foundational competence and mitigate catastrophic forgetting ... rehearse on successful trajectories.”
- 上句有省略；可核查短摘录：“we additionally rehearse on successful trajectories.”
- 原句：“its reliance on informative feedback and replayable environment states”。
- E：去经验动作蒸馏、rehearsal、环境reset/replay已有；不是模型更新后的参数撤销实证。
- 未完整复核所有pass@k数表、训练配置或源码。

## 未充分读取的线索与限制

- What and When to Distill: Selective Hindsight Distillation for Multi-Turn Agents，
  https://doi.org/10.48550/arxiv.2605.19447：目前只成功读到SERL摘要；不当正文证据。
- “When Continual Learning Moves to Memory”、AdaMEM、Oblivion等只作为初次检索线索，不声称覆盖方法。
- pivot查询rollback大量无关结果；没有命中不能证明不存在适配器路由/模型编辑先例。
- 没有继续扩内外记忆文献树；按上级预算在直接碰撞和关键成本未知后收尾。

## CPU审计

- probe.py输入只有六篇已取回原文快照；逐文件SHA256、引用URL、snapshot见raw-result.json。
- 非训练实验，非任务性能probe，不消费EGAB任何开发/确认/保留任务数据。
- 核心缺口：等质小policy/adapter、短检索、恢复成本、真实失效率，没有可移植数值ROI。
