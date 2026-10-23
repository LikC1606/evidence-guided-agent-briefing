# EGAB 系统说明

更新：2026-10-23。

EGAB（Evidence-Guided Agent Briefing）是配合已有主 Agent 的独立协作 Agent。它使用公开观察、资料工具和受支持的经验回答问题；主 Agent 负责规划、环境动作和最终提交。

当前工作树在 v9 回复合同上完成交付去重、adapter 检索接线和可选入口控制对照。最近完整真实数据库实验仍为 v9b：A/B/C 各 40 题答对 4/3/3 题，尚无净收益。本轮改动尚未进行真实模型测试，不能将 v9b 成绩视为本轮结果。

## 常用 interface

创建 EGAB(...).start(task, ...) 后，被动回传观察，需要帮助时按需聊天：

```python
from egab import CollaborationConfig, EGAB, OpenAICompatibleModel

egab = EGAB(
    OpenAICompatibleModel.from_env(), knowledge="./knowledge",
    config=CollaborationConfig(max_model_calls=30, max_requests=6),
)
with egab.start("协助排查分页接口", environment_id="api", environment="api-v2") as session:
    session.observe(action="读取接口响应", observation={"items": [], "has_next": False})
    reply = session.chat("这个响应能证明没有下一页吗？", candidate={"stop": True})
    print(reply.message, reply.sources)
    # 主 Agent 自行执行；记录新观察不会自动验证或续问。
    session.observe(action="读取分页协议", observation="末页响应省略 next_page")
    reply = session.chat("结合新观察，先前判断有哪些适用条件？")
```

`chat(question, candidate=None, context=None, max_model_calls=None)` 每轮开展一次协作 job。candidate 是尚未执行的有限 JSON 值，context 只接受字典或 None。observe 接受公开 JSON，分配稳定的本题 O1、O2 来源编号；调用方不必管理编号，它不调用模型、不执行建议，也不把收到观察当成验证成功。

`session.as_tool()` 返回名为 ask_egab 的工具，执行常用 chat。工具参数为必需的 question 和可选 candidate、context，不包含 reply_to。主 Agent 可直接聊天，也可通过已有工具注册 interface 自主决定何时求助。

helper 的默认回复工具只要求两个字段：

```json
{"tool":"respond_to_main_agent","arguments":{"message":"请确认响应的计量单位。","sources":["O1"]}}
```

message 可直接包含信息、建议、问题或不确定性；sources 最多八个可见 O/M/Q/T 来源编号，无相关证据时用空列表。资料工具成功返回后，宿主分配稳定的 T 编号，标为 information_tool 来源；它不是历史经验，文件路径也不自动成为引用。普通聊天不填写 kind、progress、scope、unknowns 或 request。提示、工具 schema 和带完整外层的修复示例由同一份回复合同提供；修正仍消耗原预算。

普通 chat 的公共序列化回复不包含 kind；内部诊断仍记录 information / unavailable。调用方按 status 判断本轮是否成功交付，不能由成功交付推断事实已验证。提问直接写在 message 中，不建立待处理观察锁。

观察建议是可选的，不锁住下一次 chat。主 Agent 可以执行自己的动作后普通 observe，再聊新观察，也可以直接换问题；系统不会自动认定新回执回答了旧请求。`cancel(reason)` 结束当前咨询、清除待处理追问和当前证据交付集合，不清空已记录观察，也不重置任务预算。关闭时，仍未完成的 job 记录为 unresolved 或 expired。

## 证据交付

普通 `chat` 和 `as_tool()` 回复的公共格式只有 `reply_id`、`status`、`message`、`sources`、`delivered_evidence` 五个字段。调用成本、job、可见来源、进度和交付诊断属于 `session.report()` / events；旧 `ask` 继续返回完整兼容格式。系统不从正文推断语义字段，也不自动补来源或验证结论。

delivery 分别记录模型可见的 visible_ids、本轮实际交付的 delivered_ids 和主动引用的 cited_ids。delivered_evidence 只包含本轮引用及其证据依赖，例如 M 事实指向的 Q 原始来源；不会把全部检索历史自动交付。下一轮替换当前交付集合，旧正文不会一直固定在主 Agent 输入中。adoption="not_observed" 表示没有证据证明主 Agent 采用了材料。

`CollaborationConfig.max_delivery_chars` 默认 12000，检查最终序列化回复的完整规模。超限返回 status=delivery_limit，清除该轮结论及证据，提示缩小问题；不会删除证据后继续保留失去依据的结论。

会话公开 source registry 按稳定 ID 保存回读来源，不依赖列表位置。已登记的旧来源仍可由 read_public_evidence 回读，退出当前交付集合不等于删除出处。回读排除 terminal、已结束实例的回执和评测私有字段；可见或引用均不能证明语义正确或主任务完成。

长 T 来源在模型输入中有明确节选标记，本轮引用与交付使用模型实际见到的节选；系统不会把未展示正文当作模型已读。registry 保留原公开来源，可用 read_public_evidence 显式回读；回读也遵守可见范围和大小限制。

