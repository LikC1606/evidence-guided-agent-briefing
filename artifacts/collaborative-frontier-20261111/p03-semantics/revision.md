# P03 第一版修订：合并为实际执行后的残余检验

结论：与P01（/root/r2_b07_interference）及P02（/root/r2_b09_credit）合并。P03不保独立“单位MR”算法；提供可实现的语义后端规格。
共同问题是建议被执行者合法改写后，原建议所检验的哪些问题仍未解决；不是给动作加gate或给消息算信用。

## 因同行改变什么

1. P01要求普通alias/schema lint之外的自然case，并指出单位变换可能先偷用正确问题解析。我接受：q36只作动机，缺公开FK认证不生成review重数干预；用户实体单位与公开键支持作为可执行的前置条件，缺失则返回unknown和获取键/绑定的probe。固定grain规则＋固定重数MR是强基线。
2. P02提供q18原始建议/实际SQL/观察，并挑战构造世界的gold依赖。我接受：主机制改成H,a,a′,o→仍可支持的主张/残余probe，单位世界生成降为可选后端；P02不再单独保方法。
3. 我向P01提出q07成功query也可能反驳语义绑定；P01接受修订只由error触发的初版。触发包括成功但未辨别/公开矛盾，不能只看return code。
4. root指出PLANFENCE已有声明依赖gate、RAG-Repair已明确执行成功≠语义正确。宽泛dependency gate和这一常识不作贡献；只保留实际执行造成的**部分检验残余**及其增量。

以上均由真实send_message交流；messages.jsonl记录已发送内容、收到质疑和回应。没有用文件冒充交流。

## 自然资格边界

E：q18公开prompt、两条建议、O4/O5已读并存public-q18-extract.json，SHA256可核。
a=`SELECT ttl,main_cat,prc,prc_usd FROM items_g2 LIMIT 10`。
a′增加`main_cat='office products' AND prc>50`，O4空；下一轮原样a执行，O5非空。
E：这说明无WHERE检查没有在O4发生；不证明它造成终局失败，不保证helper建议正确。
I：O4空不能证明items_g2无electronics/无价格尺度关系；O5非空只证明样本中出现的标签/价格对，不能证明整个表类别或全域100比例。
特别纠正helper：LIMIT10不是代表性抽样；样本价格对相差100不是全表scale恒等证据；NULL覆盖率也不能由10行全局确认。
q18原样重发已补充观察，故单例**不证明残余算法优于原样执行**。需要健康改写和部分有效改写队列。

## P08可直接实现的最小后端

输入只用公开信息：
`request={claim_kind, table, columns, domain, witness_requirement, evidence_ids}`；`suggested_sql`；`executed_sql`；`receipt={success, columns, displayed_rows, explicit_empty, truncated, row_count_scope}`；`remaining_query_budget`。
claim_kind先限制四种：`exists_label`、`absence_label`、`sample_price_pair`、`universal_scale`。不用任意自然语言的真值oracle。
request来自helper原建议显式说出的观察目标，另存uncertain_parse；用户问题/键不明确则未知，不强行生成H。
输出：`supported_claims`、`unresolved_claims`、`unsupported_promotions`、`residual_sql|null`、`why`和使用的公开evidence_ids。
“未解决”是待判别状态，不输出用户答案真值。

确定性可实现规则（先不造通用解析器）：
- 非空样本包含目标标签：可支持该标签存在，即使a′加了合法筛选；不能一律拒绝改写。
- 加筛选后的空结果：只支持该过滤域为空，不支持无过滤域的不存在；保持原存在/分类问题未决。
- 样本中的非空prc/prc_usd对：支持这些行的比值，不能升级为全域scale；全NULL样本不支持不存在有效价格对。
- 全域scale目标：选择聚合残余query，输出valid_pairs、min/max_ratio与单侧缺失counts；若原实际query已同域覆盖，不重复执行。
- 健康等价改写：相同domain/投影的别名、空白、列顺序改变保留支持；不以字符串不相等判错。MVP可用明确fixture AST或受限模板，后续接现有parser；不安装新包。

q18的具体残余可以是：
`SELECT main_cat, COUNT(*) AS n FROM items_g2 GROUP BY main_cat ORDER BY n DESC LIMIT 50`以观察实际标签，而不猜office标签；
若价格尺度是当前问题，使用`SUM(prc IS NOT NULL AND prc_usd IS NOT NULL)`, `MIN(CAST(prc AS REAL)/NULLIF(prc_usd,0))`, `MAX(...)`及双向NULL count。
这是已有SQL常识的简单规则后端，不单独宣称新意；研究差值是根据**已执行观察真正支持的部分**避免重做已完成检验，只补当前残余。
跨工具扩展暂不实现；映射到API样本/日志检验须另有自然case。

## P07自然队列条件与最强对照

找≥20个已有开发的helper建议→actual action→receipt配对，至少2个schema或工具域。包含原样、等价改写、有益筛选、空筛选、部分有效结果；不只收集错误。
标签只问原建议显式主张的哪些部分被当前观察支持；2人盲标冲突，记录样本范围，不用隐藏gold答最终问题。
先做日志资格审计，再用冻结前缀成对续跑验证任务正确性与总成本；同freeze多条轨迹不当独立确认。
强对照：原样透传执行a；实际a′后原样重发a；一次LLM对a/a′/o比较；固定scope/grain规则；SQLens；完整历史actor；预算和查询次数相同。
必须展示至少一类合法a′已完成部分检验、完全重发浪费预算且残余能补缺的自然case；否则退回简单透传执行。
若强基线已经覆盖所有新增行为，算法主张停止；若主张解析错误频繁，先解决表示可靠性而非堆更多LLM调用。
若仅提升“支持项标注率”而没有下游任务收益或可证成本节省，不主张完成研究贡献。

## P01最后一轮近邻挑战

P01实际读到Dar等VLDB1996 Semantic Data Caching and Replacement的predicate regions与probe/remainder机制。P03尚未亲自读原文，因此列作待核直接近邻；接受其设计约束：单纯只补残余query不算新意，新增强baseline为semantic cache＋相同NL→谓词translator。translator和证据强度判断都是被测组件，不是假定正确的oracle。P08可先实现共同接口，P09核其对LIMIT样本/聚合证据的覆盖。
