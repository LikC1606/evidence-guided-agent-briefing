# 根代理补充核验：来源选择的近邻

研究日：2026-11-11（Asia/Shanghai）。两条发现查询见 `search-plan.json`。
以下两篇已取回原始 PDF 提取全文；实际只读所列方法和设定，不声称逐页精读。
E 为正文直接支持，I 为推断，? 为待测。

## Agent-centric Information Access

- 成功读取 URL：https://arxiv.org/pdf/2502.19298v1
- 读取记录：`read-agentcentric.json`；内容 SHA256：`22b35c3bd0a38252e2e5daed2f0249b9ecfadab0512afd37a624c160cd63e666`。
- 实际已读：摘要、引言、§3.1.1–3.1.4、§4.1–4.2 的相关段落。
- §3.1.1（提取行 304–352）提出动态衡量、排名专家知识；§3.1.4（419–444）提出专家知识时效变化。
- §4.1（699–738）将问题简化为预算内的专家识别，随后对未见查询排名。
- 原文：“This formulation remains a simplification of the full problem, which ideally would integrate expertise identification with answer generation”。
- E：多专家知识、预算和时效变化的研究问题已有明确表述。
- 边界：该文此处主要提出研究框架和排名评测，不能把研究议程当成已实现的在线最优选择器。

## Optimal-Agent-Selection / STRMAC

- 标题：Optimal-Agent-Selection: State-Aware Routing Framework for Efficient Multi-Agent Collaboration。
- 成功读取 URL：https://arxiv.org/pdf/2511.02200v2
- 读取记录：`read-strmac.json`；内容 SHA256：`c741dced5e8a41537d33a3b9c3209e2c951849f3ada98d0886f16ef2b4d21471`。
- 实际已读：摘要、§3.1–3.3、§4.1 数据设置、§5.2 相关窗口；版本固定为 v2，未另核版本上传日。
- §3.1–3.2（206–312）：以问题和交互历史编码当前状态，以专家的私有信息编码各来源，逐步选择专家。
- 原文：“we construct an agent embedding ei by encoding its private information or knowledge context”。
- §4.1（429–447）：PDDP/EBFC 中各专家拥有不同信息子集，非只有模型能力差异。
- E：异质信息条件下按状态选择专家已有实际方法，不能主张这是 A03 的新意。
- I：A03 只能检验更窄的“下一动作所需的事实 × 当前可回答来源”及访问条件变化；该窄对象是否胜过清晰能力表、确定性屏蔽和公平适配的状态路由，尚未知。
- 边界：上述阅读没有证明其所有扩展都不能处理动态访问，也没有排除其他来源选择文献。

## 对 A02/A03 决定性依据的抽查

- 重读 A02 的 Contract2Tool 原始提取正文 §IV.C、§IX：固定 canonical state-variable vocabulary 与 mocked traces 限制确实存在；该方法明确允许 failed traces。
- 重读 A02 本地 SCALAR 部分 HTML 的 Appendix B.5：固定词表与在线扩充词表 future direction 确实出现。部分 HTML 不据此改称完整来源。
- 重读 A04 对同一 SCALAR 缓存的提取文本 Appendix B.3.2：已有按成功率毕业后推进 frontier 的阈值，比较 0.1–0.5；因此 A08 不能以首次增加可靠性阈值为贡献。
- 重读 A03 的 Ask Less, Ask Better Figure 2：明确有 Substitute/Block，且 Block 后可以 use memory or tools；不能以“没有工具替代”建立新意。
- 重读 A03 的 SAGE §5：已有 perfect-resolution EVPI 评分；其附录只回答从 K、I 可回答的问题，不能称为无所不知的答者。
- 重读 A07 的 MemCo §3.4、B.3.1 与 E.1：benchmark-specific task-role mapping 确是方法输入，但这些段落不能证明映射全部由人手写。A07 的缺口应写成自动获得包装器给定的角色绑定，不把来源误述为全手工系统。原始读取 URL：https://arxiv.org/pdf/2610.07376v1；正文 SHA256：`4bad44e5412431e02a22d7f97dbcfc0d95178d06be3f30fb10e9afb238ee03bd`。
- 以上是对结论关键段落的独立阅读，不是候选方法的独立效果复现。

## 综合影响

A03 的来源访问问题可保留为条件候选，但广义动态专家路由已经被覆盖。A02 的具体实现缺口仍需自然反例和强语义对照。共同停止条件是：增加能力说明、普通状态跟踪或同信息语义模型即解决，则不升级独立方法主张。

## A09 官方数据结构复核

- 根代理独立成功读取官方 rows endpoint：https://datasets-server.huggingface.co/rows?dataset=Dorothydu%2FInfoMosaic_Bench&config=default&split=test&offset=0&length=3
- 响应有621行、`partial=false`，全表schema为query/domain/id/label；首三行ID为0/1/2，行键相同。
- 保存字段结构、抓取时间与响应SHA256于 `public-data-metadata.json`；未再分发题面或完整表。
- E：该表没有独立的action/result/trace/condition-gold字段。范围仅此表结构和首三行身份，不证明其他值或渠道没有轨迹。
- I：A09目前缺可验证工具依赖的输入，数据准入应先于模型实验。此资源缺口不证明实证假说为真或为假。

检索出现 DDG challenge，其他通道及上述原文读取成功；未把部分检索当作无相关工作。尚未完成领域全量综述，未声称优先权。完整第三方正文只保留本地缓存，不随仓库再分发。
