# 快速开始

EGAB 与已有主 Agent 按需交流，主 Agent 继续执行环境动作并提交结果。系统结构见[系统说明](system.md)，现有效果和限制见[研究状态](RESEARCH_STATUS.md)。

## 准备

```bash
python -m pip install -e .
egab doctor
egab self-test
```

配置已有的 OpenAI-compatible 服务，将 local-model 换成实际模型名。需要凭证时设置 EGAB_API_KEY；本地无认证服务可省略，没有默认付费 endpoint。

```bash
export EGAB_BASE_URL=http://127.0.0.1:8000/v1
export EGAB_MODEL=local-model
```

独立 Agent 可用 `egab run --tool-argument-feedback` 开启参数纠错提示。
SDK 对应 `AgentConfig(tool_argument_feedback=True)`。当工具报告必填字段缺失，
且同一字段只出现在请求的一个其他位置时，EGAB 会引用原始回执和字段位置。
主 Agent 自己决定是否修改并重试。

用 `egab run --source-location-feedback` 或 `AgentConfig(source_location_feedback=True)`
启用工作区路径提示。读取失败时，若此前的列表中只有一个同名文件，EGAB 会引用
列表回执和文件路径。Agent 自己决定是否读取。

`egab run --budget-feedback` 或 `AgentConfig(budget_feedback=True)` 会在决策或模型调用
预算剩余不超过三分之一时给出一次建议。Agent 根据已观察到的结果决定继续查证还是提交。

`egab run --allow-shell --silent-output-feedback` 或
`AgentConfig(silent_output_feedback=True)` 可以提示一次未显示的 Python 表达式。
内置命令工具通过 `python -c` 成功运行但标准输出为空时，EGAB 引用原始表达式。
Agent 决定是否另行显示它的值。

工具回执超出 Agent 的近期历史上限时，建议和回执状态会优先保留，工具输出按剩余空间截取。

自定义工具如果用布尔字段表示操作是否成功，可在 `Tool` 上设定
`success_field="accepted"`。收到该字段为 `false` 的回执时，EGAB 会提示一次，
由 Agent 根据原因决定是否再查证或重试。

## 在主 Agent 中按需聊天

资料目录可省略；若使用 knowledge="./knowledge"，该目录须已存在。

```python
from egab import CollaborationConfig, EGAB, OpenAICompatibleModel

egab = EGAB(
    OpenAICompatibleModel.from_env(), knowledge="./knowledge",
    config=CollaborationConfig(max_model_calls=30, max_requests=6),
)
with egab.start("协助排查分页接口", environment_id="api", environment="api-v2") as session:
    # 已执行动作与公开 JSON 观察；不调用模型，不自动验证或续问。
    session.observe(action="读取接口响应", observation={"items": [], "has_next": False})
    reply = session.chat("这个响应能证明没有下一页吗？", candidate={"stop": True})
    print(reply.message, reply.sources)
    # 主 Agent 可采纳观察建议，也可根据自己的计划行动。
    session.observe(action="读取接口协议", observation="协议说明末页没有 next_page")
    reply = session.chat("结合新观察，说明判断条件和仍未确定的部分")
    print(reply.message, session.report()["model_calls"])
```

常用流程是 `start → observe / chat → close`。observe 被动记录公开观察，无需关联编号；chat 支持可选 candidate、context、max_model_calls。candidate 尚未被执行，context 只接受字典或 None。

若希望 EGAB 主动提供帮助，把以下调用放在主 Agent 正常生成下一个动作之前：

```python
reply = session.brief(context={"queries_remaining": remaining})
if reply is not None:
    main_agent.receive(reply.to_dict())
action = main_agent.choose()
```

`main_agent` 代表已有主循环。`brief(candidate=None, context=None, max_model_calls=None)` 无需问题文本；没有值得介入的新信息、相同状态已讨论或预算耗尽时返回 None，直接继续原流程。数据库自动咨询需要新的相关正向证据，错误或空结果本身不足以触发；历史资料及回读范围随实际对象或已有具体取证目标收窄。显式 chat 仍可讨论错误和其他检索资料。通用环境仅根据新增公开观察或历史信息判断，不套用 SQL 规则。context 可提供 queries_remaining、actor_calls_remaining，任一为零时不再生成动作建议；需要讨论已有结论仍可 chat。所有入口共享会话调用预算与截止时刻，观察本身不触发模型。

观察问题直接写在回复 message 中，主 Agent 自行决定是否执行，普通 observe 后再次 chat 即可；系统不会自动认定新回执满足旧请求。也可调用 `session.cancel("本次不做这项检查")` 结束当前咨询，或直接聊另一个问题；取消与换问题不重置任务预算。

每个会话默认有公开证据回读和有界算术能力，不依赖 experience。helper 的回读选项只包含被省略或文本截断的来源；完整可见的旧 schema 即使 stale 或结构不完整，也无需再次读取。提供 knowledge 后增加只读文件工具；也可显式提供其他资料工具。EGAB 不自动获得主 Agent 的环境执行能力，SQL 等动作仍由主 Agent 自己执行。

若希望主 Agent 自主求助，向现有工具注册 interface 加入 `session.as_tool()`。工具名仍是 ask_egab，内部调用 chat，参数是 question 与可选 candidate、context，没有 reply_to；不需要替换主循环。

