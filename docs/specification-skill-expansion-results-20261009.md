# 规范显式化 × 技能：两个独立任务的扩展结果

2026-10-09。**新增两个任务、16条模型轨迹，尚未复现缓存试点的实质收益差异。Word任务四组均完整通过；对话任务出现明确的原生评分边界，以及额外检查自身对参考表示的偏好。** 这些结果收窄了前一轮解释，而非增强“技能收益都来自缺规范”的结论。

采用已配置47服务，配置与响应模型均为 `gpt-6.1-sol`。每任务四组、每组两次，全部第一次生成程序即能正常执行，无程序修复、无正确性反馈。成功响应16次；另有1次无输出网关并发失败，保留原记录，经20秒延迟的一次同payload重试恢复。未更换模型、key、提示词或预算。

## 1. 冻结结果

A=原任务无文字技能；B=原任务+文字技能；C=原任务+语义范围澄清；D=C+同B技能。对话四组都有相同 `dialogue_graph.py` 代码访问；Word四组都有python-docx。估计的是相同工具可用条件下的文字材料效果，不是原benchmark完整技能包效应。

| 任务与指标 | A | B | C | D |
| --- | --- | --- | --- | --- |
| Word：原生25项全部通过 | 2/2 | 2/2 | 2/2 | 2/2 |
| Word：额外全文/表格/资产检查通过 | 2/2 | 2/2 | 2/2 | 2/2 |
| 对话：原生35项全部通过 | 0/2 | 0/2 | 0/2 | 0/2 |
| 对话：冻结的全图参考表示一致性 | 0/2 | 2/2 | 2/2 | 2/2 |
| 对话：冻结的三个接口诊断全部通过 | 0/2 | 2/2 | 2/2 | 2/2 |

对话每条原生分数实际均为34/35，唯一失败项相同。不能把0/2完整成功说成模型完全不会解析，也不能将34/35称为任务完整成功。两个额外检查的A/B差异经下述审计发现主要是表示偏好，不能当作实质知识或迁移收益。

Word的观察技能增益在原任务与澄清任务均为0。对话原生指标的对应差值也为0，但被共同的评分边界遮蔽，不支持“所有条件能力均差”的结论。冻结JSON中的 `strict_content_success` 是原生通过与额外检查的交集，因此对话也是全零；这个字段名不意味着它已经解决所有语义等价问题。

## 2. 对话：所有图都保留了信息，却被End表示约定判失败

真实输入有204个段节点、321条边，不含 `[End]` 段。八条输出都把被引用的End物化成一个空终端节点。

原生 `test_graph_logic[reachability]` 的实现：从Start遍历边时跳过 `to == 'End'`，但最后以全部JSON节点计算未访问集合。于是即便存在实际可达的End节点，它也会被报告为不可达。八条轨迹唯一原生失败均为 `unreachable == {'End'}`，其他34项通过。原任务并未明确禁止物化End，且技能库的可视化代码本身也绘制End终端；不能直接将这种表示差异称为解析能力不足。

进行了零模型调用的局部诊断：复制 `r1-B` 输出，仅移除空End节点，所有边与程序保持不变，原生35项、冻结内容检查和接口检查全部通过。原轨迹未修改、仍记失败；此诊断不作为新的模型成功样本。它直接定位了该输出的原生失败来源。

[诊断记录](../artifacts/specification-skill-expansion-20261009/diagnostics/dialogue-r1-B-remove-explicit-end/diagnostic.json)。这个发现只针对固定快照该测试，不推算整个SkillsBench的缺陷比例。

## 3. 我们新增的检查也偏向一种表示，不能拿其差值当发现

两条A输出把选择文本既保存在choice节点的text里，也保存在该节点的出边text里，共58个choice节点。B/C/D则把choice节点text留空，选择文本只放边上，与参考约定一致。

冻结检查逐字段要求参考表示一致，虽然已允许空End节点与choice编号有无，却没有允许上述冗余文本。因此A的全图检查与三个接口诊断出现0/2，其他条件2/2。**原任务没有要求choice节点text必须为空；重复现有出边文本不等于丢失或更改选择。不能把这项差异解释成技能改善了语义解析或可迁移能力。**

