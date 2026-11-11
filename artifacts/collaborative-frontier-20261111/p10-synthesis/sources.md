# P10 来源与已读边界

本lane不新增搜索；复用成功抓取的一手正文并核对body SHA256。实际定位与原快照路径见source-review.json。没有把全文下载视为精读，也不据局部未提及证明首次。

- **EPC-AW**，https://arxiv.org/html/2605.23414v1 ，§4.1 L350–460。实际读π=(g,a)、Executor o、Diagnoser是否meets plan，eq7仅满足才共享ψ，以及角色私有memory。E：宽实际结果/计划验证已有，不能申报首次。
- **VMAO**，https://arxiv.org/html/2603.11445v1 ，L183–260算法/图、§3.3 L280–300、limitations L535–550。E：complete/partial/incomplete、preserve/merge、缺口新query已有；作者明确验证主要是completeness，不能独立证明truth。此限制不自动证明A新颖。
- **CAVA**，https://arxiv.org/html/2607.13716v1 ，§2.1 L80–102、§3.1–3.3 L130–175。E：canonical action identity、semantic equivalence/separation、wrapper robustness、approval drift等已有；其target明确为governance identity而非task success。B自然反馈与下游策略是待测不同对象，不是首创证明。

直接读本轮P07/P08/P09最终revision/candidate，P04 sources/revision，及P04/P05/P06原始结果的scope、case数、关键admissible/accounting字段。E是本地报告内容与回执字段，不是独立agent效能复现；root已通知五个公开CPU入口字节重放通过，本lane未重复执行。

VERIMAP、SQLens、QuERy、WKGFC、Tool-MAD、ContractBench、EC2、RFC3227及C3的具体既有覆盖由P09/其他lane与root交叉核查，本lane只读其来源说明，不冒称独立method全文核查。联合结论的引用应链接各owner的sources.md。

P01/P02真实双向复议记录于messages.jsonl。人工讨论结论与全文证据分开；没有新模型/SQL/原生环境调用。
