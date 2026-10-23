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

其他进程可通过 `egab collaborate --knowledge ./knowledge` 的 JSONL 接口交流。已有的 `egab run` 保留为内部工具循环调试入口。最新完整 [CL-BENCH 数据库对照](docs/database-experience-benchmark.md)为 v9b：baseline 4/40、EGAB 无经验 3/40、EGAB 保留经验 3/40；原生平均 reward 为 0.046665 / 0.0416675 / 0.0416675。保留经验组总 token 为 baseline 的 1.68 倍，尚无任务净收益。该组7次咨询有5次合法交付，其中4条回复引用历史来源，另2次交付超限；协议错误和缺必需字段均为0。此前 [ALFWorld 开发测试](docs/alfworld-collaboration-benchmark.md)两组均为 9/12。具体证据与开发序列限制见[研究状态](docs/RESEARCH_STATUS.md)。

当前尚未验证可推广的任务表现提升。本轮工程改动尚未运行真实模型，不能将 v9b 的历史成绩视为本轮结果。

当前 implementation 继续按 codebase-design 收拢协作复杂度：helper 普通聊天只回复 `message/sources`，公共序列化回复只含 `reply_id/status/message/sources/delivered_evidence`，问题直接写在正文中；旧 `ask` 握手由兼容 adapter 维护，预算与证据登记共用。领域 adapter 统一负责经验检索准备，诊断独立记录，不占检索字符预算；证据按当前回复去重、有界交付。`experience=True` 只启用受支持领域的经验生命周期。数据库默认冻结仍为 protocol 9 三臂，显式 `--entry-control` 启用 protocol 10 四臂，以相同求助入口、空帮助回复区分入口影响和协作信息价值。ALFWorld 仍使用 collaboration interface revision 3；旧冻结及其成绩保持。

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
