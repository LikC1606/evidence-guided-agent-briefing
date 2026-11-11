# B10：SQL 超时恢复会不会掩盖原有测量错误，并引入新的分母错误？

结论：**有条件保留一个经验研究问题；淘汰“新语义修复器”作为当前创新主张。**
q36 提供了自然开发轨迹中的具体机制；一次轨迹不能证明发生率、超时因果或方法收益。
最有用的贡献候选是解释性能反馈与测量正确性如何错位，并检验普通静态检查是否已足够。
本轮不把 relationship_unverified、SQL 修复规则或新缩写当创新。
标记：E=直接读到/运行观察；I=据可见证据推导；?=尚未验证。

## 1. 真实失败资格与可核对先后

E：输入是既有公开开发记录；四个输入路径、SHA256、stage 写在 raw-result.json。
q03/q07 是不同 attempt 的开发记录；q27/q36 来自同一 ordered-fixes freeze。
没有读取隐藏评分器、标准答案、生产数据库，也没有新模型调用。
完整 q36 公开任务、12 条 QUERY/observation、3 条 delivered advice 和公开保留 schema 在 public-q36-extract.json。
定位使用 receipts 的 evidence_id；O 编号从1起。

q36 问：electronics **产品**中，有已记录平均评分和正价者，平均评分≥4.5的百分比，保留1位小数。
它的公开 items_g1 schema 有 ref_id、avg_rtg、prc，**没有 item_id**；fdbk_g1 有 item_id、rtg、uid、body、ts。
不依赖隐藏答案，也不先假定 g1 是 electronics，就能审查下列语义问题。

|先后|实际公开交互|能支持的结论|
|---|---|---|
|Q36:O2|`SELECT COUNT(*) FROM fdbk_g1 WHERE rating >= 4.5 AND list_price > 0`；无 rating 列|E：显式列错误|
|Q36:O3|`SELECT AVG(rtg) FROM fdbk_g1 LIMIT 10`；返回4.191995697694134|E：执行成功；I：LIMIT限制聚合输出，并未取前10个输入|
|O3后的helper|“The 'rtg' column ... represents the average customer rating. The average of the first 10 values is approximately 4.19.”|E：把一个全表review平均误述为前10值；该结果不足以确认产品平均评分字段|
|Q36:O4|`SELECT COUNT(*) FROM fdbk_g1 WHERE rtg >= 4.5 AND item_id IN (SELECT item_id FROM items_g1 WHERE prc > 0)`；10s timeout|E：review行粒度和未限定内层item_id在超时之前已经存在|
|Q36:O5|同上在子查询末加`LIMIT 100`；返回252574；O7/O9重复同SQL|E：首次timeout后的改动恢复了可执行结果；不能推断actor内心或正确性|
|Q36:O6/O8/O10|产品正价COUNT返回7867；O6在聚合后有LIMIT100，另两次无LIMIT|E：公开结果相同；不是证明前100个产品的分母|
|Q36:O11|`SUM(CASE WHEN rtg>=4.5 THEN 1 ELSE 0 END)*100/COUNT(*)`，FROM fdbk_g1，WHERE rtg>=0，原IN子查询；timeout|E：最终比例仍以review行为单位|
|Q36:O12|改为WHERE rtg>=4.5，且IN子查询加LIMIT100；返回100.0|I：在非空结果上，分母先按分子阈值筛完，比例结构性等于100%|

E：probe 用原记录保留的两个完整 schema 建**零数据行**的内存SQLite，只执行 EXPLAIN QUERY PLAN。
4条含IN的原SQL（O4/O5/O11/O12）全部报告 CORRELATED LIST SUBQUERY。
把内层投影最小改为 `items_g1.item_id` 后，4条全部编译报 `no such column: items_g1.item_id`。
因此内层未限定item_id向外层绑定不是仅凭字符串猜测；引擎版本为SQLite3.45.1。
I：子查询在正价产品行上重复投影同一个外层item_id，意图中的产品关联退化成是否存在正价行。
I：在本例这种外层常量投影中，正LIMIT100不会改变“是否存在匹配值”；它**并未抽样100个产品**。
所以不能把本例LIMIT改动写成已证实的抽样偏差；初始错误也不能归因于timeout。
真正可见的新增语义错误是O11→O12的分母阈值变化；LIMIT只让原错误更快得到数值结果。

E：cheap audit共审4条选定轨迹：q03 15条QUERY/9条显式错误；q07 10/0；q27 2/0；q36 12/3（其中2次timeout）。
这些是机制定向选样，不能汇总为总体发生率，也没有隐藏准确率。
q07成功执行的零计数反复出现，未执行目标“高于平均价的比例”；q03主要消耗在显式语法/列错误。
它们支持区分“执行成功”和“完成目标测量”的必要性；不独立证明本候选的超时机制。
q27作为同freeze的对照轨迹保留；不借它声明正确答案或做收益对比。

## 2. 一次实质pivot与最近工作重叠

