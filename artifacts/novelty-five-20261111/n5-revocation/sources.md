# N5 原始文献与现有实现

日期：2026-11-11。E=正文或执行输出直接支持；I=本次推断；?=未验证。两篇现代记忆论文已读方法正文；Doyle只读官方摘要，不能把网页工具自动标记的full_text当作原论文全文。

| 来源 | 已读证据与定位（E） | 对候选创新的约束（I） |
| --- | --- | --- |
| [A-MEM: Agentic Memory for LLM Agents，2502.12110v1](https://arxiv.org/html/2502.12110v1) | §3.3 Memory Evolution，PDF第4页、正文缓存444–448行：新记忆及其链接用于更新已有记忆的context/keywords/tags；更新后的记忆替换原记录。§3.2用语义相关性生成链接。 | 新观察更新相关历史记忆并非新概念。A-MEM链接是语义关联，不能自动视为可执行的逻辑依赖；这个差异需要另测，不能由本次探针宣称已解决。 |
| [Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory，2504.19413v1](https://arxiv.org/html/2504.19413v1) | §2.1 Update Phase，PDF第4页、缓存155–157行；附录B Algorithm1：LLM选择ADD、UPDATE、DELETE、NOOP，新信息矛盾时删除已有记忆，无需修改时保持不动。 | “删除陈旧/被反证记忆、保留其余信息”已有直接agent-memory先例。不能仅增加timestamp、来源ID或撤销字段就称独立方法。 |
| [Doyle，A Truth Maintenance System，MIT AIM-521，1979](https://dspace.mit.edu/entities/publication/5377b306-4ecc-4687-b1f5-78cbb4a0543a) | 仅官方摘要：记录并维护信念的理由，发现与假设矛盾时修订信念，包含dependency-directed backtracking。两个原PDF下载地址都返回429；正文未取得。 | 依赖记录与理由失效后的信念修订是经典思想。这里仅用摘要支持此宽泛边界，不据此比较原算法全部细节。 |

已核验证据卡：`raw/evidence-read-amem.json`、`raw/evidence-read-mem0.json`。原文提取快照、原始Read结果、内容SHA256及页码/行定位保留于本目录`.deep-research/`和`raw/read-*.json`。本次2个发现query、2篇方法正文及1份官方摘要已足够否定宽泛新意；没有进行穷尽文献检索，不能断言一个收窄方案全球首创。

EGAB主仓库只读检查，源码身份是提交`6e3bbfc38e80541acdd0155f65f8436e196fd99e`：

- `scripts/experience_memory.py:516`，`ExperienceBank.advance_stage`在stage变化时将全部current记录置stale；snapshot会推进stage，避免旧stage被当current。该实现是较粗粒度的已有失效机制。
- `scripts/operation_memory.py:386`起，每次选择重新核查环境、phase、工具、预算及condition；代码注释明确eligibility不缓存。若当前状态已更新，重新判断条件即可使旧建议不适用。
- `scripts/collaboration_domain.py:206`起，年覆盖建议已经沿引用检查观察依赖，拒用stale来源，说明“建议有来源依赖”本身也不是新增。

本次没有声称Mem0/A-MEM的语义更新能给出程序逻辑保证，也没有复现其原论文分数；这些方法只用于确认已有机制与确定必须超越的对照。
