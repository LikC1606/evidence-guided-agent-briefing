# P0–P3 顺序实施与真实恢复诊断

2026-10-24。已实施任务条件、受限类别经验、单目标调查接续、明确对象检索和属性组合；真实运行确认默认入口及成功回执接续生效，尚未证明任务收益。主 Agent 和 helper 均为原 Qwen2.5-7B，未重跑 baseline、提交原生 ANSWER 或评分。

## 已实施及确定性验证

| 顺序 | 实现 | 证据及边界 |
| --- | --- | --- |
| P0 | 计数实体取自谓词前的名词片段；显式传递统计量；简单 AVG 对 median 产生非阻断提示 | [公开原件复核](p0-public-check.json)：q35 现在为 brands，不再为 reviews；词法摘要不覆盖原题其他条件 |
| P0 | 超预算类别观察仍保存一份部分画像，单列 NULL 和遗漏数 | q17:O6 的32个标签及NULL，现在保存8标签、遗漏24，complete=false；空、过滤、连接和排名不升级为域知识 |
| P1 | 唯一明确命令形成一个私有调查目标，严格匹配后续同阶段回执 | 保留字面值及 LIMIT/OFFSET；不执行SQL、不认定采用或目标完成；多命令/否定/泛泛建议不自动跟踪 |
| P1 | 候选、近期执行和调查命令中的明确表名优先检索 | [q39重建](p1-q39-retrieval.json)：items_g1首选检出，来源Q21:O7；零新模型及SQL，不是新成绩 |
| P2 | 组合同字段结构及受限类别画像，区分结构已知/编码未知/已有值观察 | Interface测试验证跨题取回及资格；迁移后新结构不刷新旧编码，不推断单位、业务含义、数据集或连接覆盖率 |
| P3 | 相同公开切片分别运行B/C默认和candidate路径 | 见下面两轮四路轨迹；候选先讨论、原提案不执行，必须再由actor生成新提案 |

真实首轮发现并补修三处实现缺口：属性调查不再只看最后一条回执；重复同字段结构先合并、未知项优先后再限三条；明确标注的普通文本命令也可建立调查。后者来自第二轮实际建议，没有加入人工SQL或强制采纳。

最终相关回归为 **797 passed、32 subtests passed**，包括会话/stdio、调查、类别投影、任务条件、检索、冻结、baseline复用及agent行为，含ALFWorld冻结专项。未重复全仓历史归档检查，不宣称全仓全绿。

最终wheel构建通过；21份冻结源码与wheel内文件逐字节哈希相同，仓库外导入EGAB及新调查模块成功。产物：`/tmp/egab-ordered-improvements-wheel-final-20261024/evidence_guided_agent_briefing-0.1.0-py3-none-any.whl`。git diff --check通过。

## 实验合同

[prepared](prepared/manifest.json)、[prepared-v2](prepared-v2/manifest.json)、[prepared-v3](prepared-v3/manifest.json)分别保留各阶段21份源码、runner和公开输入。三轮public-inputs逐字一致，模型及配置一致；v2相对首轮仅改变Session、领域Adapter和assistance三份源码；v3相对v2仅改变命令识别模块。最终21份冻结源码逐一与工作树匹配。v3的runner增加明确选择分支的准备参数，只运行B-default，不覆盖前两轮。

公开前缀为C q10的O1–O7。C另按Q0–Q9非终局公开回执重建typed经验；B无跨题经验。actor只接收重编码的七对QUERY/observation，旧ASK正文和建议不重放；已知一次旧ASK仍计费，故初始actor_used=8、queries_used=7。每路最多再16次actor和8次QUERY，brief/chat共享新3请求/6调用预算，任务新期限240秒。重建未恢复旧helper消耗及讨论状态，不能叫原v10精确续跑。

数据库为原products.db，SHA256为`edf8ee80ff125de0bfd6c37a1d185efa9e3037ce28eb1bd1d32ae0829bd264a6`。三轮运行前后相同。执行器只读，最多50行、10秒；错误和空查询也消耗余额。未读取参考答案、参考SQL、私有字段或官方映射。最终答案仅记录为文字，未提交、未评分。