helper 普通聊天只回复 message 和 sources，不要求进度或观察请求表单。sources 最多八个可见来源，无相关来源时为空；工具结果另行交付。宿主 kind 为 information，不能据此推断语义已验证；不可交付时为 unavailable。delivery 区分可见、交付和主动引用，adoption=not_observed 表示不能证明主 Agent 采用了材料。实际交付仅保留本轮引用及其证据依赖，下一轮替换当前集合；旧来源仍可按稳定 ID 回读。默认最终序列化回复上限 max_delivery_chars=12000，过大返回 delivery_limit，不会保留失去证据的结论。旧 ask 保留原握手合同。

默认每轮最多六次内部决策，整个任务最多 30 次模型调用；可选 max_requests 限制累计聊天次数。各轮 job 共享任务预算和截止时刻：显式 start(..., deadline=...) 使用同一主机 monotonic 时钟；未提供则为会话启动时刻加 config.timeout，默认 60 秒，包含等待主 Agent 的时间。chat(..., max_model_calls=n) 只限制本轮，不能重置预算。不能用 Unix 时间戳作为 deadline。

## 数据库经验与通用观察

通用例子显式指定 environment_id="api"，保留任意公开 JSON；该 adapter 不支持自动归纳可迁移经验，报告会明确说明。experience=True 不改变工具和协作指令，也不会令通用观察自动具备经验学习能力。

数据库场景显式指定 environment_id="clbench-database"，让 EGAB 内部管理受支持经验：

```python
egab = EGAB(model, experience=True)
with egab.start("协助检查数据库结构", environment_id="clbench-database", environment="schema-v1") as first:
    first.observe(action=executed_query, observation=public_query_result)
    first.chat("公开结构中有哪些可复用信息？")

with egab.start("协助下一项查询", environment_id="clbench-database", environment="schema-v1") as second:
    reply = second.chat("已有经验能支持哪些下一步？")
```

关闭会话时仅从公开数据库元数据、格式、类别样本、声明关系和窄错误约束提取经验，不保存 SQL、任意结果行或答案。同一 EGAB 实例在前一会话关闭后可开始下一任务；环境修订 environment 变化使旧事实 stale，retain_experience=False 在新任务清空经验。默认 collaboration-v1 + experience=True 保留已有数据库经验兼容行为；其他未知环境不会根据内容猜领域。

## 其他进程接入

```bash
egab collaborate --knowledge ./knowledge --max-requests 6
```

stdin 每行 JSONL 对应一行 JSON 响应：

```jsonl
{"op":"start","task":"协助排查分页接口","environment_id":"api","environment":"api-v2"}
{"op":"observe","action":"读取接口响应","observation":{"has_next":false}}
{"op":"chat","question":"这个观察支持什么判断？","candidate":{"stop":true}}
{"op":"cancel","reason":"主 Agent 已决定自行继续"}
{"op":"close"}
{"op":"start","task":"检查另一个接口","environment_id":"api"}
{"op":"close"}
```

close 关闭当前任务，进程继续接收下一次 start；EOF 才退出，并自动关闭仍打开的任务。启用 --experience 后，同进程可跨数据库任务保留经验；--no-retain-experience 选择逐题重置。默认不写输出文件，可选 --out 指定新目录保存事件与报告；多任务 report.json 带 sessions。使用 --max-delivery-chars、--memory-max-facts、--memory-max-chars 调整相应规模。

旧 ask、reply_to 和 observe.response_to 仍支持原严格关联流程；不匹配编号报错。旧等待可用 cancel 结束，过期清除 pending，重复等待不追加历史或调用模型。新接入使用 chat 和普通 observe 即可。完整字段见 [CLI 参考](cli-reference.md)。

数据库新冻结默认 protocol 11、`--assistance-mode brief`，`--entry-control` 可增加静默控制臂；`--assistance-mode chat` 保留显式聊天模式。ALFWorld 为 collaboration interface revision 4，尚未接真实模型。最新完整 v11 真实结果没有任务净收益，见[数据库实验](database-experience-benchmark.md)。开发迭代用 `freeze --arms egab_experience --baseline-from <已有 campaign>` 仅顺序回归 C 的 40 题并复用历史 baseline；Actor/helper 权重各加载一次。`--helper-calls-per-question`、`--helper-requests-per-question` 和 `--helper-timeout-seconds` 可显式冻结 helper 预算，默认仍为 6/6/20 秒；旧冻结与成绩保留。

## 兼容工具与离线演示

egab run 保留为内部工具循环调试入口。既有经验工具可单独检查，不是常用协作接入的前置流程：

```bash
egab coverage-contract demo --out /tmp/egab-coverage-contract-demo
egab operation-memory demo --out /tmp/egab-operation-demo
egab operation-study demo --out /tmp/egab-operation-study-demo
```

输出目录须尚不存在。演示不调用模型，合成结果仅用于检查来源绑定、适用条件和比较流程。面向 SQLite 工具循环的零模型调用前向/后向证书门控（`EpistemicCoverageContract` / `egab coverage-contract`）见[双向认知覆盖契约](epistemic-coverage-contracts.md)。经验工具见[操作经验](operation-memory.md)和[比较协议](operation-study.md)，旧宿主接口见 [AppWorld](appworld-episode.md)、[AppWorld 比较](appworld-study.md)、[OS](os-interaction-episode.md)。工程检查使用 make check、make release-check，旧材料见[历史档案](../history/README.md)。
