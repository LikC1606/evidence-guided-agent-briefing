# P09 共同复议：保留两个具体优先方向，两个实证备选

结论：A保留为**条件性系统/方法改进**，B保留为**优先自然实证问题**；C和D保留为有实现接口的备选。没有一簇已证明新算法或任务收益。现有组件相近不足以否定整个改进；本轮也不把传统后端或换名当贡献。

## 同行意见实际改变了什么

- P08提出自动量词/scope编译的具体实现，让A从“保留partial”转成可评估接口。我接受，并要求相同translator提供给cache/VF以分离贡献。
- P08指出q18只说scale/NULL coverage，没有明确∀100。我接受，删除把该自然句自动强译成全称比例的示例；保存scope ambiguous，摘要查询只能诊断，不认证currency语义。
- P07提供q24/q25真实健康部分支持，随后修正机械抽取：87条为40纯文字计划、27词法匹配某SQL、16不同待语义审查、4下一步ANSWER。旧32/26/25/4不使用。
- P07进一步查到q24普通顺序计划已补g3、q25漏verified后聚合、q33样本重复可直接cache。我接受：不把prefix上的潜在省费写成实际收益，不用这些case保新后端。
- root要求consumer-informed不能当创新、联合aggregate不能伪拆调用。我接受，A的调用成本按实际SQL执行记；查询驱动/决策相关验证是传统理念。
- 我反馈P08：EPC-AW按meets-plan共享ψ，VERIMAP strict AND整node失败但retry保留旧输出；VMAO已有partial/preserve/merge/缺口query。因此宽partial主张撤回，具体编译/实际scope差值仍可测。
- 我反馈P07：所有原始receipt次序和SQL保留；q25缺口未续跑不能推任务损害，q18量词模糊不能由评测方补gold。P07明确接受。

## 四簇操作差异矩阵

| 簇 | 原文已实现的操作（E） | 当前仍可能有价值的增量（I/?） | 可获得输入 | 能打败它的强控制 |
| --- | --- | --- | --- | --- |
| A 实际证据支持强度 | EPC-AW的plan/actual/diagnoser及条件共享；VERIMAP自动Python/NL VF、strict AND、retry/replan；VMAO部分结果保留/合并及缺口query；SQLens数据库+NL/SQL联合诊断 | 无gold把建议明确命题编译为带量词/作用域/receipt依赖的可执行检查；健康改写保留其真实见证，拒绝sample被升级为未支持全域；仅补实际下游需要的证据强度。**不是**partial/cache/consumer focus本身新颖 | 建议原文、公开schema、实际SQL、实际receipt、后续consumer在日志中可见；模糊语义允许UNKNOWN | 相同translator的普通scope checker/semantic cache；原SQL联合聚合；一次SQLens/自由VF；完整历史actor |
| B 宿主静默修复 | CAVA已有canonical operation/target、等价/分离、wrapper和identity治理；Limbo已有harness影响工具retry的研究 | 同state比较原生错误反馈、宿主静默替换、明确报告同一替换后actor的策略/原生任务结果；归因模型与宿主的共同策略。主要贡献可为新自然机制与严谨实证 | raw proposal、host action、公开反馈、可reset环境均已有；非法proposal不能造合法反事实 | 原生结构化admissible action；当前identity/operator+target guard；相同替换仅改变反馈的控制 |
| C 证据机会消失 | RFC3227已有volatile-before-mutation；EC2已有按等价类最小测试；ContractBench已有artifact时效/完整性、TTL/version/saga | 固定当前信息而改变未来可重查能力，识别既有信息/验证策略对reobservability的依赖。与token过期区分的是丧失后续分支所需观察；目前为实证部署变量 | 公开effect契约及可复位工具wrapper足以实现；未知效果不作已知 | 优化静态DAG/普通action-partition planner、delta/事务前日志、最便宜完整snapshot；CPU已被普通cover追平 |
| D 合成新增关系 | QuERy已有query-aware/lazy ER及保答案优化；WKGFC/Tool-MAD已有缺证据补查询/逐statement验证（本lane对后两者仅复用P06说明，不作为独立正文核验） | 在自然自由合成中测量有来源叶子事实怎样被连接成未经支持的新关系；按实际consumer冻结并比较关系自检/显式键检查。隐含关系抽取可研究，但**不能无限把创新后移到尚未实现的抽取器** | 完整来源/生成程序与引用可见；公开mapping/FK可作见证；无见证允许不可辨识 | qualified ID/time/unit、一次独立关系自检、同关系槽的普通lazy checker；有限CPU全部被lazy基线追平 |

差异不等于首创。所读局部正文不足以证明某论文全文或代码没有某个窄操作；全面优先权与直接实现对照仍未完成。

## A的可执行分离实验

先固定混合自然prefix及当前工具预算，含原样执行、健康部分支持、收窄空结果、原建议量词模糊、误导建议和无关系见证；不只挑错题或本方法能解的例子。

三个条件使用同一actor、同一原始可见信息和总成本预算：
1. 原始建议/实际receipt + 一次自由VF或SQLens式判断。
2. 自动编译的量词/scope义务 + 同样自由VF判断。
3. **同一份编译义务** + 普通确定性scope/cache后端。

第2与第3若追平，不能说新后端有贡献；第1与第2差值才可能定位在compiler提供的明确问题。编译调用、生成token、UNKNOWN漏做、健康改写误拒全部计入。人工正确义务只能做上界，不进入主方法。多个aggregate能合在一条SQL时，三臂都允许同样合并。

真正待测的编译操作：显式存在见证/显式全称/模糊scope分流；绑定到实际SQL/返回覆盖范围；未知业务单位不凭列名认证。只有受限片段内的保证，不宣称通用NL语义证明。

指标先看解析与支持判定是否正确，再看原生最终任务正确性、真实工具/model总成本与健康修改误拒。仅有覆盖标注或省一个重问不够。若固定词表规则/相同translator后端解决全部自然case，方法投资停止，可保留支持强度升级的实证测量。

## B的下一最小自然实验

现有三state CPU资格已证明分支可reset；两个direct proposal原生非法，仅能比较原生错误与宿主干预，不是两个合法策略对决。选自然invalid-proposal事件，冻结到同一公开prefix；分支为native error、原宿主silent substitution、同一substitution但明确报告被改写的操作/目标。第三臂不是默认‘正确修复’，只分离反馈可见性。

全部分支允许后续actor自由行动，按相同总环境/模型预算比较任务结果与下一步动作，合法alias保留健康控制。无需先出现模型排名翻转才有机制价值；同一事件的独立续跑与跨harness复现才支持更广实证主张。

若没有超出单一旧bug的自然干预，或反馈/行为差异不可重复，停止一般化论文主张。当前仅完成CPU下一观察资格，没有新continuation、排名或任务收益。

## 排序与证据边界

- 方法/系统优先：A的编译资格与支持强度测量；输入现成、原型正在P08实现，但净收益/新颖性未成立。
- 自然实证优先：B；现有可reset自然事件，最小三臂清楚。
- 备选：D先有跨来源自然关系队列再扩大；C先有自然机会消失事件，或明确作为受控压力测试。
- C/D的传统后端已被强基线追平，不再为它们加学习器或新缩写来保方向。

本lane实际读9份原始正文的限定窗口，复用成功cache，未新增web搜索；没有新增模型/SQL/原生环境执行。文献核查和协作完成；新方法效果与全面优先权仍为?。
