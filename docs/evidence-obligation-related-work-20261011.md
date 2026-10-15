# 当前分析稿的定向相关工作核查

2026-10-11。**当前结果适合定位为具体任务义务的复核案例；尚不能定位为新的 SQL 评分方法、通用 agent 评分方法或先验增益方法。** 本轮只检索与阅读文献，没有新增模型调用、评分重放或 SQL 执行。

## 核查问题与证据标准

交付物是对[精简稿](../paper/evidence_obligation_analysis.md)的贡献定位。Light Search 只回答两项问题：

1. 多数据库 SQL 检查是否已经直接覆盖单实例结果匹配的局限？以方法的官方实现为证据，论文条目只核对元数据。
2. agent 任务评分与真实成功之间的差异是否已有直接近邻？以任务规范、评审过程与真实轨迹的审核方法正文为证据。

E 表示已读正文直接支持，I 表示从已读证据与本项目结果推断，? 表示未核实。下面的比较不是完整综述，也不证明未列出的研究不存在。

## 直接证据与区别

| 工作 | 已读证据（E） | 与当前稿的关系（I） |
| --- | --- | --- |
| [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/)；[方法官方实现](https://github.com/taoyds/test-suite-sql-eval) | 官方 README 明确提供测试数据库与 test suite execution 评分；称其为语义准确率更紧的上界，并说明测试套件生成依赖参考查询。方法证据来自 README，ACL 条目仅用于论文标题、年份与链接核对。 | BIRD 每题两个人工变体沿用已有检查思路。现有结果是有限案例及前瞻负结果，不是新的测试套件生成算法。 |
| [SkillsBench](https://arxiv.org/html/2602.12670v1) | Task Specification 定义确定性断言及数值容差，以保证评分可重复、避免模型裁判波动；Human Review 明确要求检查数据、oracle、技能质量及防作弊，包括利用 verifier 实现的捷径。 | 确定性保证评分行为可重复，不证明断言覆盖全部任务义务。两处输入对应漏检补充具体实现证据，不能推翻原论文总体技能增益。 |
| [AgentRewardBench](https://arxiv.org/abs/2504.08942)，v2 | 第 3 节与 §3.1 描述专家核查真实 web agent 的截图、动作与推理并给出成功标签；§4.2 将错误接受纳入 precision，区分 false positive 与 false negative。正文已通过官方 PDF 阅读，未以摘要替代方法证据。 | 审核自动评分与实际成功的一致性已有直接先例。当前结构化文件的原始数值／事件身份对应是更窄的检查对象；两个人工探针没有它的自然轨迹证据。 |

最小正文定位摘录：

- SQL 官方 README：`test suite calculates a tighter upper-bound for semantic accuracy efficiently`；`you SHOULD NOT change the gold query, since test suite generation is dependent on it`。
- SkillsBench：`Deterministic test scripts with programmatic assertions`；Human Review 列出 `exploiting verifier implementation`。
- AgentRewardBench §3：`expert annotators carefully reviews the screenshots, actions, and the agent’s reasoning chains`；§4.2：`failed trajectories added to the dataset due to poor LLM judgments`。

## 对稿件的决定

**保留两项输入对应义务漏检作为案例中心，将 SQL 的事后差异反转与新题未确认作为补充证据。** 不以重新命名输入对应检查来声称方法创新，也不将构造探针与自然错误合并计算误判率。

上述三项工作共同说明：多实例检查、确定性断言与真实轨迹审核都有既有基础。当前值得追加的证据是所选任务的真实交付物是否违反同一项输入对应义务，以及补充核对是否改变它们的判定。这是推断（I），尚不是已经完成的结果。它应优先使用可获得的归档输出，不再启动已停止的字典／提示消融。

实际来源文件必须与输出或轨迹对应；输入字节未匹配、文件缺失或实体来源未确认的运行应标为未知，不能当作错误或正确。这一要求可避免再次把主表缺行误解释为完整输入欠定。两处构造遗漏本身不保证真实输出审核一定能产生新结果。

## 未核实与停止范围

Reward Hacking Benchmark 的检索得到候选，但两个正文入口读取失败，该分支没有正文证据，标为 ?，不引用其方法或结果。AgentRewardBench 的 OpenReview 入口只返回浏览器验证页，同样不算论文阅读；随后从官方 arXiv PDF 取得方法正文。SQL 的 arXiv 入口失败，方法依据转为成功读取的官方实现，没有重试同一失败入口。

未进行穷尽检索、独立专家复核、现行榜单重评分或具体投稿场次审核。不能据此宣称本案例组合为首次发现、已具备投稿充分性，或更正将改变技能收益和模型排序。本轮停止于完成这两项定位问题。

## 阅读记录

检索与成功／失败记录位于[本轮目录](../paper/analysis/results/evidence_obligation_related_work-20261010/)；目录沿用核查启动时的日期。

- [问题与证据标准](../paper/analysis/results/evidence_obligation_related_work-20261010/need-map.json)
- [SQL 官方实现阅读](../paper/analysis/results/evidence_obligation_related_work-20261010/sql-code-read.json)与[ACL 元数据](../paper/analysis/results/evidence_obligation_related_work-20261010/sql-acl-read.json)
- [SkillsBench 正文摘录](../paper/analysis/results/evidence_obligation_related_work-20261010/skillsbench-read.json)
- [AgentRewardBench 官方 PDF 方法摘录](../paper/analysis/results/evidence_obligation_related_work-20261010/agent-reward-pdf-read.json)与[完整提取文本](../paper/analysis/results/evidence_obligation_related_work-20261010/agent-reward-v2.txt)