初始方向是语义保持的超时SQL修复。读到原始方法后，**不保留这一宽方法方向**。
EquiTrace已经证明schema约束下的SQL等价性；SQLens已经融合DB/LLM信号并按NL意图审计修复；MRSQLGen已有逻辑分解与约束显式化。
仅加字段检查、分母规则、变形测试或原查询保护都不足以成为本候选的贡献。

|原始方法/版本|实读与具体重叠|本候选剩余差值|
|---|---|---|
|SQLens, arXiv2506.04494v1|§3.1–3.4及附录B：语义错误、错误子查询、DB+LLM信号、原/改查询审计|?：尚未看到已读段落对timeout前后“可执行率与目标测量分离”做干预；不是证明整篇不存在|
|MRSQLGen, FSE2026|§5.3–6：26规则，逻辑分解、限制显式化、跨结果关系检查|不再提出通用MR新方法；只可作比较系统|
|EquiTrace, arXiv2610.30100v1|§2–3及§4.1：schema验证、rewrite证明、约束侧条件、UNKNOWN|证明SQL对SQL等价，不能单独证明原SQL符合NL；本例LIMIT可能保持错语义，仍须NL对照|
|SWE-SQL/BIRD-CRITIC, arXiv2506.18951v2|§2–5：保持用户意图的SQL修复，SQL-ACT、真实issue复现、单元测试|已有适合外部复核的问题与框架；?：未审其公开轨迹，不能声称同机制已有发生率|

额外读到Microsoft Verified LLM-Based Query Rewriting的摘要，未获得方法正文，不计入4篇正文。
所有实际阅读范围、URL、版本和缺口见 sources.md；未把搜索snippet当方法证据。

## 3. 保留的问题、强对照与可证伪预测

问题：在已有测量错误的SQL上，性能恢复是否更容易把显式失败改成“有数字但偏离任务”的结果，且后续比例修复继续污染分母？
这允许得到有价值的经验结论，无须先造新算法。
I：q36是该机制的存在性线索：初始粒度/捕获错误→timeout→局部加LIMIT→成功计数→比例再次timeout→阈值污染→100%。
?：这条链是不是普遍、是否由timeout反馈而非一般迭代造成、是否影响最终答案，均未验证。

最强简单对照必须首先出现：所有列按词法scope完全限定；对意外外层捕获报警；检查比例CASE条件是否已由WHERE蕴含；解释聚合后LIMIT。
这套检查在本例足以暴露关键问题，**不是新研究算法**。
另比较SQLens与普通“逐项按原NL检查统计单位/总体/分母”的一次自检，预算相同；MRSQLGen作为较贵比较项。
无论修复多少，都须报告健康查询的误报/误改；EquiTrace的UNKNOWN不能当不等价标签。
语义保持优化原错SQL也不能作为最终正确性的证据。

可证伪预测：在相同前缀、任务和总token/QUERY预算下，timeout反馈相较得到执行结果反馈，会增加“消除显式错误却引入/保留目标测量偏差”的转移。
先单列原有错语义与新增错语义；不能把每个timeout后的错都算timeout造成。
如强静态对照已充分降低风险，则贡献最多是经验诊断或简单最佳实践，不追求复杂方法。

## 4. 最小决定实验和停止规则

第一步无需新模型：另找≥20个公开开发repair轨迹，至少2个schema/来源，按实际timeout前缀选样并冻结；保留成功恢复和失败恢复。
先标注scope捕获、统计单位、eligible总体、分子/分母与最终输出；不能只靠非空或SQL对SQL等价打标签。
本轮没有这些额外独立轨迹；BIRD-CRITIC论文是材料线索，未拿其隐藏答案或test内容。
若20例中不足5个独立任务出现可见目标测量偏差，停止性能恢复专向研究；不扩大到泛SQL可靠性来保活。

第二步只有资格通过才做：选12个新开发任务/冻结同一错误前缀，各2次运行×2种反馈（真实结果/匹配延迟的timeout），共48条续跑。
总token、最大15次QUERY和工具时延对齐；执行状态反馈是干预，其他保持一致；不得使用既有reserved/confirmation集合。
并比较执行反馈、自检、上述静态对照与SQLens；先做小样本配对转移分析，再决定是否扩大。
关注目标测量正确率、成功执行率、查询成本与健康误改；不新造一套加权总分掩盖分项。
若timeout条件未提高静默偏差，撤回因果假说；若偏差存在但静态对照已解决，停止复杂方法。
若仅q36这种同家族错误、或与普通错误修复无差别，降为案例报告，不能主张可替换EGAB的完整论文。

## 5. 可行性与交付界限

E：probe stdlib审计耗时约0.02秒，0模型调用、0GPU、0生产SQL、0安装；输入身份和完整编译结果已冻结。
当前能交付的是一个自然机制与可执行研究合同，不能交付已验证新方法或完整任务提升。
I：真正瓶颈是外部独立repair轨迹、可公开复现的DB、原任务意图标注以及公平的timeout干预，不是GPU训练。
现有开发记录有显著选择与多次修订，不适合直接作为确认集。
建议优先级：**中低、先证资格；强于泛“记忆schema”提案，尚不足以立项替代主线。**
