# EGAB：独立协作 Agent

EGAB 配合已有的 baseline 主 Agent，按需查资料、提供建议或追问缺失信息。它自己运行模型与资料工具循环；主 Agent 保留规划、环境工具执行和最终提交权。

论文、实验与系统入口：[论文当前稿](paper/manuscript.md)、[论文工作区](paper/README.md)、[实验记录总览](experiments/README.md)、[研究状态](docs/RESEARCH_STATUS.md)、[系统说明](docs/system.md)。实验记录包含已完成的负面结果、冻结配置、费用与原生回执；各轮结果对应各自实现。

2026-11-11完成[十代理共同设计与交叉复议](paper/collaborative-frontier-20261111.md)，优先形成“证据支持强度自动编译”的条件方法方向及“宿主静默修复影响后续行为”的实证方向。十位参与者互相质询后合并为四簇，实际审计87条自然建议/执行配对，并运行有限编译、SQLite和原生状态重放。[讨论修订与可运行证据](artifacts/collaborative-frontier-20261111/README.md)已归档；传统缓存、规划和lazy检查解释了多个后端，尚无新方法收益。

2026-11-11第二轮[十代理创新筛选](paper/novelty-discovery-ten-r2-20261111.md)进一步定位了真实记忆更新引起的检索竞争，以及SQL恢复中执行结果与目标测量脱节的问题；它们仍待因果续跑和强简单对照。另修正了部分“目标漂移”案例的归因：模型放置提案曾被冻结宿主执行为加热。[报告、公开重放输入与独立复算](artifacts/novelty-ten-r2-20261111/README.md)保存具体证据；本轮没有新增任务收益或系统功能。

2026-11-11完成[十代理创新发现与可行性筛选](paper/novelty-discovery-ten-20261111.md)：优先保留反例驱动的经验作用域修订、问题与可回答来源联选两个待测机制，另记录跨代理取证依赖的实证问题。尚无新方法或任务收益通过验证。本轮零新增模型调用；旧回执审计、CPU原生回放与SQLite构造例分别保留于[十份报告与证据](artifacts/novelty-ten-20261111/README.md)，没有将可实现性当成创新成立。

2026-11-11完成[五个候选创新方向的独立调研与可行性筛选](paper/novelty-screen-20261111.md)：五个代理分别核查原始文献并实际测试，共102次本地模型调用。宽泛方法主张均未通过筛选：普通行动指令、正常chat模板、简单门控或当前状态更新解释了主要实现效果，双风险干预另有直接文献重叠。报告与原始证据已归档，未把工程可行性作为论文创新或任务收益。

受控ALFWorld说明位置实验及同任务14B复现均已完成，每模型36任务×3臂：7B无说明/前置/尾置成功22/36、23/36、0/36，[14B为21/36、22/36、2/36](paper/results/notice-position-replication-14b-20261111.md)。前置相对尾置的效应在两个指定模型中得到支持；两模型的前置相对无说明均p=1，尚未建立协作净收益。14B前置仍有5/36集零环境动作，不能据此声称接口安全；[完整回执与费用](artifacts/notice-position-replication-20261110/README.md)分开保留smoke及正式复现。

```python
from egab import EGAB, OpenAICompatibleModel

model = OpenAICompatibleModel.from_env()
session = EGAB(model, knowledge="./knowledge").start(
    "协助主 Agent 排查任务中的接口问题", environment_id="api",
    observations={"phase": "investigation"}
)
session.observe(action="主 Agent 读取接口返回", observation="返回缺少 next_page 字段")
reply = session.chat("帮我查资料，接口在什么情况下省略 next_page？")
print(reply.message, reply.sources)
```

安装使用 `python -m pip install -e .`。配置 `EGAB_BASE_URL`、`EGAB_MODEL` 和可选的 `EGAB_API_KEY`；没有默认付费服务地址。`knowledge` 是已有的资料目录，可省略。每个会话默认提供公开证据回读与有界算术，提供目录后再开放资料列举和读取；不继承主 Agent 的环境工具。

主 Agent 用 `observe` 被动回传公开观察，需要帮助时调用 `chat`；也可把 `session.as_tool()` 返回的 `ask_egab` 注册到原有工具接口。观察回传无需管理请求编号，不触发模型或自动验证。观察建议可采纳、忽略或用 `cancel(reason)` 结束，不锁住下一次聊天；所有求助共享当前任务预算和截止时刻。回复只交付本轮引用及其依赖，主 Agent 决定是否采用。

