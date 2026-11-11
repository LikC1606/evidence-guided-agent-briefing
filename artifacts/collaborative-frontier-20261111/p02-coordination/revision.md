# P02 第一轮共同修订：把实际检验的结果作为协作状态

状态：与P01/P03合并的**资格接口**，尚未成立独立算法创新。先交给后续P04–P09实现/反驳，之后参与复议。

## 谁的意见改变了什么

P01（/root/r2_b07_interference）指出：若仅重发信息，完整历史和缓存足够；额外筛选且空→原检验仍open也只是固定规则。
据此删除“所有建议建立通用gate”，增加原样透传、AST差异、固定空结果规则三个必备基线。
P01又要求健康改写能提供正面见证；不以a≠a′或SQL不同判失败。
P03（/root/r2_b10_database）接受q18为执行偏差资格例，但指出原样重发已成功，单例不支持新方法。
我接受：不把q18失败归因给该偏差，主张从新算法降为需自然队列验证的共同接口。
P03将两世界数据干预从核心降为可选后端，避免先正确理解“产品单位”再自造invariant的oracle循环。
P03进一步指出原helper本身把LIMIT10称representative并声称能establish NULL coverage/scale，强于样本可支持范围。
据此把observed_pair与universal_scale/complete_null_coverage明确拆开；补做原建议也不能认证helper全部声明。
root提醒PLANFENCE已有依赖范围/版本gate；P01补充STALE/CUPMEM已有隐含slot更新，semantic query cache已有coverage/remainder。
据此不申报依赖图、信息义务、残余query本身为新机制；增量只能由同预算的正确性/探测节省体现。

## 与同行共同确定的问题

E：q18建议看无WHERE样本以检查价格列和类别；actor先加office+price筛选得空，随后重发原建议才执行。
首建议reply sequence17，实际修改查询sequence18；次建议sequence28，原查询执行sequence29。
这证明执行偏差与补做，不证明任务失败由它造成。
E：无WHERE真实返回含7499/74.99、2349/23.49及NULL样本；可支持具体数值不等见证。
I：这不等于“prc必定是所有行以分计价”，也不证明全表比例100、完整NULL覆盖或类别分布。
q07仅由P01/P03提供成功观察反驳语义映射线索；本lane未复读，不能把它当已验证算法必要性。

## 给P08的最小可实现规格

输入：`task, advice_text, advice_sql, actual_sql, public_observation, budget_remaining`。
第一版H不由oracle提供“正确语义解释”；受约束translator仅把建议明确要求的检查映射到有限可观察问题。
公开槽位包括：`exists_joint_nonnull(c1,c2)`、`exists_unequal_pair(c1,c2)`、`exists_value(c,v)`。
H为每个问题的两个逻辑可能值；不含“这张表就是目标数据集”等需要未获得语义标签的结论。
translator输出必须包含量词、表/列、值域、公开依据；无法映射就返回unknown，不生成默认正确的invariant。
translator可以是一轮LLM或人工初始化研究接口；前者必须计成本，后者不能用于效果结果。

状态：每个问题保存`open | witnessed_true | refuted_by_complete_scope`和对应receipt。
更新：
1. 对实际结果行运行已编译谓词。存在满足行则得到正面见证，不要求actual_sql等于advice_sql。
2. 有限sample中没有见证只保留open；LIMIT、NULL和额外WHERE不能自动推出全表不存在。
3. 只有公开证明完整覆盖该问题域的执行才可由无见证推翻存在性；第一版不自动证明任意SQL覆盖。
4. `q18:O4`为空，两个价格问题都仍open；`q18:O5`两行非空且不等，可关闭对应存在性问题。
5. 该步骤只更新被实际观察到的问题，不把“SQL success”广播为相关经验全部成立。

候选下一动作由小型公开模板产生，不从隐藏gold SQL中挑选：
`SELECT c1,c2 FROM t WHERE c1 IS NOT NULL AND c2 IS NOT NULL LIMIT 1`；
`SELECT c1,c2 FROM t WHERE c1 IS NOT NULL AND c2 IS NOT NULL AND c1<>c2 LIMIT 1`；
`SELECT c FROM t WHERE c=v LIMIT 1`；以及原建议a。
对open问题生成的动作记录“若返回见证将关闭哪些问题”；无见证不保证关闭。
选择规则先用最简单的单位成本最多潜在关闭问题；不声称此集合覆盖规则创新，也不假装已知真实信息增益。
若重发a成本相同且覆盖相同，必须允许它胜出；不能因维护新方法而排除基线。
输出：`updated_questions, witnesses, still_open, selected_probe|abstain, expected_possible_closures`。
`interface-example.json`与`probe.py`演示该接口，仅复放真实receipt，不执行数据库、不跑模型。

## 最接近原始方法与差异边界

E：VERIMAP §2.1–2.4已有planner定义Python/NL VF、structured/named I/O、执行后验证、反馈重试及replan。
因此“为子任务写验证函数再修复”已存在；本接口不能据此声称创新。
E：其§3.4用必要上游context+Python检查抓到局部合理但全局错的数学答案；全局目标保持也不是空白。
E：VMAO §3.3已有complete/partial/incomplete、missing aspects/contradictions、retry/new queries、旧结果保存合并。
所以“保留未解决问题并再问”同样已存在。
E：PLANFENCE §3.2/§4以应用wrapper声明D(a)及精确parents做owner-head验证；§6明确不处理inferred dependencies/semantic merging。
本接口关注实际动作获得的观察能支持哪一项可观察命题，与版本currency不同；这只是区别，不足以证明新颖。
I：受约束谓词与partial evidence原则接近经典逻辑/semantic query caching，后续必须直接对照，不能改名占位。
P01已原读Dar等VLDB1996 §2.4/§3.1，确认single-relation selection的probe/remainder分解；本lane仅收到定位，标?未原读。

## 后续共同实现/淘汰条件

先由P03补健康改写审计；由P08测试有限谓词状态更新和公开probe模板；P05/P09核查主动判别与semantic cache近邻。
自然队列需来自至少两个任务，包含健康改写、无害等价修改、有害缩域、错误probe本身、结果不充分五类。
不可只选a′坏且重发a就好的案例；P02不申请以q18为唯一案例的模型比较。
所有方法共享task、schema、完整建议与实际query/result、相同模型和剩余工具预算。
强基线：全信息单agent；原样透传/重发a；AST差异提示；“加WHERE且空→重发”固定规则；一次LLM比较a/a′；VERIMAP式VF；原始scope追踪；semantic query cache。
指标：终局任务正确性与查询/模型成本，健康修改误拒；检验完成率只是诊断，不代替任务收益。
? 预测：如果真实队列含健康改写能提前关闭部分问题、坏改写后只有部分问题剩余，有限状态+残余probe有机会少于全重发的查询成本且不损正确性。
停止：原样重发/固定规则在同预算达到相同正确性及成本；或H生成需要gold；或“残余”只是SQL coverage/remainder；或只能在自造fixture成立。
目前自然case与新颖性证据不足，`joint_spec_needs_qualification`，不把第一版接口称为已验证创新。