事后内容审计使用一个透明规则：只有当choice节点的text恰好重复其已有出边标签，才将这份冗余文本忽略；不接受任何新边、新段、丢失文字或无法解释的节点差异。八条完整图在这个规则下都与204节点、321边的源图一致，两条A恰好各58个冗余节点、无其他差异。该审计已标记为观察后诊断，原先0/2评分保留，没有改成预注册成功率。接口诊断的A失败详情同样只有choice节点表示不一致，边与节点ID没有缺失；本轮不将其重算成新的迁移主结果。

[事后审计](../artifacts/specification-skill-expansion-20261009/dialogue-post-run-audit.json)记录每条轨迹的原始结果、冗余节点数量、End约定和保留信息的诊断。这个案例说明：**若不先明确哪些表示差异属于实质错误，就可能把对参考实现的贴近程度误写成技能收益。** 这是本轮的局部方法教训，不是首次提出语义评价。

## 4. Word：规范基本完整时，本配置已经达到天花板

使用SkillLearnBench固定实例 `offer-letter-generator-1`：真实模板含分散在runs中的占位符、嵌套表格、页眉页脚，以及relocation条件。澄清只显式说明填充范围与保留目标，不提供split-runs编辑算法或代码。技能则提供python-docx完整编辑示例。

四组八条输出均通过原生25项检查。额外逐part、逐paragraph对照模板与employee data构造的期望文字，覆盖50个paragraph、3个table及header/footer；全部一致，非XML资产也保留。没有靠“字段在文档任何位置出现”就认定完整填充成功。

因此，**本模型与这一实例上，不加技能也能完成这类模板操作，没有观察到技能的额外收益。** 这不证明技能无用：只覆盖一个实例，relocation为Yes，没有检验No分支、其他模板、字体/格式完全保真或其他模型。也不能把来源论文的跨模型/实例汇总与本结果直接相减。

## 5. 三个案例现在支持多强的结论

| 案例 | 当前直接证据 | 可以保留的解释 |
| --- | --- | --- |
| [缓存回放](specification-skill-prefix-pilot-results-20261009.md) | A0/2，B/C/D各2/2；澄清声明task-local算法变体，输出数值与评分一致 | 材料中的算法约定能改变是否符合评分目标；不能分解纯规范与纯流程，也不能确认A违反原始S3FIFO标准。 |
| 对话图解析 | 原生全0/2是End边界；冻结参考一致性A0、其他2，但A仅有冗余选择文本 | 当前分数差异不足以证明语义能力改善；需要先定义可接受表示，避免把参考实现偏好当能力指标。 |
| Word模板填充 | 四组原生与额外内容检查全2/2 | 在本配置这一实例达到天花板，未观察到额外技能收益。 |

合计三个任务、24条成功模型轨迹，仍是探索性案例，不是24个独立任务。它们目前没有给出跨任务一致的技能增益消失规律。**更稳妥的研究问题应为：先区分任务目标约定、表示约定和真正执行错误，再估计材料对实质成功的影响。** 这比先挑存在有无技能分差的任务更可靠。

当前也没有证据值得给EGAB增加新的生成或检索模块。直接可用的改进是实验记录中标注材料新增约定及评分所采用的语义等价范围；暂不重写论文主张，不用漂亮的缓存单例支撑普遍结论。

## 6. 成本、运维修订与评分限制

| 任务/组 | input tokens | output tokens | 总tokens |
| --- | --- | --- | --- |
| 对话 A | 1406 | 3033 | 4439 |
| 对话 B | 2586 | 3007 | 5593 |
| 对话 C | 1634 | 2981 | 4615 |
| 对话 D | 2814 | 3325 | 6139 |
| Word A | 986 | 2156 | 3142 |
| Word B | 4614 | 2914 | 7528 |
| Word C | 1356 | 2539 | 3895 |
| Word D | 4753 | 2242 | 6995 |

成功请求报告用量42,346 tokens；一次网关失败无usage，其费用未知，不当作零成本。若加前一轮缓存，已知成功请求用量为65,227 tokens；无价格账单，不估金额。

