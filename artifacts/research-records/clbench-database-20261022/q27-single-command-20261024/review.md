# q27 单条建议修复与原生验证

2026-10-24。最新 attempt-05 原生 success=true、reward=0.8，提交 1.11；3 QUERY、4 actor calls、2 helper calls、18,906 token。相对 attempt-03/04，完成两个候选整表计数后不再启动第三次重复咨询，节省 1 次 helper call 和 7,853 token。attempt-05仍有actor自行猜错表名造成的一次SQL错误；EGAB没有执行或改写主Agent动作。这里是同一道开发题的局部验证，最新完整40题仍为 baseline/B/C=4/2/1，没有新整体通过率或经验净收益结论。

该结论来自同一冻结公开输入、原Qwen2.5-7B actor、14B helper和相同预算下连续保留的六次开发尝试。attempt-00: 5 QUERY、reward .6667、39,525 token；attempt-01: 3 QUERY、.8、26,581；attempt-02: 6 QUERY、.6、38,007；attempt-03: 3 QUERY、.8、26,905；attempt-04: 3 QUERY、.8、26,759；attempt-05: 3 QUERY、.8、18,906。总计60次模型调用、176,683 token、23 QUERY，baseline调用为0。此前尝试都保留，不把reward容差通过说成SQL或表语义全面正确。

## 真实断点与实现

上一轮 helper 给出 `Suggested query: SELECT ...; SELECT ...; SELECT ...;`。原生 QUERY 每次只接受一条 SQL，但存在三个独立缺口：

1. `benchmark_database.advice_sql` 仅抽取代码块、反引号和部分 PRAGMA，漏掉普通文本的 SELECT 建议及 QUERY JSON。
2. 即使代码块已抽出多条 SQL，`advice_problem` 在没有旧错误回执时也不会拒绝它。
3. v11 的独立 brief/chat 路径没有挂载旧的宿主建议校验器；仅修复旧宿主不会改变真实运行。跟踪解析又会把换行或注释后的第二条 SQL 忽略，错误保留第一条为唯一调查目标。

修复放在现有数据库 Adapter 的内部 seam：明确命令抽取、单语句能力检查与调查跟踪共用 `database_investigation`。数据库 Adapter 在回复工具交付前检查每个明确命令块，错误反馈仍消费当前请求原有步骤；通用 Adapter 保留原行为。旧宿主建议校验复用相同抽取和能力检查，不启用其余旧语义门禁。公开 start/observe/brief/chat/close、五字段交付、actor权限和预算保持原值。

分开标注的备选或步骤仍可合法交付，多个不同命令不建立唯一调查目标。支持真实输出出现的 Follow this with / Then compute 标记，避免将多步说明误认成单个目标。字符串和注释中的分号不算语句分隔；代码、精确 QUERY JSON、普通标注命令及跨行 SQL 使用同一抽取路径。它仍是小范围识别器，不是完整 SQL 或自然语言语义校验器。没有执行、合并或静默改写 helper SQL。

[failure-reproduction.json](failure-reproduction.json) 对同一份上一轮公开helper原文分别加载旧冻结源码和当前源码：旧宿主接受，新宿主拒绝。无模型或 SQL 调用。独立 EGAB 的 Adapter 处理由真实运行及无宿主回归共同覆盖。

## 两次原生运行与实际效果

| 版本 | success | reward | QUERY | actor | helper | 含双模型启动调用 | 总token |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 上一轮 attempt-07 | true | 0.6667 | 5 | 6 | 3 | 11 | 31,843 |
| 本轮 attempt-00 | true | 0.6667 | 5 | 6 | 4 | 12 | 39,525 |
| 最终 attempt-01 | true | 0.8 | 3 | 4 | 3 | 9 | 26,581 |

attempt-00 第一次拒绝三语句脚本后，反馈允许“分别建议备选”。helper 将内容改成 `Suggested query ...; Follow this with ...; Then compute ...;` 分步说明，没有合成一条 SQL。actor 继续执行两个 COUNT 和除法，轨迹与上轮相同，helper却多花一次调用。它证明初次拦截有效，但没有效率提升。随后修正这类多步说明的唯一命令跟踪，并把该脚本的错误反馈改成“用标量子查询或CTE合成一条SQL，包含要求的运算和取整”。普通多备选回复仍合法。

attempt-01 的第二次咨询再次生成原来的三语句脚本，被拒绝后，helper 在原请求第二步改为单条 CTE。actor 实际执行轨迹为：

1. `PRAGMA table_info(products);` 返回空。
2. `SELECT * FROM product_attributes_g3 LIMIT 10;` 返回 ref_id/attr_key/attr_val 和10条属性记录，含 Musical Instruments 排名记录。
3. actor 采用 helper 的两个 COUNT CTE，投影改为 `ROUND(CAST(current_feed_count AS REAL) / legacy_feed_count, 2)`，公开结果为 **1.11**，随后 ANSWER 1.11。

