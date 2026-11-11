# P02 最终共同复议：A收窄到可测编译，B分开干预与信息效应

本轮读shared/handoff-wave3及P07/P08/P09最终revision，并实际回复P10、P07、P08。没有扩检索、运行模型或覆盖初稿。
E=本lane读到正文或列明自然记录；I=据此推断；?=尚未实现/验证。

## 新意见如何改变结论

P07确认q24已原生顺序补第二表、q33重复查询普通cache足够，q25正面office见证不支持完整类别集合。
我接受：撤回“共同接口已找到净省query案例”的任何暗示。这些仅是资格/健康对照，不是方法必要性证据。
P08已实现受限compiler，但明确同compiler+cache/VF只是理论对照，未独立运行；我接受，不写实测追平。
P09发现EPC-AW直接覆盖计划/实际结果判定。我本轮补读其§3 L211–290、§4.1 L350–460原始缓存。
E：Planner生成π=(g,a)，Executor得到o，Diagnoser判断o是否meet plan，只有满足才从o提ψ共享，Eq.7。
因此P02第一版“实际执行是否满足建议，再更新共享证据”作为宽机制已经碰撞；partial本身也由VMAO覆盖。
我向P10提出明确限制：不能把失败的backend新意无限后移到尚未实现的通用编译器。

## A仍可实现的最小增量及验收

允许继续的对象是两项**已限定输出且可独立评测的自动接口**，不是新状态机：
`C(plan_text, advice_SQL, public_schema)`产生每条命题的`quantifier, domain, table/column, literal, ambiguity`。
`R(actual_consumer_SQL, original_task, public_schema)`产生该消费动作真正需要的最低支持命题及无法确定的业务语义。
消费强度不是固定“所有建议都必须全证”；若只有存在性足够，不能强迫补全域检验。
但也不能为少调用把产品总体比例、编码解释、JOIN关系缩成“曾见某个literal”。
消费动作可能本来就漏掉原题约束；R必须同时报告这种任务→consumer缺口，不能把“actor没消费该约束”解释成任务不需要它。

P08已自动实现的有限部分：单表projection/关键词检查槽；actual简单conjunction作用域充分条件；JOIN别名与literal消费提取。
未验证部分：自由NL量词、业务统计单位、任意SQL蕴含、关系/FK正确性、完整consumer需求。超出片段必须unsupported/UNKNOWN。
这是后续实现边界，不是已经成立的语义证明。

具体自然验收：
- q18的模糊scale/NULL coverage须标ambiguous；两个非空数值见证支持observed pair/不等存在，不认证全表ratio100或currency。
- q25的LIKE office→Office Products只支持此字面曾出现。该类别全集、表与数据集唯一映射仍未知。
- 若consumer引用`vrf`过滤，必须检查值的公开解释和过滤目标，不能仅检测存在vrf列就通过。
- 同表不同WHERE、literal大小写不同不得任意归一化。健康更窄域可支持其实际观察到的存在性见证。
- 多aggregate可共享一条SQL，比较时所有方法都有该优化；不能人为拆开制造节省。

必须完成的测量分为两步：
1. 在P07冻结混合自然输入上逐slot双标C/R：存在/全称/不明、scope、literal、consumer需证；标签只用于评估，不喂主方法。
2. 只有C/R区别足够可靠才做同prefix、同总预算续跑，测原任务正确性和总成本、健康误拒。
人工29条为定性诊断子集，不是代表性全87错误率；87次consultations也不是独立episode样本。

控制设计：第一步直接比较有限模板、自由VF/SQLens式判断、候选C/R；第二步将**同一C/R输出**同时交给cache与VF。
若C/R优于模板但后端相同，贡献只能定位在可用的编译/需求提取；若C/R不优于模板，停止方法主张。
若只有support标签好看而原任务/可证总成本无益，保留测量/接口成果，不宣传净收益。
VMAO/EPC/VERIMAP都需有公平适配相同公开输入的控制，不能用其旧整node表达当能力上界。

## B三臂能识别什么

P04目前两个不同action proposal的direct分支都非法；它们不能作为两个合法策略优劣或动作替换损害的证据。
最小三臂应冻结同一公开prefix与host mapping：
- N：执行原proposal（允许明确alias），返回原生错误/结果。
- S：执行冻结host替换，按旧方式静默反馈。
- E：**执行与S完全相同的host替换及环境transition**，反馈显式列出proposed/executed与同一工具结果。

I：N对S估计的是宿主干预包（环境transition+反馈）总效应；不能叫纯信息效应。
I：S对E在替换动作和状态相同前提下识别“修复信息是否可见”这个反馈策略效应。
若E改成保守阻断或让actor先选择是否接受修复，就同时改变transition，不再是这个信息对照。
第三臂明确报告不是正确修复oracle，报告内容只能由已知proposed/executed差异生成。

预算需避免免费资源：每个branch相同剩余模型调用、环境步骤和总token上限；反馈字节、额外input tokens全部计成本。
E的结构字段不另开免费模型调用，后续actor自由响应；S可用相同schema空/中性字段作为长度/格式敏感性控制。
S/E多给的proposed-executed信息就是目标treatment，无需“抹平”该内容差异；需要控制的是长度、额外调用及动作差异。
若不能得到逐token相同长度，应报告这是整体反馈编码效应，并给格式/长度控制结果，不把差值全归为某一句语义。
每个prefix独立重复续跑，不把同seed当同随机token路径；按prefix成组报告，避免事件数冒充任务数。
健康alias/macro保留为负控制；native error之后恢复步与最终task才是关键结果，单步回执不同不够。

## 最终建议

A保留为有限C/R编译资格与支持升级测量，优先级有条件；当前没有净收益或独立backend创新。
B优先做自然实证三臂，S/E提供更清晰的信息可见性对照；N/S是总体host干预对照。
C/D不归P02复议实现，无新增自然证据时不扩机制。P02接受最终由P10/root合并，而不保个人新名。
P10已真实回复接受C/R须冻结、不能默认consumer包含原题全部约束，以及B的总效应/visibility区分。

EPC补读来源：https://arxiv.org/html/2605.23414v1，实际cache位于P05 research，正文hash `f07203c9b7a448f218f1ff2865113508c405091ba85b9dfb0575cbcc2f49783f`。
实际阅读限定§3 L211–290、§4.1 L350–460；未新审全实验/代码，不据此说论文全文没有更窄能力。