运行前普通容器构建无法连接host代理，改为仅构建使用host network后成功；agent运行仍无网络。固定Python3.10+python-docx1.1.2+pytest8.4.1+graphviz0.20.3镜像，未装Graphviz系统可执行文件，四组提前获得相同说明并直接生成DOT源。不同于原生环境与BenchFlow完整agent，不能宣称官方benchmark复现。

网关恢复规则在第一次服务失败后追加，原始研究协议/manifest不重写。最多两次额外传输，仅对明确 `gateway_concurrency_limit` 且无输出的失败；实际只用一次。请求与响应分别保留，已有B/D程序不重跑。这是运维修订，非效果后的模型/提示词重选。[修订说明](specification-skill-expansion-transport-amendment-20261009.md)。

新增检查的参考偏好被事后审计发现，属于本轮限制；不事后覆盖冻结检查或拼成新的主成功率。所有生成程序及接口调用只在容器运行，评分文件仅在评分阶段挂载。

## 7. 候选审计与下一步门槛

本轮先审计后运行，以下候选未按模型效果筛除：

- GLM湖温：真模拟与精确指标，但需长程校准，成本高。
- 13F金融分析：有实质数值评分，技能附脚本，文字/工具尚未分离。
- 日程规划：主要目标和覆盖蓝色时段规则已公开，PDF几何与最优性尚未独立重算。
- 企业检索：检查预期答案被包含，未惩罚额外错误；不能直接作为严格检索成功指标。
- 举重Dots：数值测试读取Data输入重新算公式，与gold比较；未计算并验证输出Dots公式的实际含义。格式测试只检查部分公式存在，不足以证明每条计算正确。
- TicToc：初读pytest只有结构检查，继续读test.sh发现另调score_outputs.py；后者确实比较expected集合并按错误策略评分。**不能因pytest文件简单就排除它。** 尚未核验trace规模与技能中的边界语义，保留为更有潜力的下一候选；需把完整流水线作为审计单位。

下一轮优先检查TicToc的输入、完整实质评分与公开规则，若通过再运行。若无法合理分离任务规范与解题策略，就保留为知识/流程整包分析，不强行沿用纯规范因果叙述。已明确的Word天花板和对话表示边界，不通过重复运行、临时删End提示或换弱模型来制造收益。

按预先规模，16条扩展已完成，停止加样本。本轮已有可复核结果，也已说明为何它不能支撑更强主张。

## 8. 复核入口

- [冻结协议](specification-skill-expansion-protocol-20261009.md)、[manifest](../artifacts/specification-skill-expansion-20261009/manifest.json)、[调用前preflight](../artifacts/specification-skill-expansion-20261009/preflight.json)、[批次原始汇总](../artifacts/specification-skill-expansion-20261009/batch-status.json)、[完整性与传输统计](../artifacts/specification-skill-expansion-20261009/integrity-and-transport-summary.json)
- [对话原任务无技能原始结果](../artifacts/specification-skill-expansion-20261009/runs/dialogue-parser/r1-A/result.json)、[对话原任务加技能原始结果](../artifacts/specification-skill-expansion-20261009/runs/dialogue-parser/r1-B/result.json)、[Word无技能结果](../artifacts/specification-skill-expansion-20261009/runs/offer-letter-generator/r1-A/result.json)
- [主执行脚本](../scripts/run_specification_skill_expansion.py)、[冻结额外检查](../scripts/specification_skill_expansion_checks.py)、[网关恢复脚本](../scripts/resume_specification_skill_expansion.py)
- [对话澄清](../artifacts/specification-skill-expansion-20261009/clarifications/dialogue-parser.txt)、[Word澄清](../artifacts/specification-skill-expansion-20261009/clarifications/offer-letter-generator.txt)
- [SkillsBench下载记录](../artifacts/specification-skill-expansion-20261009/source/skillsbench/discovery.json)、[SkillLearnBench首批记录](../artifacts/specification-skill-expansion-20261009/source/discovery.json)、[第二批记录](../artifacts/specification-skill-expansion-20261009/source/discovery-second.json)、[选定资产记录](../artifacts/specification-skill-expansion-20261009/source/selected-downloads.json)

本轮只新增独立研究文件与运行产物，未修改上一轮冻结实验、upstream任务或评分器。
