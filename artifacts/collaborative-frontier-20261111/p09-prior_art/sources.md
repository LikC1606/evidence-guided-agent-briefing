# P09 原文核查与范围

E仅指本lane实际读到以下正文窗口；复用其他lane成功抓取的原始文本缓存，不改其文件。9份正文的URL、原路径、实际hash和line windows完整列于source-review.json。没有新增搜索，未把下载全文当逐页精读，也未以术语缺失证明无先例。

1. **VERIMAP**，https://aclanthology.org/2026.eacl-long.353.pdf ，§2.1–2.4，L148–350。E：planner自生成Python/NL VF、structured/named I/O；§2.3 strict logical AND；§2.4失败retry携带previous results，重新规划从new plan开始。原文："a subtask is marked as failed if any VF fails"。不否认任意VF能表达量词。
2. **VMAO**，https://arxiv.org/html/2603.11445v1 ，§3.3 L183–315、limitations L535–550、Appendix prompts L622–667。E：complete/partial/incomplete、missing aspects、旧结果preserve/merge、新query；简化replanner要求ALL incomplete IDs重试。原文："the verifier can confirm that a claim is present and sourced, but cannot independently establish its truth"。不把presence当accuracy。
3. **EPC-AW**，https://arxiv.org/html/2605.23414v1 ，§4.1 L350–460。E：π=(g,a)，实际o，diagnoser判meets plan；eq7仅满足时增补共享ψ。原文："an evidence item ψ(k) is extracted ... only if the execution outcome meets the plan"。局部方法不证明全篇未讨论partial。
4. **SQLens v1**，https://arxiv.org/pdf/2506.04494 ，§3.1–3.4 L170–405，复用上一轮B06主文缓存。E：数据库信号+单次LLM信号处理NL/SQL语义、信号相关性、逐最关键错误修复、原/修复SQL final auditor。宽语义验证/grounded correction均非空白；未重读全部附录规则与代码，不能称其具体必输。
5. **CAVA**，https://arxiv.org/html/2607.13716v1 ，§2.1 L80–102、§3.1–4.3 L130–225。E：操作/系统/目标canonical identity、semantic equivalence/separation、wrapper robustness、approval drift。原文："Its target ... is not task success or scenario discovery"。B的task-policy实证与对象不同，但非首创证明。
6. **ContractBench**，https://arxiv.org/html/2605.17281v1 ，§3 L220–360。E：33参数模板、virtual clock、validity/integrity两轴；TTL、stale ETag、token mutation、saga等已覆盖。C不能称一般deadline/恢复首创；未据局部正文断言全篇没有reobservability。
7. **QuERy**，https://www.vldb.org/pvldb/vol9/p120-altwaijry.pdf ，§4–5 L507–580、600–760。E：flat SPJ，query satisfaction/answer correctness约束下最小execution time；排除不影响query answer的dirty blocks、polymorphic operators。消费者/查询导向lazy ER是已有机制，不能放在D标题里当创新。
8. **EC2**，https://arxiv.org/pdf/1010.3091 ，§3 L150–245。E：equivalence classes、仅切跨类hypothesis edges、最小期望test cost。按动作类而非全部真因区分是传统目标；本lane没复现近似界或noisy算法。
9. **RFC3227**，https://www.rfc-editor.org/rfc/rfc3227.html ，§2.1–2.2及相邻L168–243。E：volatile优先和关机前取证；原文："Don't shutdown until you've completed evidence collection. Much evidence may be lost"。证明真实领域条件，不证明自然agent失败率。

P07自然队列与P08原型进展由真实消息提供：当前本lane未独立执行它们的审计/原型，不作为本lane独立任务效果。机械87分布40/27/16/4仅作索引，不能称错误率；相关计数以P07最终冻结输出为准。