也可在主 Agent 正常生成动作前调用 `session.brief(context={"queries_remaining": remaining})`。数据库自动咨询需要新的相关正向证据，错误或空结果本身不足以触发；本次历史展示与回读范围随目标收窄。返回 `None` 时直接继续主循环，不注入消息。它与 `chat` 共用预算与证据路径，同一观察与候选动作只处理一次；`observe`、`start`、`close` 仍不调用模型。

其他进程可通过 `egab collaborate --knowledge ./knowledge` 的 JSONL 接口交流。已有的 `egab run` 保留为内部工具循环调试入口。

已记录的完整数据库 scope-repair 冻结使用原7B actor、32B helper，EGAB 为 **9/40**，复用 baseline 为 **4/40**；它早于后续逐题修改，不能代表当前源码的验收。较早14B helper三臂结果仍为4/40、1/40、2/40，保留经验组的token为baseline的2.30倍。[数据库实验](docs/database-experience-benchmark.md)及[实验索引](experiments/README.md)保留各轮配置、失败和成本。

ALFWorld v11曾两组均为9/12；之后将协作说明放在首次续写点前的revision 4/5降至2/12、0/12。最新revision 6的30任务开发池为 **baseline 22/30、EGAB 0/30**。ScienceWorld后续13目标批次也未复现收益（主要检验p=0.461）。这些开发结果各自冻结，详见[实验记录总览](experiments/README.md)；旧ScienceWorld论文中的compact实验臂与当前独立协作helper分别报告。

当前尚未验证可推广的任务表现提升。开发迭代通过 `benchmark-database freeze --baseline-from <已有 campaign>` 复用配置一致的 baseline，报告区分历史成本与本轮新增消耗，无需每轮重跑 baseline。

当前 implementation 按 codebase-design 将领域解释与呈现收进内部 adapter：原题、问题、候选、诊断、要求及进度统一形成模型输入，原题只呈现一次；通用 session 负责预算、来源可见性、工具与交付，brief/chat 都记录原始问题。数据库 adapter 要求建议说明具体命令能区分什么，通用 adapter 保留原始 JSON。来源正文只展示一次，进度只保留定位信息。helper 仅可回读被省略或文本截断的来源；工具产生新节选后同步更新选项。helper 仍只回复 `message/sources`，公共回复仍为五字段。数据库新冻结默认 protocol 11、`--assistance-mode brief`，actor 使用原 QUERY/ANSWER 提示；回放共用正式调用配置，默认不传旧候选。`--assistance-mode chat` 保留 v9/v10，ALFWorld 新冻结为 collaboration interface revision 4，尚未接真实模型。局部回放仍有错误任务要求和编造字段，未证明任务收益；旧冻结和负面成绩保留，详见[数据库实验](docs/database-experience-benchmark.md)。

## 当前入口

- [快速开始](docs/quickstart.md)：接入主 Agent 与多轮交互。
- [系统说明](docs/system.md)：职责、回复协议、预算和工具边界。
- [CLI 参考](docs/cli-reference.md)：stdio 协作协议和高级调试命令。
- [操作经验](docs/operation-memory.md)：既有经验组件的来源、条件与交付记录。
- [比较协议](docs/operation-study.md)：既有相同内容与预算的比较工具。
- [研究设计](docs/egab-action-knowledge-research-20261016.md)：问题、文献与验证门槛。
- [论文工作区](paper/README.md)：既有协议与开发证据。
- [仓库地图](docs/repository-map.md)：当前模块和接口。
- [历史档案](history/README.md)：旧方案、论文稿、计划与实验报告。

旧宿主适配见 [AppWorld](docs/appworld-episode.md) 和 [OS](docs/os-interaction-episode.md)。[SKILL.md](SKILL.md) 保留早期实验规划接口，供历史复现。工程检查使用 `egab doctor`、`egab self-test` 和 `make release-check`。

旧研究材料集中在 `history/`，原始字节与校验清单一同保留；历史复现先恢复原目录布局。大型原始证据仍在本地 `artifacts/` 和外部研究目录，归档入口说明其保存范围。

Licensed under Apache-2.0.