`start(..., historical_evidence={"M1": {...}, "Q0:O1": {...}})` 可显式登记公开历史来源。历史保留阶段、失效和验证标签，标为 historical_experience；它不能冒充本题 O1 的真实执行。普通 context 是调用方信息，不自动成为执行回执。

求助历史按 max_history_chars=24000 选择，省略和不完整回执均有标记。不合法或不可见的引用进入既有工具错误反馈，修正仍占原预算，不额外启动复查模型。

## 工具与预算

每个 session 独立持有 read_public_evidence 和 calculate；前者只读已登记公开来源，后者仅做有界算术。它们不依赖 experience。可选 knowledge 目录增加只读的 list_files、read_file，也可显式提供其他资料工具。EGAB 不自动继承主 Agent 的环境工具，不执行主 Agent 的 SQL 或最终提交。experience 不改变协作指令或工具集合。

默认每轮最多六次内部决策，每个任务累计最多 30 次模型调用；max_requests 可限制累计求助次数。chat 的各轮 job 共用任务调用数、求助次数、成本和截止时刻，换问题与 cancel 都不能续命。任务 deadline 显式提供时使用该值；未提供时为 session.started + config.timeout，默认 60 秒，包含等待主 Agent 的时间。单轮内部调用也受剩余时间约束。

`start(..., deadline=time.monotonic()+seconds)` 必须使用同一主机的 monotonic 时钟，不能传 Unix 时间戳、日期或跨主机时钟。`chat(..., max_model_calls=n)` 仅限制本轮，实际调用还受累计剩余预算约束。同步工具与模型的实际超时取决于 implementation，不把调用前后检查描述为进程硬中断。

已发生的模型调用、token 和耗时全部累计；缺失 token 用量不按已测零值报告。日志回调失败记录为 sink_errors，不抹掉成本。内部循环为最后决策保留回复机会，忽略提示仍按原预算结束，不补额外调用。模型配置使用 EGAB_BASE_URL、EGAB_MODEL 和可选 EGAB_API_KEY，没有默认付费 endpoint。

## 领域经验

领域解释是 EGAB implementation 的内部 seam，不要求主 Agent 安装插件或手工串接提取、检索、投影：

| environment_id | 解释方式 |
| --- | --- |
| clbench-database | 数据库 adapter；启用经验时保留公开 SQLite 元数据与窄约束 |
| 默认 collaboration-v1 且 experience=True | 兼容既有数据库经验行为 |
| 其他显式环境，以及未启用经验的默认环境 | 通用 adapter，保留任意公开 JSON；不支持自动经验归纳 |

选择依据为明确环境标识，不从任务文字或 SQL 样式猜领域。接口排查示例显式使用 environment_id="api"。数据库调用显式使用 environment_id="clbench-database"：

```python
egab = EGAB(model, experience=True)
with egab.start("协助数据库查询", environment_id="clbench-database", environment="schema-v1") as session:
    session.observe(action=executed_query, observation=public_query_result)
    reply = session.chat("已有公开结构能支持哪些修复？", candidate=proposed_query)
```

数据库 adapter 内部管理 ExperienceBank 创建、保留、阶段失效、动态检索及关闭时提取；session 通过 `prepare_experience(task, question, candidate, receipts, stage)` 请求检索，调用方不拼接数据库专用 query。只保留受支持的元数据、格式、类别样本、声明关系与窄错误约束，不将 SQL、任意结果行或答案变为经验。复用同一 EGAB 实例可跨任务保留，前一会话先关闭；retain_experience=False 在下一任务重置。环境修订 environment 改变使旧事实 stale，question_index 默认按实例顺序分配。经验规模默认为 48 条、检索 JSON 8000 字符。检索省略原因（relevance、stale_limit、char_budget、fact_limit）和容量退役计数只在 `retrieval_diagnostics` report/event 字段中返回，不占 snapshot 预算。通用 adapter 在报告中明确 automatic_extraction_supported=False。

## 兼容 interface

旧 `ask(question, reply_to=...)` 与 `observe(..., response_to=request.id)` 由兼容 adapter 维护，继续接受旧 kind/progress 合同；finding 要求 scope/unknowns，need_observation 要求 request 的 gap/why/observation。response_to 必须匹配已登记观察请求；错误编号拒绝且不调用模型。旧 ask 在等待关联回执时返回原 need_observation / waiting_observation，不调用模型、不增加求助计数、不追加重复历史或延长 deadline；过期清除 pending。cancel(reason) 可退出旧等待，后续也可直接使用 chat。旧文字追问可用匹配的 reply_to 回答；新接入使用 chat 即可。

chat 直接进入会话内核；ask 经兼容 adapter 调用同一内核。切换入口共享调用数、费用、任务截止时刻和证据登记；旧等待被普通聊天结束后，迟到的关联观察仍可保存，但不能重开旧 job 或自动验证新讨论。

`EGAB(..., response_validator=validator)` 保留显式领域建议检查。函数为 validator(arguments, *, task, question, sources, context, prior_replies)，返回 None 或非空拒绝字符串。默认 chat 的 arguments 为 message/sources；旧 ask 仍传旧合同。关键字 sources 是可见来源正文映射。它只获得公开可见数据副本，不取得执行权，拒绝修正计入原预算；模型支持与引用不等于独立语义验证。

