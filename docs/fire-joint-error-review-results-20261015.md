# 三种策略共同错误的逐题来源核查

完成全部 9 道共同错误的核查，读取 12 个公开来源页面中的 7 个，保留 5 个读取失败。发现 1 个具体的正文取证机会、1 个来源与标注方向冲突，其余涉及定义、归属、范围、标注解释或未核验来源。不能把这 9 题一概当作检索失败，也不能据此修改标签。

这些题是此前 80 题中“仅首轮、普通补查、针对性补查”均不符合原标签的案例。选择依据已经包含结果，故本轮是开发错误审计，不是新算法评测。使用 `deep-research` 的来源读取流程，不调用生成模型、不提交新搜索、不重跑 agent。

| 题号 | 核查结果 | 对下一步的影响 |
| --- | --- | --- |
| 0029 算盘耗能 | EBSCO 正文明确写算盘使用的能量可忽略，与原 False 标签及“大量耗能”的修订方向冲突。 | 先复核标注；不为迫使答案变 False 继续检索。 |
| 0042 类星体定义 | NASA 正文描述物质吸积产生类星体辐射。将其定义成“两超大质量黑洞合并的闪光”有机制/定义混淆嫌疑。 | 仍需区分合并可能触发活动与类星体的定义，不能直接改标签。 |
| 0047 中子星/黑洞磁场 | 已检索到的专业问答正文含比较答案；摘要只保留提问或截断的比较。 | 具体候选：打开已命中的来源，恢复答案与比较范围。 |
| 0099 蛋白质与太空 | 正文讨论太空飞行中的生物作用，但原 claim 没有说明太空中的何种过程。 | 需要原问答上下文；不能自行限定为宇航员生理或所有宇宙过程。 |
| 0214 USDA/桃子产量 | UGA 正文支持约 1.3 亿磅的数量，但不能证明“据 USDA”这一归属。 | 缺的是带日期、单位与出处的 USDA 记录；找不到归属也不等于反驳。 |
| 0217 Georgia 桃业历史 | 原 False 标注的修订只将“a major”换成“one of the major”。历史正文未成功读取。 | 这个改动没有清楚解释真值为何改变；事实仍未核验。 |
| 0388 BPE 随机加密 | Hugging Face 作者课程描述按顺序应用学习到的合并规则，不直接支持随机加密的表述。 | 对普通固定规则 BPE 的解释存在疑点；仍需排除原语境指特殊算法的可能。 |
| 0406 议会专员任命 | 缓存摘要指向议会决议/议员任命，与 Speaker 归属不同；官网正文 403、二手来源也读取失败。 | 保留未核验，下一条直接证据应是相关议事规则或任命决议。 |
| 0547 招聘责任 | Workable 正文区分招聘者管理流程与招聘经理作最终决定；原 False 标注的修订与原句相同。 | 不能把“管理整个流程”替换成“拥有最终决定权”来判断；需复核 entire 的范围及标注依据。 |

## 已定位的正文取证机会

0047 的 [Astronomy 专业问答](https://www.astronomy.com/science/ask-astro-do-black-holes-have-stronger-magnetic-fields-than-neutron-stars/) 已在原检索记录出现。正文说：

> So, magnetic fields do exist around supermassive black holes, but their source is the accretion disk, not the black hole itself.

并在 M87 的例子后继续：

> But that is a tiny magnetic field compared with the magnetic fields around pulsars and magnetars. In particular, magnetars retain the strongest magnetic fields in the universe, at a thousand trillion times stronger than Earth’s field.

这是“搜索已经定位相关来源，摘要却未提供完整回答”的可观察缺口。它仍不证明所有中子星与所有黑洞环境之间的普遍排序，也不证明 agent 打开页面后必然改对。原 claim 的广泛比较必须保留，不能将文中个例扩成全称结论。

同一次核查还看到取证的另一种边界：UGA 正文能补齐桃子产量，但即使数字匹配，也没有自动补齐 USDA 归属；正文更多不等于证据要求全部满足。

## 对 EGAB 候选的具体启发

可保留一个尚未验证的先验假设：当搜索结果命中直接问答或相关权威页面，而摘要只有问题、背景或截断的核心回答时，打开来源可能比继续改写查询更有价值。其竞争解释是：正文仍不覆盖原声明，或额外文本引入范围混淆，读取反而增加成本与损害。

最小判别实验应按公开的 claim、标题和摘要选择全部符合条件的页面，冻结选择后再看新结果；包含原本答对的控制题。比较同预算的继续搜索和打开已命中页面，保留原标签及所有失败，记录实际恢复的关系/范围、最终答题收益、损害和获取/模型成本。不能只拿已知的 0047 作为“验证集”，也不能把本文读取到的答案做成该题的增强先验。

本轮不启动这个实验：目前只定位到一个明确的开发例子，还没有建立按公开条件选择、覆盖正确与错误题的测试队列。下一阶段先检验该获取缺口在完整候选池中是否存在足够覆盖；若覆盖不足，就不扩成模型实验。

## 证据边界与验证

逐题复核属于单一作者/模型审阅，没有独立人工仲裁。所有标注原样保留，不重算“修正标签准确率”。E/I/? 分别表示正文直接支持窄结论、由已读材料作出的解释、尚未核验；它们不是 claim 真值标签。

读取失败的页面没有作为正文证据：议会 FAQ（403）、Institute for Government（代理连接失败）、Georgia Encyclopedia（读取器拒绝 URL）、Explore Georgia（读取失败）、Hugging Face 课程网页（读取失败）。最后一项的同章节作者仓库原文成功读取，作为替代来源保留；失败记录未覆盖。

审计脚本成功执行，检查全部且仅有 9 道共同错误、每条正文引文的精确字符位置、原始标注保留及失败来源保留，并保存输入、读取快照、代码与结果哈希。新增生成调用 0、新搜索查询 0、新 benchmark 评测 0、修改标签 0。没有新的 EGAB 准确率提升结论。

记录：[逐题审阅及精确引文](../artifacts/fire-joint-error-review-20261015/review.json)、[来源目录与可引用 URL](../artifacts/fire-joint-error-review-20261015/source-catalog.json)、[汇总](../artifacts/fire-joint-error-review-20261015/summary.json)、[哈希](../artifacts/fire-joint-error-review-20261015/provenance.json)、[审计脚本](../scripts/audit_fire_joint_errors.py)。
