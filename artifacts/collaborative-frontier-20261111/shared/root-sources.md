# 根代理原文核查

检索：4条公开机制查询；3条partial含搜索挑战/限流，不能据此断言缺文献。原始缓存保留在root-research。以下E仅覆盖所列实际窗口。

## E1 PLANFENCE
- 《Fresh Memory, Stale Plans: Dependency-Scoped Validation for Distributed LLM-Agent Memory》，v1，https://arxiv.org/html/2609.03340v1 （PDF fallback）；正文hash `26aab4b9f6fd6a29bd07a48fd97554b0a76e4311dbbc75eed65334f39d69a358`。
- 实际读：§2–4 lines120–330、§6–7 lines793–846，以及检索返回摘要/结果局部窗口；非全文逐页精读。
- E：计划精确public parent IDs，tool wrapper显式声明D(a)，action边界owner-head验证；变更后最多一次replan并复验。安全依赖完整声明、benign owner、精确parent。
- 最小原文（§6）："The present design does not address Byzantine owners, owner migration, inferred dependencies, semantic merging, or private reasoning that never enters the public lineage."
- E：验证不是跨owner原子snapshot，也不是涵盖外部call的transaction。作者明确限制task-quality外推。
- I：推断依赖或语义等价更新可作为差异问题，不能据future-work空白直接称新颖；普通OCC/动态taint/版本cache必须比较。

## E2 RAG-Repair
- 《Repairing Tool Calls Using Post-tool Execution Reflection and RAG》，https://arxiv.org/pdf/2510.17874 ，body hash `c2d66efd5ab4246eb0626deb79edf0142f73f2fc9438176b0ceac316074242c6`。
- 实际读：§4.2、limitations、Appendix A.4检索窗口（lines237–303、517–574、738–777）；未逐页全文读。
- E：反射+工具官方文档及故障文档检索修复kubectl；规模评测pass=returncode0，另有小规模人工NL目标正确性，25例双人weighted kappa .79。
- 原文（limitations）："Pass rate simply looks if the command successfully executes with a return code of 0, not the semantic correctness."
- 不能声称已有修复方法都只看执行成功或完全未测语义。

## E3 Uncertainty taxonomy（仅背景）
- https://arxiv.org/html/2609.07395v1 ，PDF读取截断至400000字符；实际只读返回的目录/§2与校准、可恢复性局部窗口。
- body hash `a48caae0f87796385fa4615e0d518724027cd741275ab93afaf8c328e5ab5906`。
- E：作者区分轨迹可恢复性与absorbing-failure假设。未据此证明任何候选新颖性，不作关键方法缺失证据。

## E4 Limbo（给工具恢复方向的直接近邻）
- 《Where Does Exactly-Once Live? Model, Harness, and Tool-Contract Effects on Duplicate Side Effects in LLM Agents》，v1，https://arxiv.org/html/2609.29095v1 。hash `bd7648f84eaf49572f3022327d19af7514826f26603e99dbe123f85f55b3efe5`。
- 实际读：read返回摘要、引言/related work局部窗口与limitations（lines1–23、45–61、84–103、1546–1562）；未精读method/完整表格，不引用其数值为已核验结论。
- E：作者已研究late commits、redelivery、partial batches、idempotency keys及eventually-consistent/missing read paths；observation-equivalent pair与effect ledger已用作基准。宽“工具结果不确定时先verify再retry”不是新主张。
- E：明确服务为模拟环境；方法主张须与原文机制比较，不能把普通幂等key或saga换成创新。

## E5 EPC-AW（共同接口的关键近邻）
- 《When Planning Fails Despite Correct Execution: On Epistemic Calibration for LLM-Based Multi-Agent Systems》，https://arxiv.org/html/2605.23414v1 。P05 successful Read的原文快照，root实际打开lines211–290、350–460。
- body hash `f07203c9b7a448f218f1ff2865113508c405091ba85b9dfb0575cbcc2f49783f`；快照原存p05-information/research/.deep-research/sources/REF-621D73B0F7EC54F4/。
- E：Planner生成π=(g,a)，Executor具体执行给o，Diagnoser判断o是否满足π；d=UNSUPPORTED表示不满足。共享Ψ只在满足时整项增补ψ；Planner私有记失败、Diagnoser记满足记录。
- 最小原文（§4.1）："The Diagnoser AD evaluates whether the outcome o(t) meets the plan π(t), producing diagnostic feedback d(t) that is communicated back to the Planner."
- E：完整历史并非任一agent都能访问；信息分配也是其方法的一部分，不能只拿简单baselines不公平对比。
- I：计划未全满足时保留被实际观察证成的子命题可以构成一个明确改进操作；但VMAO已有partial保存、semantic cache有coverage/remainder，单凭此差异不能证明新颖性。
- ?：同translator、同可见信息、同预算下，具体子命题支持编译是否有增量；需要健康部分完成自然case及成本/任务结果。
