# EGAB：独立协作 Agent

EGAB 配合已有的 baseline 主 Agent，按需查资料、提供建议或追问缺失信息。它自己运行模型与资料工具循环；主 Agent 保留规划、环境工具执行和最终提交权。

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

其他进程可通过 `egab collaborate --knowledge ./knowledge` 的 JSONL 接口交流。已有的 `egab run` 保留为内部工具循环调试入口。2026-10-25 最新完整 [CL-BENCH 数据库对照](docs/database-experience-benchmark.md)采用原7B主Agent、14B helper、brief和公开证据query guard：baseline复用历史结果；baseline、EGAB无经验、EGAB保留经验分别为4/40、1/40、2/40，原生平均reward为0.046665 / 0.0083325 / 0.03。经验组恢复q8/q27，但q22/q35/q39仍失败，token为baseline的2.30倍，尚无任务净收益。80份新记录、成本及输入完整性已独立核对，新增baseline调用为0。此前 [ALFWorld 开发测试](docs/alfworld-collaboration-benchmark.md)两组均为9/12。具体证据与开发序列限制见[研究状态](docs/RESEARCH_STATUS.md)。

后续[证据范围修正的三题复验](../egab-core-research-20261016/clbench-database-20261022/evidence-supported-brief-20261025/review.md)恢复q5、保留q27，q22仍失败；所选题为2/3，历史baseline为3/3，总成本上升。价格自动续问和同输入32B helper均未救回q22，额外触发已撤回；不能据局部结果更新完整40题成绩。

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