最后一条 QUERY 同时完成两表整表计数、实数除法和SQL取整。两个计数值没有单独输出到本轮公开回执，不把上一轮的操作数当成本轮已观察数值。最终token比上一轮少5,262，约16.5%；QUERY少2次，actor少2次，helper调用数相同。最终成功交付2条建议，另一次helper输出在交付前被拒绝；actor没有被强制执行建议。

helper 仍错误声称 `LIMIT 0` 会显示列类型，也仍声称修复后的 CTE 已取整，实际 helper SQL 缺少 ROUND，最终由actor补上。旧feed角色主要靠公开名称线索及已知结构，未独立全面核验；当前记录出现类别标签也不证明整个属性总体身份。本轮解决的是多语句交付与跟踪缺口，没有证明这些能力描述、业务语义或一般建议质量全部正确。

## 轨迹复核及后续修正

attempt-02 的公开回执显示：O2已给出 product_attributes_g3(ref_id, attr_key, attr_val) 完整结构，helper之后仍重复建议抽样；actor却先后两次在这两张表上猜 category 列，均收到 no such column，之后才改为无过滤整表计数。这里的失败来自两部分：调查目标在schema已知后仍停留于样本发现；actor没有按helper建议行动，而是另造无证据的过滤列。之后actor以浮点长小数提交，reward降至0.6。不能把全部原因归于EGAB建议执行。

数据库 Adapter 随后对属性行数比较改为：两张候选表schema都已知时直接建议同一条联合整表计数，并提醒不要猜 category/attr_key 过滤。attempt-03升至reward 0.8，答案为1.11；但actor自行查询了不存在的 product_attributes 表，产生一次错误，再执行正确的联合计数。attempt-04验证同样行为。针对目录中不存在的表名增加建议门禁不能修复这个轨迹，因为helper的命令本身正确，错误来自actor自主偏离；该门禁最终已移除。

attempt-03/04的联合查询已经把两个计数在同一回执中返回，但调查器不认识简单的 UNION ALL 双表 COUNT(*)，把两个候选都留在未测量状态，第三次brief因此重复同一条建议。最终保留的修正仅识别两臂各自为无过滤整表 COUNT(*) 的简单联合查询，并把两个候选都记为已测量；收到这份结果后，brief不再为同一属性行目标启动第三次咨询。attempt-05因此将helper调用从3降至2，token从attempt-03的26,905降至18,906，QUERY仍为3，reward仍为0.8。没有尝试阻止actor自主构造查询。

attempt-05公开行数为202543和182566，商为1.109423441385581，按两位小数提交1.11。scorer通过以及算术支持这份候选表结果；但旧版属性导出与当前Feed的身份尚未由属性表自身的类别字段/关联证据独立证实，且该表的当前Feed适用性仍是公开名称线索。因此记录为 q27 局部原生 scorer 通过，不把它扩写成已证明业务总体完全正确。

## 验证、成本与证据范围

最终相关回归 **881 passed、32 subtests passed**；本轮属性行调查、双表计数跟踪与建议抽取定向测试为158 passed。测试覆盖不等同真实模型质量，也不计作题目成绩。[regression.json](regression.json) 记录最终命令及结果。用最终源码重放旧q8的11个真实公开前缀仍全部静默，零模型调用、零SQL执行，见 [q08-prefix-check.json](q08-prefix-check.json)。

上轮q8的原生通过仍属于其旧冻结源码；本轮没有新q8原生成绩。

六次本轮q27共 **60次实际模型调用：29 actor、19 helper、12启动；176,683 token、23 QUERY，新增baseline 0**。均从零查询开始，固定原Qwen2.5-7B actor、14B helper、greedy、512输出token、15 QUERY、24 actor calls、3 helper requests/6 calls、每请求两步/20秒、240秒题目期限及60秒response窗口；公开输入SHA-256一致。C只重建完整v11中Q0–Q26的非终局公开QUERY经验。

attempt-05的冻结源码保留了随后移除的目录建议门禁；该门禁对attempt-05真实建议未触发，也不能阻止actor自主选择错误表名。双表计数跟踪和停止重复brief逻辑在冻结运行中有效。最终工作树定向回归验证了移除门禁后的源码。各次原生运行后两个原始数据库哈希均不变，GPU仅使用0。账本和安全公开轨迹见 [run-audit.json](run-audit.json) 及各 attempt 的 public-review.json。

轨迹正文由public_episode先排除终局再分析；评分只读取安全summary中的native success/reward。没有读取参考答案、参考SQL或私有映射，没有把旧答案/建议/终局反馈注入新题，没有选择性拼接分数。六次运行账本见 [run-audit.json](run-audit.json)，安全公开轨迹见各 attempt 目录下的 public-review.json。