## 两轮四路结果

| 轮次/分支 | 新actor/helper调用 | 新SQL成功/错误/空 | 轨迹含义 |
| --- | ---: | ---: | --- |
| 首轮 B-default | 4/0 | 3/0/0 | 持续统计main_cat，最后回答类别Musical Instruments；未观察品牌 |
| 首轮 C-default | 4/0 | 3/0/0 | 同上，默认咨询一直静默 |
| 首轮 B-candidate | 7/4 | 0/5/0 | helper泛称查属性表，actor五次使用不存在的brand，最后表示无法确定 |
| 首轮 C-candidate | 3/1 | 1/0/0 | 把ref_id重命名为brand，记录产品ID作为答案 |
| 第二轮 B-default | 5/3 | 2/2/0 | 默认交付PRAGMA；actor实际执行，但成功后静默；最后缺brand报错后回答Fender |
| 第二轮 C-default | 6/3 | 3/2/0 | 实际读取两张属性表；helper仍重复建议这些结构；actor删掉main_cat条件后才查到Fender |
| 第二轮 B-candidate | 8/3 | 3/2/0 | 读取属性结构后仍有缺brand错误，最后回答AT-A-GLANCE，未建立instrument范围依据 |
| 第二轮 C-candidate | 5/4 | 2/1/0 | 两张属性表结构读取成功后，仍查询不存在的brand并直接回答Fender |

原始结果：[首轮汇总](run/summary.json)、[第二轮汇总](run-v2/summary.json)。SQL执行成功不等于原题答对；品牌字符串看似合理也不能作为提升证据。candidate改变咨询时点、消息和调用数，本轮样本不足以把差异单独归因为候选讨论，也没有稳定收益。

## 普通文本命令修复后的单路真实验证

第三轮仅重跑B-default，保留相同公开前缀和预算，[结果](run-v3/B-default/result.json)、[轨迹](run-v3/B-default/trace.jsonl)、[汇总](run-v3/summary.json)完整记录：

1. 第148行：默认入口以property_investigation交付`Suggested query: PRAGMA table_info(attrs_g1);`。
2. actor先猜name列，第151行报错；helper再次交付同一精确PRAGMA。
3. 第166行：actor实际执行PRAGMA成功，完整结构为ref_id/attr_key/attr_val。
4. 第178行：同一命令的真实成功回执触发investigation_result，保留原建议目标，已不再静默。这是自动helper、实际actor、真实SQL和新helper解释的路径。
5. helper却说“structure may not be as expected”，又为检查结构和键建议`SELECT * FROM attrs_g1 LIMIT 10;`；结构已经完整，建议的理由仍不准确。第181行actor实际执行，观察到了Brand键及值。
6. 三次helper请求已用完。actor随后猜测attrs_g1与不同items表的连接，前两次为空，第三次取得11个品牌行；未做COUNT/排序便把首行Grover作为“最多”的答案。这里只能证明答案缺少对应聚合依据，未核对真实标准答案。

因此，成功回执的技术接续已真实验证，解释与后续决策质量仍未通过。未增加helper预算掩盖浪费，也未继续反复跑同切片。

## 成本与下一阶段验收

三轮分别为24/38/11次实际模型调用，76,056/143,490/33,910 token，12/17/6次新SQL。合计 **73次调用（49 actor、21 helper、3启动）、253,456 token、35次SQL**，模型生成累计73.75秒。启动共123 token已包含；外部模型API费用为0，GPU费用未计价。三轮ledger/calls及各分支trace均保留，没有导入历史成本为新成本。

当前证据支持三项结论：确定的任务解释/观察损失已修；默认入口和唯一命令接续现在有真实执行证据；helper仍会重复已知信息，actor仍会猜列、猜连接或忽略目标统计。增加调用和返回看似合理的品牌都不能替代任务收益。

下一阶段应先验证helper能用已知结构选择有区分力的属性值/覆盖率观察，以及actor能保留原题范围与排名目标，再扩大到不同失败类型和新样本。完整顺序benchmark仍需复用已有baseline，分别报告答对数、已正确任务受损及调用/查询成本；本轮没有新的完整benchmark通过率。