## 实现与进程接入

| 模块 | 职责 |
| --- | --- |
| [collaboration_agent.py](../scripts/collaboration_agent.py) | 会话内核、chat、预算、证据登记和交付 |
| [collaboration_reply.py](../scripts/collaboration_reply.py) | 默认 message/sources 合同、工具与修复示例 |
| [collaboration_legacy.py](../scripts/collaboration_legacy.py) | 旧 ask/reply_to/response_to 合同与等待语义 |
| [collaboration_domain.py](../scripts/collaboration_domain.py) | 内部数据库与通用证据 adapter |
| [collaboration_information.py](../scripts/collaboration_information.py) | 每会话公开证据回读与有界算术 |
| [collaboration_evidence.py](../scripts/collaboration_evidence.py) | 引用依赖展开和当前交付呈现 |
| [experience_memory.py](../scripts/experience_memory.py) | 数据库 adapter 使用的窄经验 implementation |
| [database_evidence.py](../scripts/database_evidence.py) | 公开 SQLite 回执标注与结构提取 |
| [run_collaboration.py](../scripts/run_collaboration.py) | stdio 多任务循环与可选归档 |
| [agent.py](../scripts/agent.py)、[agent_model.py](../scripts/agent_model.py)、[agent_tools.py](../scripts/agent_tools.py) | 内部模型工具循环、模型调用与工具协议 |

`egab collaborate` 逐行处理 start、observe、chat、cancel、close，兼容旧 ask。close 只关闭当前任务，进程可再次 start 并复用受支持经验；EOF 退出并关闭未关闭会话。可选 --out 保存 events.jsonl 与 report.json；多任务报告带 sessions 列表。字段见 [CLI 参考](cli-reference.md)。

## 研究边界

数据库默认冻结使用 protocol 9，新 ALFWorld 冻结使用 collaboration_interface_revision=3，均只由主 Agent 显式聊天，不自动触发协作。v9 简化 helper 回复；原环境、执行和原生评分继续归主宿主，全部额外成本计入。旧冻结与负面结果不改写，交付通过不等于任务净收益。

数据库 `freeze --entry-control` 显式启用 protocol 10 四臂；省略该选项仍为 protocol 9 三臂。新增 entry_control 与 B/C 使用字节相同的 ACTOR_INSTRUCTIONS + CHAT_ACTIONS，ASK_EGAB 仍消耗一次 actor 调用，但仅返回五字段 no_information 空帮助，不创建 EGAB/session，不调用 helper 或资料工具，不提取、保留或合并经验，guard 与语义辅助关闭。原 QUERY/ANSWER 执行和评分路径不变。

分析保留原 C-vs-A/B 逐题对照，并增加 control_vs_baseline、B_vs_control、C_vs_control 的原生分数和完整调用/token/生成耗时差值。control-vs-baseline 衡量加入求助入口及空帮助路径的整体影响，B/C-vs-control 衡量真实协作相对空帮助的影响；它们不单独证明建议语义或主 Agent 采用。尚未运行本轮真实四臂测试。

本轮行为定向回归为 627 项测试及 32 个子测试通过，文档复验为 8 项通过；全仓仍有历史失败，具体记录见[数据库实验](database-experience-benchmark.md)。

v9b 冻结前通过594项相关测试及32个子测试、Python3.10干净安装25/25及wheel构建152项必需文件检查；18项冻结源码hash与当时工作树一致。这些历史检查不代表本轮工作树验证。真实模型公开合成预检r5早于末次长T投影修复，为9/9合法交付且含预期引用，但两个预期资料工具仅一个实际执行，计算场景未执行calculate，不能据此主张末次修复后的真实模型行为、语义正确或任务收益。pilot-v9在冻结和合成预检后发现长T来源问题，未进入真实benchmark推理；修复后的全新pilot-v9b通过原生120题合成预检，再从头完成真实三臂120题，未拼接旧A。

最近完整数据库v9b三臂答对4/40、3/40、3/40，平均reward为0.046665 / 0.0416675 / 0.0416675，总token为534,170 / 805,538 / 897,415。B/C相对A均丢失1题、没有救回题，成本为1.51/1.68倍；C与B逐题成功相同、成本多11.41%，尚无经验净收益。B的7/12次咨询形成合法新交付，其余5次request_limit；C的5/7次形成合法新交付，其余2次delivery_limit。C的4条合法回复包含9次历史引用并展开10次历史正文交付；B/C均无协议错误或缺必需字段错误，schema错误1/2次均为sources超量。这些计数证明结构交付，不能证明建议正确或主Agent采用。该开发序列已反复使用，不支持泛化或显著性结论。

历史v8b为4/3/4题，C的11次回复均不可用、历史经验未交付；其冻结和成绩保留。此前ALFWorld开发测试两组均为9/12。具体结果见[研究状态](RESEARCH_STATUS.md)、[数据库实验](database-experience-benchmark.md)和[ALFWorld协作测试](alfworld-collaboration-benchmark.md)。旧研究和宿主兼容入口见[仓库地图](repository-map.md)。
