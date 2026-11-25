# EGAB CLI Reference

EGAB 是与已有主 Agent 协作的独立 Agent。常用 Python interface 为 session.chat(...)，其他进程通过 egab collaborate 的 stdio 交流；环境执行和最终提交由主 Agent 负责。系统说明见 [system.md](system.md)。

## Collaborate over stdio

配置已有模型服务的 EGAB_BASE_URL、EGAB_MODEL，认证时再配置 EGAB_API_KEY。没有默认付费 endpoint；--base-url、--model 优先于环境变量。

```bash
egab collaborate --knowledge ./knowledge --max-requests 6
```

每个会话默认持有 read_public_evidence 与 calculate，分别回读已登记公开来源和执行有界算术，不依赖 --experience。可选 --knowledge 指向已有目录，再增加 list_files 和 read_file。EGAB 不继承主 Agent 的环境工具、写入或命令执行权；数据库 SQL 仍由主 Agent 执行并消耗原生 QUERY 预算。

| 参数 | 默认与用途 |
| --- | --- |
| --knowledge PATH | 可选，已有的只读资料目录 |
| --base-url URL、--model NAME | 覆盖模型环境变量 |
| --max-steps N | 每次求助最多六次内部决策 |
| --max-model-calls N | 当前任务累计最多 30 次模型调用 |
| --max-requests N | 可选，累计求助次数上限；brief、chat 与兼容 ask 共用计数 |
| --timeout SECONDS | 未显式指定 deadline 时，从会话启动计时，默认 60 秒；换问题不重置 |
| --request-timeout SECONDS | 单次模型请求 socket 时限，默认 60 秒 |
| --max-tokens N | 单次模型输出上限，默认 1024 token |
| --experience | 默认关闭；启用受支持领域的经验生命周期，不改变工具或协作指令 |
| --no-retain-experience | 开始下一任务时清空经验 |
| --memory-max-facts N | 最多保留 48 条数据库经验事实 |
| --memory-max-chars N | 检索经验 JSON 字符预算，默认 8000，最小 256 |
| --max-delivery-chars N | 最终序列化协作回复字符预算，默认 12000，最小 2048 |
| --out PATH | 可选，尚不存在的归档目录 |
| --memory-bank PATH、--memory-sources PATH | 高级兼容经验来源审计，来源根默认是 bank 所在目录 |

stdin 一行 JSONL 请求对应一行 JSON 响应：

| op | 字段与用途 |
| --- | --- |
| start | 必需 task；可选 task_id、task_group_id、environment_id、observations、historical_evidence、environment、question_index、deadline |
| observe | 已执行 action 和公开 observation；可选 context；被动记录，无需关联 ID，不调用模型 |
| brief | 可选 candidate、context、max_model_calls，无 question；动作前拉取建议，静默时 result 为 null |
| chat | 必需 question；可选 candidate、context、max_model_calls；常用聊天入口 |
| cancel | 可选 reason；结束当前咨询，清 pending 与当前交付集合，不重置任务预算 |
| close | 关闭当前任务并返回报告；进程继续运行，可再次 start |
| ask | 兼容旧严格关联流程；question 与可选 candidate、reply_to、context、max_model_calls |

```jsonl
{"op":"start","task":"协助排查分页接口","environment_id":"api","environment":"api-v2"}
{"op":"observe","action":"读取接口响应","observation":{"has_next":false}}
{"op":"chat","question":"这个响应能支持哪些判断？","candidate":{"stop":true}}
{"op":"cancel","reason":"本次不检查该假设"}
{"op":"close"}
{"op":"start","task":"检查另一个接口","environment_id":"api"}
{"op":"close"}
```

成功响应形如 {"ok":true,"op":"chat","result":...}，chat.result 是协作回复；错误形如 {"ok":false,"op":...,"error":{"type":...,"message":...}}，不启动该次求助。一个进程可以依次处理多个任务，每次新 start 前须关闭当前会话；EOF 退出并自动关闭未关闭任务，不额外向 stdout 输出关闭消息。

例如 `{"op":"brief","context":{"queries_remaining":8},"max_model_calls":2}`。没有值得介入的新信息、同一观察与候选动作已讨论、环境/actor 预算为零或会话资源耗尽时，返回 `{"ok":true,"op":"brief","result":null}`；调用方直接继续原主循环。实际建议与 chat 使用相同五字段回复。brief 失败不注入 unavailable 消息，成本与状态仍记录在报告和事件中；它与 chat 共用预算及截止时间。未执行 candidate 不产生执行回执。

start.environment_id 决定内部领域 adapter：clbench-database 使用数据库解释；默认 collaboration-v1 与 experience=True 保留既有数据库兼容行为；其他显式环境使用通用公开 JSON，不支持自动经验归纳，也不根据 SQL 内容猜领域。接口例子应显式 environment_id="api"，数据库例子应显式 environment_id="clbench-database"。start.environment 是修订标签，变化使旧经验 stale，省略时使用 environment_id；question_index 是可选非负整数，默认按实例顺序分配。

start.deadline 必须是同一主机 time.monotonic() 的有限数值，例如 time.monotonic()+60；不能是 Unix 时间戳、日期、跨主机时钟或布尔值。chat 显式 deadline 使用该值；省略时采用 session.started + config.timeout。各轮 job 共用任务截止时刻，等待主 Agent、取消与换问题都不能延长它。每轮仍受剩余时间约束。

chat.candidate 是未执行的有限 JSON 值；chat.max_model_calls 是可选正整数，只限制本轮，不能重置累计调用预算。observe、chat 和兼容 ask 的 context 只接受对象或 null。observe 不自动调用 helper，不自动验证，也不推断某条回执已满足旧请求。

helper 的 chat 回复工具只接受 message 和 sources，二者必需；sources 最多八个可见 O/M/Q/T 编号，无相关来源时为空。资料工具成功结果由宿主登记 T 编号，可引用及回读。信息、建议、问题和不确定性都写在 message 中，文件路径不是注册来源，实际资料工具结果另行交付。提示、schema 与修复示例共享同一回复合同。

宿主回复 kind 为 information，表示消息交付，不表示语义已验证；无法交付时为 unavailable。普通聊天不产生 need_observation 或 pending 锁。主 Agent 可执行自己的动作后普通 observe，再 chat 讨论新观察，也可忽略、换问题或 cancel；系统不会把观察收到当作假设验证。当前任务模型调用、求助次数、token 和耗时累计；max_requests 同时约束多轮聊天。

普通回复只包括 reply_id、status、message、sources、delivered_evidence；job、cost、delivery 和兼容字段保留在 report/events 的诊断中。delivery 分开记录 visible_ids、delivered_ids、cited_ids，adoption=not_observed 不表示已采用。只交付本轮引用及其依赖，下一轮替换当前集合，不自动加入全部历史。max_delivery_chars 检查最终序列化回复；超限移除该轮结论与证据，不保留失去依据的结论。

source registry 按稳定 ID 提供公开回读，不依赖 receipt 顺序；退出当前交付集合的旧来源仍可回读。terminal、已结束实例和私有评测字段排除。start.historical_evidence 可显式登记历史 M/Q 来源，如 {"M1":{"claim":"历史规则","status":"stale","semantically_verified":false}}；历史不等于本题 observe 分配的 O 回执，也不证明本题成功。

helper 的默认 read_public_evidence 只列出本次被省略或文本截断的来源；全部正文完整可见时不提供该工具。资料工具产生新的截断 T 来源后，下一次决策更新工具及 evidence_id 选项。stale 和 schema.complete=False 不表示文本被截断；用户显式提供的同名工具保留原合同。

--experience 在数据库任务关闭时从受支持公开元数据和约束提取经验，再由 EGAB 动态检索。它不保存 SQL、任意结果行或答案。复用同一进程可以跨任务保留；--no-retain-experience 逐题重置。通用 adapter 的报告明确 automatic_extraction_supported=False。

兼容 ask 保留旧 kind/progress 合同，可使用 reply_to 回答旧文字追问；finding 要求 scope/unknowns，need_observation 要求 request 的 gap/why/observation。observe.response_to 必须精确匹配已登记 request.id；迟到回执可保存，但不重开旧 job。未关联的旧 ask 返回原 need_observation / waiting_observation，不调用模型、不增加求助次数、不追加重复历史、不延长 deadline；过期清 pending，cancel 可主动退出。常用 chat 无需这些关联字段。session.as_tool() 名称仍为 ask_egab，schema 只有 question、可选 candidate 和 context，不含 reply_to。所有入口共用会话内核和任务资源。

默认每轮最多六次内部决策，每个任务累计最多 30 次模型调用。近期历史上限 max_history_chars 默认 24000，仅 SDK 配置。缺失 token 用量不按已测零值报告，同步模型和工具的实际超时取决于 implementation。

默认不向 baseline 目录写文件。可选 --out 保存 events.jsonl 与 report.json；单任务报告保留会话格式，多任务报告包含 sessions 列表与累计 model_calls。日志回调失败记录在 sink_errors，不抹掉已有调用成本；报告不替代原任务评分。

数据库新冻结默认 protocol 11、`--assistance-mode brief`；`--assistance-mode chat` 保留 v9/v10 显式聊天，已有缺少该字段的冻结计划仍按原聊天模式执行。`--entry-control` 可增加静默控制臂。ALFWorld 使用 collaboration_interface_revision=4（说明在续写点前，stagnation/低预算 check-in 各每集至多一次）；revision 3 及更早冻结按其快照重放。最新完整v11以7B actor和14B helper运行，历史baseline/B/C为4/2/1题，仍无任务净收益，详见[数据库实验](database-experience-benchmark.md)。旧冻结与结果不修改。Python 示例见[快速开始](quickstart.md)。

## Epistemic Coverage Contract (Zero-LLM-Call SQLite Gate)

`egab coverage-contract` 运行零模型调用的双向认知覆盖契约（`ECC v2.1`），对 SQLite 公开回执执行前向查询门控（`F1`–`F3`）与后向答案门控（`C1`–`C5`、`C3b`、`C4e`、`C5d`）。详见 [epistemic-coverage-contracts.md](epistemic-coverage-contracts.md)。

```bash
egab coverage-contract demo
egab coverage-contract demo --out /tmp/egab-ecc-demo
egab coverage-contract check-query --sql "SELECT * FROM missing_tbl" --trace-json ./trace.json
egab coverage-contract check-answer --prompt "How many users exist?" --answer "42" --trace-json ./trace.json
```

`--out` 若提供则须为尚不存在的目录；`--version` 支持 `v2.1`（默认冻结版）、`v2`、`bi_v1`、`v1`。

## Advanced: Internal Loop Debugging

`egab run` 保留为内部模型与工具循环的调试入口。它直接执行工作目录工具，其权限、结果文件和完成状态只属于该调试运行，不代表 EGAB 协作模式接管 baseline。下面列出该入口的现有选项：

```bash
egab run "查看目录中的文件，整理一份 summary.md" --workspace ./work
```

模型配置沿用上述环境变量。

| 参数 | 默认与用途 |
| --- | --- |
| `task` | 要执行的任务，作为位置参数传入 |
| `--task-file PATH` | 从 UTF-8 文件读取任务，与位置参数二选一 |
| `--workspace PATH` | Agent 的工作目录，默认 `.`，目录须已存在 |
| `--base-url URL` | 模型服务地址；覆盖 `EGAB_BASE_URL` |
| `--model NAME` | 服务提供的模型名；覆盖 `EGAB_MODEL` |
| `--max-steps N` | 最多 30 次决策 |
| `--max-model-calls N` | 最多 60 次模型请求，包含复查和重问 |
| `--timeout SECONDS` | 在模型和工具调用前后检查的运行时间预算，默认 300 秒 |
| `--request-timeout SECONDS` | 单次模型请求的 socket 时限，默认 60 秒 |
| `--max-tokens N` | 单次模型输出上限，默认 2048 token |
| `--allow-shell` | 增加按 argv 执行的 `run_command` 工具，默认关闭 |
| `--review` | 开启内部决策复查，默认关闭 |
| `--review-interval N` | 复查间隔，默认每五次决策；最终提交前也触发 |
| `--tool-argument-feedback` | 在支持的参数错误后引用回执并建议如何修正，默认关闭 |
| `--source-location-feedback` | 工作区读取失败时提示先前列表中唯一匹配的文件路径，默认关闭 |
| `--budget-feedback` | 执行预算接近上限时，提示剩余次数并建议优先核对会影响结果的证据，默认关闭 |
| `--silent-output-feedback` | 内置命令工具成功执行 `python -c` 且标准输出为空时，提示未显示的末尾表达式，默认关闭 |
| `--memory-bank PATH` | 使用已有操作经验库，默认关闭 |
| `--memory-sources PATH` | 经验源根目录，默认是 bank 文件所在目录 |
| `--environment-id ID` | 经验匹配的环境标识，默认 `workspace-v1` |
| `--task-id ID`、`--task-group-id ID` | 可显式指定隔离标识；默认每次生成新的任务标识，任务组使用同一值 |
| `--out PATH` | 尚不存在的运行目录；默认 `workspace/.egab/runs/<unique>` |
| `--json` | 向 stdout 输出完整结果 JSON |

默认工具为 `list_files`、`read_file`、`write_file`。模型按 JSON 动作协议调用工具；格式错误和工具错误写回观察，Agent 在预算内继续执行。启用 `--allow-shell` 才增加 `run_command`；其 `command` 参数是 argv 列表，例如 `["python", "script.py"]`。

文件工具检查工作目录边界；命令工具按宿主权限执行。网络 socket 时限约束等待数据的时间，持续传输和命令清理可能使实际耗时超过总预算；自定义同步组件须自行遵守时限。

调试入口的 `--review` 默认每五次决策及提交前生成短 note，当轮重问 actor 一次。reviewer 与 reask 和普通决策共享调用及时间上限。这不要求协作接入方逐步复查，也不改变主 Agent 的控制权。

`--memory-bank` 自动校验并审计经验来源，在运行中复用 `OperationRuntime` 完成选择与交付；源文件默认相对 bank 所在目录解析，也可用 `--memory-sources` 指定来源根。任务和任务组标识默认每次唯一，SDK 可显式提供。SDK 直接接收 bank 字典时校验内容，不声称重审来源文件。经验库的离线制作仍可使用下述高级工具。

答复写入 stdout，运行目录写入 stderr。`--json` 输出的完整结果及 `result.json` 包含答复、状态和运行信息；`events.jsonl` 保存事件，有经验事件时另存 `memory-events.jsonl`。达到限额时同样保留已有轨迹；`completed` 只表示 Agent 给出了 final，不是 benchmark 的正确完成判定。

`usage` 累计已知的 token 字段并标明各字段覆盖的调用数和完整性；缺失用量不会按已测零值报告。

```bash
egab run "整理项目说明" --workspace ./work --review --out ./new-run
egab run "检查并修复项目" --workspace ./work --allow-shell --max-steps 40
egab run "汇总目录内容" --workspace ./work --json
```

## Advanced Compatibility Interfaces

以下经验准备、宿主适配和旧实验命令用于专用研究，不是 EGAB 协作接入的前置流程。SAG / ALFWorld 的冻结独立复查实验见[旧实验记录](alfworld-review-pilot.md)；当前协作接口的 v11 开发对照及各轮记录见[协作测试](alfworld-collaboration-benchmark.md)。

`egab benchmark-database` 提供原生 CL-BENCH Database Exploration 的 `freeze`、`run`、`analyze`；新冻结默认 `--assistance-mode brief`，`--assistance-mode chat` 保留旧模式，`--entry-control` 增加无帮助控制臂。开发迭代使用 `freeze --baseline-from <已有 campaign>` 固定并复用配置匹配的完整 baseline，仅运行新实验臂；报告注明来源，并区分历史成本与新增消耗。正式 `run` 须调用冻结目录内的脚本；协议、命令和结果见[数据库经验实验](database-experience-benchmark.md)。

`freeze --helper-model-path <目录> --helper-model-name <名称>` 让 EGAB 使用独立的本地模型，主 Agent 继续使用原 `--model-path/--model-name`。可选 `--helper-model-revision` 记录上游版本，`--helper-context-tokens` 设置 helper 上下文上限；权重哈希一起冻结和校验。不指定时复用主模型；独立模型的调用、错误、token 与耗时纳入同一费用账本，并兼容已有 baseline 复用。

## Operation Memory

AppWorld 的独立四臂开发协议提供 `python scripts/appworld_content_protocol.py`
的 `freeze`、`audit`、`preflight`；仅冻结和离线构造原生续跑请求，没有 live runner。
内容同一性、来源标签归因和命令见[四臂内容协议](../history/docs/appworld-content-protocol-20261017.md)。

正式续跑使用独立入口 `python scripts/appworld_content_study.py`，依次执行
`freeze --protocol OLD_PLAN --preflight OLD_PREFLIGHT --out FRESH_FREEZE`、
`preflight --plan FRESH_FREEZE/plan.json --out FRESH_READINESS`、
`run --plan FRESH_FREEZE/plan.json --readiness FRESH_READINESS/readiness.json --out FRESH_RUN`。
`run` 从冻结的 key 环境变量读取凭证，也可用 `--provider-config` 指定匹配模型、
wire API 和 endpoint 的本地配置；凭证不会写入计划或传给独立评分进程。
`analyze --run FRESH_RUN` 从原始记录重新核算。
固定八条、零重试、故障停止及成本口径见[四臂正式比较](../history/docs/appworld-content-study-20261017.md)。

The optional `operation-memory` component binds drafts to saved actions and observations,
selects memories using host-provided runtime state, and records delivery separately from
proposed or executed actions. It supports `rule`, `workflow`, `raw`, and `compact` presentations;
`raw` contains the bound source events, with the same prerequisites and completion guard.
`compact` shares identical parameter bindings and, when shorter, a common tool across steps;
it keeps all rule instructions and guards.
The demo is synthetic and makes no model calls; it validates engineering behavior and
does not measure task improvement. Existing frozen FIRE runners remain unchanged.

```bash
egab operation-memory build --sources examples/operation-memory --drafts examples/operation-memory/drafts.json --out /tmp/egab-operation-bank.json
egab operation-memory audit --sources examples/operation-memory --bank /tmp/egab-operation-bank.json
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format rule
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format workflow
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format raw --max-chars 4096
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format compact
egab operation-memory demo --out /tmp/egab-operation-demo
```

Use a fresh output path. `--no-condition-gate` is an explicit ablation option for
`select`; it does not supply missing evidence of applicability. The default gate
requires a true condition and falls back on unknown or false. Details and evidence
boundaries are in [Operation Memory](operation-memory.md).

## Operation Study

`operation-study` freezes a source-bound bank, manually preselected memories and
five arms: `NO_MEMORY`, `STRONG_REMINDER`, `RAW_BOUND_EVENTS`, `WORKFLOW`, `RULE`.
The three memory arms use the same item identity and content hash. A representation
that exceeds the declared budget makes freezing fail rather than selecting another item.

```bash
egab operation-study freeze --bank /tmp/egab-operation-bank.json --sources examples/operation-memory --tasks examples/operation-memory/study-tasks.json --config examples/operation-memory/study-config.json --out /tmp/egab-operation-plan.json
egab operation-study audit --plan /tmp/egab-operation-plan.json
egab operation-study run --plan /tmp/egab-operation-plan.json --out /tmp/egab-operation-run
egab operation-study analyze --run /tmp/egab-operation-run
egab operation-study demo --out /tmp/egab-operation-study-demo
```

Use fresh output paths. The example factory is synthetic and makes no provider
requests. External factories must supply a FIRE-compatible native loop, model,
search and parser; missing dependencies fail explicitly. The runner currently
scores accepted boolean answers against private labels. Other environments need
their own execution and goal-checker integration. See [Operation Study](operation-study.md)
for the protocol, failure handling and cost records.

## AppWorld Episode

`appworld-episode` runs one train task with the external AppWorld `base_react`
prompt, parser and native loop, then grades its saved final state in a separate
process. AppWorld, its data and Python environment are optional external dependencies.

```bash
egab appworld-episode run --config episode-config.json --out /path/to/new-episode-output
```

Use a new output directory and experiment name. Credentials are read from named
environment variables; transport retries are zero. Without optional memory config,
the adapter runs `NO_MEMORY`. See [AppWorld Episode](appworld-episode.md) for the complete
config, budgets, provider usage and independent grading rules.

## AppWorld Study

`appworld-study` freezes and runs the same five arms using the external native
AppWorld actor and independent final-state grading. Task intent is manually
annotated from public train instructions. All arms share a gate based on three
API documents actually returned during the current episode, with at most one
eligible submitted request receiving the frozen presentation.

```bash
egab appworld-study freeze --bank /path/to/bank.json --sources /path/to/sources --tasks /path/to/tasks.json --config /path/to/config.json --out /path/to/new-plan.json
egab appworld-study audit --plan /path/to/new-plan.json
egab appworld-study run --plan /path/to/new-plan.json --out /path/to/new-run
egab appworld-study analyze --run /path/to/new-run
```

Freeze and audit make no model requests. Run requires fresh output, experiment
and cache paths; it stops after infrastructure or unknown-usage failures.
Analysis checks archived identities and recomputes costs and paired development
results. See [AppWorld Study](appworld-study.md) for schemas, exposure and scope.
The optional [identical-prefix mode](appworld-prefix-study.md) first runs
`egab appworld-study prepare-prefix --episode /path/to/original --before-call 3 --out /path/to/new-prefix`
without model requests, then freezes capsules and offline boundary identities into a new study.

## Main Entry Points

Use either the console script or the repository dispatcher:

```bash
egab doctor
python egab.py doctor
```

The collaboration entry points are the `EGAB` Python API and `egab collaborate`.
`egab run` is the retained internal tool-loop debugging interface. The historical
external `reviewg` prototype is a separate implementation.
Advanced experience interfaces are documented in [operation memory](operation-memory.md)
and [paired studies](operation-study.md).

The commands below include retained legacy prior-card, briefing, and benchmark
interfaces. Their availability does not make them the current system definition:

```bash
python egab.py doctor
python egab.py minimal-loop <input.json> --output <result.json>
python egab.py experiment <input.json> --output <fresh_output_dir>
python egab.py prior-render <task_root>/prior_cards.json --task-contract <task_root>/task_context.json --overwrite
python egab.py prior-free-text <task_root>/prior_cards.json --task-contract <task_root>/task_context.json --match-agents <task_root>/AGENTS.md --output-dir <task_root> --overwrite
python egab.py prior-validate <task_root>/prior_cards.json --task-contract <task_root>/task_context.json --agents <task_root>/AGENTS.md --manifest <task_root>/prior_manifest.json --free-text-prior <task_root>/free_text_prior.md --free-text-manifest <task_root>/free_text_manifest.json --native-manifest <task_root>/native_manifest.json --require-reviewed
python egab.py prior-workspace-audit --workspace <run_root>/workspace --arm STRUCTURED_PRIOR --bundle <task_root>/prior_cards.json --manifest <task_root>/prior_manifest.json --task-contract <task_root>/task_context.json --output <run_root>/prior_workspace_audit.json
python egab.py prior-runtime init --bundle <task_root>/prior_cards.json --manifest <task_root>/prior_manifest.json --task-contract <task_root>/task_context.json --agents <task_root>/AGENTS.md --direction higher --baseline-score <score> --output-dir <run_root>/adaptive
python egab.py prior-runtime update --state <run_root>/adaptive/prior_runtime_state.json --portfolio <run_root>/adaptive/candidate_portfolio.json --event <run_root>/round_event.json --overwrite
python egab.py prior-runtime validate --state <run_root>/adaptive/prior_runtime_state.json --portfolio <run_root>/adaptive/candidate_portfolio.json --bundle <task_root>/prior_cards.json --manifest <task_root>/prior_manifest.json
python egab.py prior-study init --task-id <task_id> --run-id <run_id> --arm ADAPTIVE_PRIOR --budget <budget> --budget-unit <unit> --direction higher --adapter-id <id> --adapter-version <version> --adapter-executable scripts/build_public_feedback_envelope.py --adapter-config <adapter.json> --public-output-dir <run_root>/workspace/public --verifier-output-dir <run_root>/verifier --runtime-state <run_root>/adaptive/prior_runtime_state.json --portfolio <run_root>/adaptive/candidate_portfolio.json
python egab.py prior-feedback --action <run_root>/verifier/public_action.json --public-feedback <run_root>/verifier/benchmark_public_feedback.json --config <adapter.json> --public-feedback-source <benchmark_public_checker> --output <run_root>/verifier/public_feedback_envelope.json
python egab.py prior-study update --state <run_root>/workspace/public/public_run_state.json --binding <run_root>/verifier/public_feedback_binding.json --envelope <run_root>/verifier/public_feedback_envelope.json --adapter-executable scripts/build_public_feedback_envelope.py --adapter-config <adapter.json> --runtime-state <run_root>/adaptive/prior_runtime_state.json --portfolio <run_root>/adaptive/candidate_portfolio.json --overwrite
python egab.py prior-study validate --state <run_root>/workspace/public/public_run_state.json --binding <run_root>/verifier/public_feedback_binding.json --adapter-executable scripts/build_public_feedback_envelope.py --adapter-config <adapter.json> --runtime-state <run_root>/adaptive/prior_runtime_state.json --portfolio <run_root>/adaptive/candidate_portfolio.json
python egab.py prior-ledger init --bundle <task_root>/prior_cards.json --manifest <task_root>/prior_manifest.json --task-contract <task_root>/task_context.json --agents <task_root>/AGENTS.md --output <run_root>/belief_ledger.json --arm STRUCTURED_PRIOR --seed 1
python egab.py prior-metrics <run_index.json> --output-dir <analysis_dir>/information-efficiency --require-matched --require-frozen-artifacts
python egab.py prior-pilot --output-dir artifacts/prior-protocol-pilot
python egab.py prior-power --pilot-deltas <pilot>/paired_deltas.json --practical-effect <delta> --harm-threshold <delta> --output <registration>/power_plan.json
python egab.py prior-task-vectorization --output-root <candidate_assets>/mlagentbench-vectorization-v1
python egab.py prior-task-vectorization --check-only
python egab.py prior-study-vectorization-smoke --output-root <artifacts>/vectorization-mechanics-smoke
python egab.py prior-vectorization-autoresearch --output-root <search_root> --repeats 24 --rounds 3 --freeze-only
python egab.py prior-vectorization-autoresearch --output-root <search_root> --repeats 24 --rounds 3 --resume
python egab.py prior-vectorization-autoresearch-score --search-root <search_root> --materialized-root <candidate> --output-root <audit_root> --audit-only
python egab.py prior-vectorization-autoresearch-score --search-root <search_root> --materialized-root <candidate> --output-root <endpoint_root> --analysis-contract configs/vectorization_endpoint_analysis_contract.json --open
python egab.py prior-vectorization-autoresearch --output-root <pilot_root> --repeats 1 --rounds 2 --allow-incomplete-order-block --freeze-only
python egab.py prior-vectorization-autoresearch-v2 --output-root <v2_pilot_root> --repeats 1 --rounds 2 --allow-incomplete-order-block --freeze-only
python egab.py prior-vectorization-autoresearch-v3 --output-root <v3_pilot_root> --repeats 1 --rounds 3 --allow-incomplete-order-block --freeze-only
python egab.py prior-vectorization-autoresearch-v3 --output-root <v3_pilot_root> --repeats 1 --rounds 3 --allow-incomplete-order-block --resume
python egab.py prior-vectorization-autoresearch-v4 --output-root <v4_pilot_root> --repeats 1 --rounds 3 --allow-incomplete-order-block --freeze-only
python egab.py prior-vectorization-autoresearch-v4 --output-root <v4_pilot_root> --repeats 1 --rounds 3 --allow-incomplete-order-block --resume
python egab.py agenthpobench-tabmini-v3-materialize materialize --x-file <TabMini_X.csv> --y-file <TabMini_y.csv> --output-root <split_root> --split-seed 1200 --endpoint-fraction 0.25
python egab.py agenthpobench-tabmini-v3-run --public-data-root <split_root>/public --output-root <v3_root> --arms NO_BRIEF,FREE_TEXT,STRUCTURED_PRIOR,ADAPTIVE_STRUCTURED,IRRELEVANT_PRIOR --seeds 1200 --interventions 5 --provider scripted
python egab.py agenthpobench-v3-audit --input-root <v3_root> --output <v3_root>/protocol_audit.json
python egab.py agenthpobench-tabmini-v3-score --public-x-file <split_root>/public/X.csv --public-y-file <split_root>/public/y.csv --endpoint-x-file <split_root>/verifier_only/X_endpoint.csv --endpoint-y-file <split_root>/verifier_only/y_endpoint.csv --verifier-manifest <split_root>/verifier_only/split_manifest.json --search-complete <v3_root>/seed-1200-structured_prior/search_complete.json --output <v3_root>/endpoint.json --seed 1200
<discoveryworld_checkout>/.venv/bin/python egab.py discoveryworld-reactor-development --discoveryworld-root <discoveryworld_checkout> --mode mechanical-smoke --difficulty Normal --seed 25 --output-root <new_smoke_root>
python egab.py discoveryworld-reactor-audit <new_smoke_root>
<discoveryworld_checkout>/.venv/bin/python egab.py discoveryworld-reactor-development --discoveryworld-root <discoveryworld_checkout> --mode codex --difficulty Normal --seed 25 --max-steps 1000 --instrument-order-index 0 --output-root <new_codex_root>
python egab.py discoveryworld-reactor-audit <new_codex_root>
python egab.py biodiscoveryagent-development --upstream-root <biodiscoveryagent_checkout> --dataset IFNG --mode mechanical-smoke --rounds 2 --batch-size 4 --output-root <new_biodiscovery_smoke_root>
python egab.py biodiscoveryagent-study-plan --output-root <new_matrix_root> --run-output-root <new_runs_root>
python egab.py biodiscoveryagent-study-launch --matrix <study_matrix.json>
python egab.py biodiscoveryagent-study-launch --matrix <study_matrix.json> --execute --max-runs 1 --log <new_launch_log.json>
python egab.py biodiscoveryagent-study-gate --matrix <study_matrix.json> --upstream-root <biodiscoveryagent_checkout> --output <new_study_gate.json>
python egab.py biodiscoveryagent-study-score --study-gate <study_gate.json> --upstream-root <biodiscoveryagent_checkout> --output <new_scoring_report.json>
python egab.py biodiscoveryagent-study-analyze --study-gate <study_gate.json> --upstream-root <biodiscoveryagent_checkout> --output <new_analysis.json>
python egab.py biodiscoveryagent-audit <new_biodiscovery_smoke_root> --upstream-root <biodiscoveryagent_checkout>
python egab.py biodiscoveryagent-uptake <no_brief_root> <free_text_root> <structured_root> <adaptive_root> <irrelevant_root> --prior-protocol assets/biodiscoveryagent/ifng-prior-v1/prior_protocol.json --output <uptake_report.json>
python egab.py biodiscoveryagent-score <new_biodiscovery_smoke_root> --upstream-root <biodiscoveryagent_checkout>
python egab.py biodiscoveryagent-audit <new_biodiscovery_smoke_root> --upstream-root <biodiscoveryagent_checkout>
python egab.py prior-task-cifar10 --source-root <MLAgentBench_checkout> --dataset-root <cifar_root> --output-root <candidate_assets>/mlagentbench-cifar10-v1
python egab.py prior-task-cifar10 --check-only
python egab.py prior-task-yelp --dataset-root <pinned_huggingface_snapshot> --output-root <candidate_assets>/yelp-review-full-hardened-v3 --train-rank-offset 35000 --test-rank-offset 20000
python egab.py prior-task-yelp --check-only
python egab.py prior-yelp-autoresearch --task-workspace <candidate>/agent_workspace --calibration-bundle <candidate>/calibration_bundle --prior-root assets/confirmatory_tasks/yelp-review-full/prior_v1 --output-root <search_root> --repeats 6 --rounds 3 --freeze-only
python egab.py prior-yelp-autoresearch --task-workspace <candidate>/agent_workspace --calibration-bundle <candidate>/calibration_bundle --prior-root assets/confirmatory_tasks/yelp-review-full/prior_v1 --output-root <search_root> --repeats 6 --rounds 3 --resume
python egab.py prior-yelp-autoresearch-score --search-root <search_root> --task-root <candidate>
python egab.py prior-yelp-autoresearch-score --search-root <search_root> --verify-existing
python egab.py prior-task-whoandwhen --source-root <A2P_checkout> --output-root <candidate_assets>/whoandwhen-attribution-v1
python egab.py prior-task-whoandwhen --check-only
python egab.py prior-cohort init --catalog <registration>/task_catalog.json --cohort-id <id> --selection-seed <seed> --output <registration>/task_cohort_spec.json
python egab.py prior-cohort evaluate <registration>/task_cohort_spec.json --output <registration>/task_cohort.json
python egab.py prior-freeze <registration>/confirmatory_spec.json --output <registration>/confirmatory_freeze.json
python egab.py prior-confirmatory --paired-deltas <confirmatory>/paired_deltas.json --practical-effect <delta> --harm-threshold <delta> --output <confirmatory>/confirmatory_analysis.json
python egab.py prior-endpoints --observations <confirmatory>/endpoint_observations.json --run-index <confirmatory>/run_index.json --process-report <confirmatory>/information-efficiency/information_efficiency_by_arm.json --output <confirmatory>/endpoint_analysis.json
python egab.py prior-gate --stage pilot --paired-deltas <pilot>/paired_deltas.json --contract-report <pilot>/pilot_report.json --practical-effect <delta> --harm-threshold <delta> --output <registration>/pilot_gate.json
python egab.py init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors."
python egab.py validate --policy-ir <task_root>/policy_ir.json
python egab.py benchmarks --output-dir artifacts/research-agent-benchmarks
python egab.py benchmark-matrix --benchmark MLAgentBench --task "<task>" --seed 1 --seed 2 --budget "100 rounds" --output-dir artifacts/mlagentbench-matrix --overwrite
python egab.py benchmark-mounts --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json --task-root <task_root> --output-dir artifacts/mlagentbench-mounts --overwrite
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench
python egab.py benchmark-launch --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json --preset mlagentbench --repo-root /path/to/MLAgentBench --output-dir artifacts/mlagentbench-launch --overwrite
python egab.py mlagentbench-trace-audit --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json --output-dir artifacts/mlagentbench-trace-audit --overwrite
python egab.py datasets --output-dir artifacts/dataset-suite
python egab.py traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
python egab.py trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
python egab.py trace-replay --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-replay
python egab.py retrieval-quality <task_root>
python egab.py brief-quality <task_root>
python egab.py pipeline-gate <task_root> --overwrite
python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py protocol <task_root> --benchmark "<benchmark/protocol>" --seeds 1,2,3 --budget "100 rounds"
python egab.py protocol <task_root> --benchmark "<benchmark/protocol>" --seeds 1,2,3 --budget "100 rounds" --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py arm-artifacts <task_root> --overwrite
python egab.py arm-artifacts <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py artifact-contract <task_root>
python egab.py process-metrics <route_summary.json> --output-dir <analysis_dir>/process_metrics
python egab.py endpoint-metrics <valid_runs.csv> --output-dir <analysis_dir>/endpoint_metrics
python egab.py target-lock --valid-run-csv <valid_runs.csv> --output-dir <analysis_dir>/target_lock --score-direction <min|max> --k-rounds <K>
python egab.py target-metrics --valid-run-csv <valid_runs.csv> --output-dir <analysis_dir>/target_metrics --target-lock <analysis_dir>/target_lock/target_lock.json
python egab.py compare <metrics_by_arm.json> --control-arm NO_BRIEF --treatment-arm VERIFIED_POLICY_BRIEF --output-dir <analysis_dir>/comparison
python egab.py outcome-bank-from-runs --root <completed_runs_or_analysis_root> --output <analysis_dir>/route_outcome_memory_bank.json --provenance "completed historical pilot before current ablation" --for-probability-claim
python egab.py effect-probability --memory-bank <analysis_dir>/route_outcome_memory_bank.json --target-probability 0.9 --global-generalization-claim
python egab.py outcome-plan --effect-probability-json <analysis_dir>/effect_probability.json --output-dir <analysis_dir>/outcome_collection_plan --matched-seeds-per-outcome 3 --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF --devices 0,1,2,3 --max-parallel 4 --profile-bucket "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher" --profile-bucket "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower" --profile-bucket "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher"
python egab.py task-catalog --output-dir <analysis_dir>/task_catalog --search-root <benchmark_task_roots> --require-profile
python egab.py task-root-hygiene --task-root <benchmark_task_root> --fail-on-blocked
python egab.py task-root-stage-clean --source-root <benchmark_task_root> --output-root <clean_task_root> --fail-on-blocked
python egab.py task-catalog-apply-repairs --catalog-json <analysis_dir>/task_catalog/task_catalog.json --repair-sheet-csv <filled_repair_sheet.csv> --output-dir <analysis_dir>/task_catalog_repaired --require-ready
python egab.py outcome-binding-candidates --plan-json <analysis_dir>/outcome_collection_plan/outcome_collection_plan.json --output-dir <analysis_dir>/outcome_collection_plan/binding_candidates --catalog-json <analysis_dir>/task_catalog/task_catalog.json
python egab.py outcome-bindings-promote-candidates --candidate-bindings-csv <analysis_dir>/outcome_collection_plan/binding_candidates/candidate_task_bindings.csv --plan-json <analysis_dir>/outcome_collection_plan/outcome_collection_plan.json --output-csv <analysis_dir>/outcome_collection_plan/reviewed_task_bindings.csv --output-json <analysis_dir>/outcome_collection_plan/binding_promotion.json
python egab.py outcome-bindings-validate --plan-json <analysis_dir>/outcome_collection_plan/outcome_collection_plan.json --bindings-csv <analysis_dir>/outcome_collection_plan/outcome_collection_task_bindings.csv
python egab.py outcome-bound-matrix --plan-json <analysis_dir>/outcome_collection_plan/outcome_collection_plan.json --bindings-csv <filled_task_bindings.csv> --output-dir <analysis_dir>/outcome_bound_matrix --budget "50 rounds"
python egab.py outcome-arm-sources --matrix-json <analysis_dir>/outcome_bound_matrix/outcome_bound_benchmark_run_matrix.json --output-dir <analysis_dir>/outcome_arm_sources --overwrite
python egab.py outcome-arm-artifacts --matrix-json <analysis_dir>/outcome_bound_matrix/outcome_bound_benchmark_run_matrix.json --artifact-source-map <analysis_dir>/outcome_arm_sources/artifact_sources.csv --output-dir <analysis_dir>/outcome_arm_artifacts --overwrite
python egab.py outcome-deepscientist-run --task-root <benchmark_task_root> --workspace <run_workspace> --arm VERIFIED_POLICY_BRIEF --seed 1 --device 0 --run-id <run_id> --dry-run --overwrite
python egab.py outcome-bound-launch --matrix-json <analysis_dir>/outcome_bound_matrix/outcome_bound_benchmark_run_matrix.json --command-template 'python egab.py outcome-deepscientist-run --task-root {task_root_sh} --workspace {workspace_sh} --arm {arm_sh} --seed {seed} --device {assigned_device} --budget {budget_sh} --run-id {run_id_sh} --runner codex --model inherit --skill optimize --overwrite' --devices 0,1,2,3 --max-parallel 4 --output-dir <analysis_dir>/outcome_bound_launch --overwrite
python egab.py outcome-readiness --effect-probability-json <analysis_dir>/effect_probability.json --outcome-plan-json <analysis_dir>/outcome_collection_plan/outcome_collection_plan.json --task-catalog-json <analysis_dir>/task_catalog/task_catalog.json --binding-candidates-json <analysis_dir>/outcome_collection_plan/binding_candidates/outcome_binding_candidates.json --binding-validation-json <analysis_dir>/outcome_collection_plan/outcome_task_bindings_validation.json --launch-plan-json <analysis_dir>/outcome_bound_launch/outcome_bound_launch_plan.json --output-dir <analysis_dir>/outcome_readiness
python egab.py diagnose --route-summary <route_trajectory_summary.json> --policy-ir <task_root>/policy_ir.json --output <analysis_dir>/repair_plan.json
python egab.py report --protocol <task_root>/experiment_protocol.json --valid-run-summary <valid_run_summary.json> --process-metrics <process_metrics_by_arm.json> --endpoint-metrics <endpoint_metrics_by_arm.json> --endpoint-comparison <matched_arm_comparison.json> --output-dir <analysis_dir>/report
python egab.py safety
python egab.py self-test
```

Developer shortcuts:

```bash
make doctor
make self-test
make check
make release-check
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
```

Use `make release-check` as the local acceptance gate before sharing or publishing the project. It runs the normal development checks, `wheel-check`, `wheel-install-check`, and release cleanliness review. The focused wheel build check should report `status: ok` and `missing_required_suffixes: []`; the focused wheel install check should report `status: ok` after installing the wheel into a clean virtual environment and running the installed `egab` CLI.

`scripts/public_clone_mirror.sh` is available for public GitHub clone failures only; do not use it for private repositories.

## Legacy Policy-Compiler Experiment Chain

This section documents the compatibility experiment with `NO_BRIEF`,
`FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`. The primary simplified paper
instead uses `NATIVE`, `FREE_TEXT`, and `STRUCTURED_PRIOR` through the
`prior-*` commands above.

1. Run `egab protocol` to freeze matched factors, claim boundaries, and `evidence_pool_control`.
2. Run `egab pipeline-gate --overwrite` to compile the brief, refresh arm artifacts, verify manifests, and score brief quality.
3. If only isolated inputs need refreshing, run `egab arm-artifacts`.
4. For stronger diagnostics, pass the same `--diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY` value to `egab protocol`, `egab pipeline-gate`, and `egab batch-gate`.
5. Run `egab artifact-contract <task_root>` before downstream execution to catch arm exposure errors.
6. Use `arm_artifacts/artifact_hashes.csv` to copy `expected_artifact_hash` values into downstream run summaries.
7. Run `egab process-metrics`, `egab endpoint-metrics`, `egab target-lock`, and `egab target-metrics` separately after valid-run curation.
8. Run `egab compare` for matched-seed comparison.
9. Run `egab diagnose ... --output repair_plan.json` when the verified-policy arm underperforms or route behavior looks weak; use its leak-safe `repair_actions` only for future artifacts or pre-registered reruns.
10. Run `egab report` to generate `experiment_report.json` and `experiment_report.md`, including any protocol-recorded diagnostic arms and diagnostic comparisons.
11. Run `egab outcome-bank-from-runs --for-probability-claim` and `egab effect-probability` only on leakage-safe completed outcomes; current-ablation endpoint outcomes are excluded from future brief compilation and probability claims. Ordinary `egab memory-bank` outputs can feed future policy selection, but `egab effect-probability` excludes them unless the bank has the `outcome-bank-from-runs --for-probability-claim` discovery audit. Direct `egab effect-probability --memory` inputs are excluded from probability claims, and direct `--comparison-json` inputs are not a shortcut: they must keep `source_valid_run_csv` and trace counted `VERIFIED_POLICY_BRIEF` rows to an `egab_run_contract.json` with a passing `mount_audit.selected_agent_brief_candidate` record. `outcome-bank-from-runs` applies the same requirement while discovering matched comparisons, excludes `examples/` and `templates/` fixture paths by default, and reserves `--include-examples` for development checks only. The probability gate deduplicates repeated outcome identities before counting, excludes conflicting duplicates, and reports `gap_to_target.minimum_additional_outcomes_needed` as the optimistic number of new unique positive outcomes still needed after probability and coverage gaps are both considered. Use `--global-generalization-claim` for broad claims; it turns on unseen-task readiness and requires at least three qualified profile buckets and three qualified task roots by default. Run `egab outcome-plan` to convert that gap into profile-balanced collection targets, `outcome_collection_task_bindings.csv`, estimated downstream arm/seed run counts, device-assigned run slots, and `outcome_collection_run_slots.csv` for the next benchmark batch; repeat `--profile-bucket` to name the intended task-profile buckets. Run `egab task-root-hygiene` before exposing a task root to control/no-brief agents; it blocks prior optimization reports, final patches, idea libraries, and agent instructions that reference those artifacts. If a downloaded benchmark root is polluted but otherwise executable, run `egab task-root-stage-clean` and use the staged clean root for binding. Run `egab task-catalog` on benchmark task roots to normalize structured task profiles before binding; it writes `task_profile_schema.json` and `task_profile_repair_sheet.csv` when required profile fields are missing, `task_root` is not a real directory, execution assets are blocked, or hygiene checks fail. Fill `reviewed_value` and set `review_status=approved`, then run `egab task-catalog-apply-repairs` to produce a repaired catalog without editing original benchmark roots. Optionally run `egab outcome-binding-candidates` on a task catalog to create audited candidate bindings; by default, a row needs at least two exact profile-field matches, no profile mismatch, an existing task-root directory, a hygiene-clean executable source, and a non-template/non-example source before it is copied into `candidate_task_bindings.csv`, and candidate rows still do not pass validation. When every row is a complete candidate, `egab outcome-bindings-promote-candidates` can write a `ready` binding CSV plus audit manifest. Otherwise fill the task-binding CSV with reviewed concrete benchmark roots manually; `egab outcome-bindings-validate` also rejects task roots under `templates/` or `examples/`. Then use `egab outcome-bound-matrix` to expand bound outcome slots into benchmark run workspaces, `egab outcome-arm-sources` to build separate EGAB source bundles from task context and local benchmark artifacts, `egab outcome-arm-artifacts` to copy only arm-allowed EGAB files into each workspace, and `egab outcome-bound-launch` to write a runner-specific launch shell with GPU assignment after arm mount contracts are satisfied. Run `egab outcome-readiness` whenever the chain is unclear; when a launch plan is supplied, `ready_for_bound_matrix` requires both binding validation and launch preflight to pass. It can also read launch preflight JSON and report missing arm artifacts as `arm_artifact_mounts`, invalid selected-candidate sidecars as `selected_candidate_mount_audit`, and invalid policy contracts as `policy_contract_mounts`.

Full collaborator path: `docs/quickstart.md`.

## Dataset Suite

Plan public datasets and transfer tasks:

```bash
python egab.py datasets --output-dir artifacts/dataset-suite
```

This writes `dataset_suite.json` and `dataset_suite.md` for planning internal EGAB traces, QASPER, SciTLDR, LitQA2, AutoResearchBench, AutoSDT-5K, and AutoSOTA transfer tasks. It supports project enhancement, regression testing, and downstream evaluation; it is not the paper-writing entry point.

## Research-Agent Benchmark Suite

Plan external research-agent benchmarks and paper-facing arms:

```bash
python egab.py benchmarks --output-dir artifacts/research-agent-benchmarks
```

This writes `research_agent_benchmarks.json` and `research_agent_benchmarks.md` with recommended external benchmark order, minimum arms (`NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`), diagnostic arms (`SEARCH_ONLY`, `IRRELEVANT_BRIEF`), endpoint surfaces, EGAB mechanism metrics, and validity controls. Use it before launching MLAgentBench, MLE-bench, or ScienceAgentBench runs.

## Benchmark Run Matrix

Create matched arm/seed workspaces before launching an external benchmark:

```bash
python egab.py benchmark-matrix \
  --benchmark MLAgentBench \
  --task "<task>" \
  --seed 11 \
  --seed 13 \
  --budget "100 rounds" \
  --model-backend "gpt-5.4" \
  --output-dir artifacts/mlagentbench-matrix \
  --overwrite
```

This writes `benchmark_run_matrix.json`, `benchmark_run_matrix.csv`, `benchmark_run_matrix.md`, and one `run_manifest.json` per arm/seed workspace. The generated matrix records matched factors and arm-specific `must_mount` / `must_not_mount` contracts for clean downstream execution.

## Benchmark Arm Mounts

Copy generated EGAB arm artifacts into per-run mount directories:

```bash
python egab.py benchmark-mounts \
  --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json \
  --task-root <task_root> \
  --output-dir artifacts/mlagentbench-mounts \
  --overwrite
```

This writes `benchmark_run_matrix_with_mounts.json`, `benchmark_arm_mounts.json`, and `benchmark_arm_mounts.md`. `NO_BRIEF` gets an empty mount contract; `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`, `SEARCH_ONLY`, and `IRRELEVANT_BRIEF` receive only the files declared by their `mount_manifest.json`.

## MLAgentBench Patch

Patch or verify a local MLAgentBench checkout before running the launch plan:

```bash
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench --check-only
```

This command makes the MLAgentBench runner reproducibly compatible with EGAB by adding `--egab-mount-dir`, copying mounted arm artifacts into the agent workspace, forcing the first non-empty-arm action to read the primary brief file, making `LangChainAgent` optional, and adapting OpenAI calls to the Codex-compatible `responses` or chat API configuration. It writes only JSON status to stdout and does not print API keys.

## Benchmark Launch Plan

Convert a run matrix into a JSON and shell launch plan:

```bash
python egab.py benchmark-launch \
  --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json \
  --preset mlagentbench \
  --repo-root /path/to/MLAgentBench \
  --python "$(which python)" \
  --devices 0,1,2,3 \
  --max-parallel 4 \
  --agent-type ResearchAgent \
  --agent-max-steps 50 \
  --llm-name gpt-4-0125-preview \
  --fast-llm-name gpt-3.5-turbo \
  --output-dir artifacts/mlagentbench-launch \
  --overwrite
```

The `mlagentbench` preset writes commands of the form `python -u -m MLAgentBench.runner ...` with per-run `--log-dir`, `--work-dir`, optional `--egab-mount-dir`, assigned `--device`, and `mlagentbench_runner.log` paths rooted in each EGAB workspace. Use `--devices 0,1,2,3 --max-parallel 4` for round-robin 4-GPU scheduling; omit `--devices` to keep the legacy single-device serial plan. The MLAgentBench runner must support the EGAB mount patch: copy files from `--egab-mount-dir` into the task workspace and append a brief-read hint to the research problem for non-empty mounted arms. For custom benchmarks, provide `--command-template`; it may use `{benchmark}`, `{task}`, `{seed}`, `{arm}`, `{workspace}`, `{budget}`, `{model_backend}`, `{device}`, `{agent}`, `{run_id}`, `{egab_mount_arg}`, and shell-quoted variants such as `{workspace_sh}` and `{device_sh}`. This writes `benchmark_launch_plan.json`, `benchmark_launch_plan.sh`, and `benchmark_launch_plan.md`; inspect the shell file before execution.

## MLAgentBench Trace Audit

After MLAgentBench runs finish, extract process metrics from the saved traces:

```bash
python egab.py mlagentbench-trace-audit \
  --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json \
  --output-dir artifacts/mlagentbench-trace-audit \
  --overwrite
```

This writes `mlagentbench_trace_audit.json`, `.csv`, and `.md`. It checks whether non-empty EGAB arms read their primary mounted brief as the first action, whether `policy_ir.json` was read, whether `NO_BRIEF` traces reference EGAB artifacts, and how many error-like observations appear. These are process metrics, not endpoint metrics.

## Internal Traces

Extract internal traces:

```bash
python egab.py traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
```

The command scans task directories containing reviewed memo, agent brief, and evidence registry artifacts. It writes `internal_traces.jsonl` and `internal_traces_manifest.json`.

Run the trace quality gate:

```bash
python egab.py trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
```

The quality gate checks reviewed memo presence, agent brief presence, evidence ID retention, and claim-boundary transfer. Outputs include `trace_quality_report.json`, `trace_quality_report.md`, `trace_failure_report.json`, and `trace_failure_report.md`.

Replay the current compiler on extracted traces:

```bash
python egab.py trace-replay \
  --traces-jsonl artifacts/internal-traces/internal_traces.jsonl \
  --output-dir artifacts/trace-replay
```

This writes `replayed_internal_traces.jsonl`, `compiler_replay_report.json`, and `compiler_replay_report.md` without mutating the original trace directories.

## Retrieval, Brief, Pipeline, and Batch Gates

Run retrieval and brief gates:

```bash
python egab.py retrieval-quality <task_root>
python egab.py brief-quality <task_root>
```

`retrieval-quality` checks good rounds, multi-source coverage, implementation coverage, negative/failure evidence, task relevance, and provider-error absence.

`brief-quality` checks policy reference, task objective, route priority, explicit first route item presence, an actionable step plus required primary-route supporting evidence IDs under the first route item, allowed edit surface and forbidden-edit guard under the first route item, budget/resource guard under the first route item, context fit under the first route item, metric/success guard under the first route item, scope guard that tests one reversible mechanism and forbids combining unrelated mechanisms, policy-anchored pivot rule under the first route item, failure-anchored risk control under the first route item, transferable mechanism evidence for the primary route, a first-route text anchor to that mechanism, and policy-anchored claim boundary under the first route item, evidence traceability, and round policy. Mandatory checks include policy reference, evidence traceability, global claim boundary, first route item presence, actionable route step under the first route item, route evidence link, route mechanism transfer, route mechanism anchor, route claim boundary, route scope guard, route context fit when benchmark or task regime are declared, route edit-surface link when allowed edits are declared, route forbidden-surface guard when forbidden edits are declared, route budget guard when budget/resource limits are declared, route metric guard when metric/success rules are declared, route pivot rule when policy pivot rules are declared, and route risk control when known failure modes are declared. The output includes `first_route_contract_complete` and `first_route_contract` with first-route-local checks, required evidence IDs, required mechanisms, mechanism anchor terms, required pivot rules, required claim boundaries, cited evidence IDs, and missing checks for reviewer-facing auditability.

`verify` / `validate --policy-ir` also enforce the policy-side mechanism contract. Each non-abstaining `route_clusters[]` entry must declare `mechanisms`, `mechanism_evidence`, and at least one non-`task_specific_mechanism` transferable mechanism. Keyword-only or task-specific-only route clusters fail before arm artifacts are accepted.

## Post-Run Diagnosis and Repair Actions

Build a leak-safe repair plan after downstream runs complete:

```bash
python egab.py diagnose \
  --policy-ir <task_root>/policy_ir.json \
  --rejected-sources <task_root>/rejected_sources.json \
  --pipeline-gate-report <task_root>/pipeline_gate_report.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <analysis_dir>/valid_run_summary.json \
  --local-feedback <analysis_dir>/local_feedback.json \
  --output <analysis_dir>/repair_plan.json
```

The output includes `failures` and deterministic `repair_actions`. Each action includes a `repair_spec` with the target system stage, artifact targets, validation gates, next-run signals, a task-profile/generalization guard, a leakage boundary, and a pre-rerun requirement. Candidate-brief generation carries leak-safe `repair_spec` entries into the future-only repair section, and candidate selection rejects future-only repair actions that lack repair-spec coverage, required fields, or validation gates. When `selected_agent_brief_candidate.json` is present, `arm-artifacts` records that audit in the `VERIFIED_POLICY_BRIEF` mount manifest and fails before overwrite if future repair specs are incomplete. Passing `--pipeline-gate-report` lets the repair loop consume pre-run gate failures such as missing `first_route_item_present`, `actionable_route_step`, `route_evidence_link`, `route_claim_boundary`, `route_context_fit`, `route_scope_guard`, `route_edit_surface_link`, `route_forbidden_surface_guard`, `route_budget_guard`, `route_metric_guard`, `route_pivot_rule`, or `route_risk_control`. Repair actions are explicitly bounded to future EGAB artifacts or pre-registered reruns; they must not be used to recompile treatment artifacts for runs that already contributed to the current ablation.

Run the full single-task gate:

```bash
python egab.py pipeline-gate <task_root> --overwrite
python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

This runs retrieval quality, `compile_reviewed_memo_to_brief.py`, arm-artifact generation, policy verification, and brief quality. With `--diagnostic-arms`, it also generates and verifies diagnostic-only arm artifacts and adds a Diagnostic Arm Audit section. It writes `pipeline_gate_report.json` and `pipeline_gate_report.md`; the Markdown report includes a First Route Contract Audit section with contract completion status, first-route source, required evidence IDs, required pivot rules, required claim boundaries, cited evidence IDs, and missing first-route-local checks.

Run a batch gate:

```bash
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py batch-gate --print-config-example
python egab.py batch-gate --init-repair-templates configs/my_repair_templates.json
python egab.py batch-gate --validate-repair-templates configs/my_repair_templates.json
python egab.py batch-gate <tasks_root> --min-repair-template-coverage 1.0
```

`batch-gate` discovers task roots, runs `pipeline-gate`, writes JSON/Markdown/JSONL/CSV reports, and creates `repair_plan.md`. With `--diagnostic-arms`, it forwards the same diagnostic-arm request to every task and summarizes diagnostic-arm verification in JSON, CSV, and Markdown. Rows include priority, repair cost, failed-step score, missing checks, repair action, and first-route contract summary fields (`first_route_contract_source`, `first_route_contract_complete`, required evidence IDs, and missing first-route checks). Repair template schema details are in `docs/repair-template-schema.md`.

## Minimal Example

Run the bundled synthetic example:

```bash
cd examples/minimal
python ../../egab.py validate \
  --policy-ir task/policy_ir.json \
  --route-summary expected/route_trajectory_summary.json \
  --valid-run-summary expected/valid_run_summary.json \
  --valid-run-csv expected/main_valid_runs.csv \
  --failure-diagnosis expected/failure_diagnosis.json
```

Full example details: `examples/minimal/README.md`.

## Legacy DeepScientist Literature Bootstrap

This section is compatibility documentation for explicitly requested legacy
reproduction or artifact inspection. Do not use these commands to start a new
experiment; new experimental execution uses an autoresearch harness.

Start a new literature quest:

```bash
scripts/start_deepscientist_literature_quest.py \
  --quest-root <quest_root> \
  --objective "<one-sentence task objective>" \
  --decision "<decision this literature build should support>" \
  --profile auto \
  --register
```

Run the default briefing pipeline:

```bash
scripts/run_default_briefing_pipeline.py <task_root> \
  --project-root <project_root> \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

The default pipeline reads project context, generates retrieval questions, runs multi-source retrieval, repairs low-quality queries, collects non-paper sources, drafts evidence cards, and records `pipeline_status.json`. It generates final `agent_brief.md` only when `literature_status.md` is marked reviewed or when `--allow-unreviewed-brief` is explicit.

## Manual Literature Bootstrap

Typical manual sequence:

1. Define the one-sentence task objective and research decision.
2. Run `scripts/init_task_bootstrap.sh <task_slug>`.
3. Run `scripts/extract_project_context.py <task_root> --project-root <project_root> --overwrite`.
4. Run `scripts/compile_project_context_to_storm.py <task_root> --overwrite`.
5. Run `scripts/compile_storm_to_search_plan.py <task_root> --overwrite`.
6. If MCP sources are configured, run `scripts/generate_mcp_source_plan.py <task_root> --overwrite`.
7. If a Zotero/Beaver local library is available, run `scripts/generate_beaver_query_plan.py <task_root> --overwrite`.
8. Run `scripts/run_search_plan.py <task_root> --provider full --repair-low-quality --overwrite-log`.
9. Run `scripts/collect_nonpaper_sources.py <task_root> --overwrite`.
10. Run `scripts/draft_evidence_cards_from_retrieval.py <task_root> --overwrite`.
11. If retained papers have local full text, run `scripts/bootstrap_retained_paper.sh` or `scripts/run_mineru_parse.sh`.
12. Have a human or proxy model revise `memo_for_review.md` into `reviewed_memo_v2.md`.
13. Run `scripts/compile_reviewed_memo_to_brief.py <task_root> --overwrite`.
14. If legacy DeepScientist routing is required, run `scripts/compile_agent_context.py <task_root> --allow-unreviewed --overwrite` only with explicit approval.
15. Run `scripts/update_literature_status.py <task_root> --review-status reviewed --agent-context-status ready --agent-context-freshness fresh`.
16. If multi-hop evidence is needed, run `scripts/generate_gear_retrieval_plan.py <task_root> --overwrite`.
17. If figure handoff is needed, run `scripts/generate_papervizagent_handoff.py <task_root> --figure-id fig1 --task-type diagram --overwrite`.
18. If DeepScientist quest handoff is needed, run `scripts/export_deepscientist_bundle.py <task_root> --quest-root <quest_root> --register --overwrite`.

## Reading Order

If you are only reading the repository, start with:

- `README.md`
- `INSTALL.md`
- `SKILL.md`
- `docs/quickstart.md`
- `docs/collaborator-handoff.md`
- `references/internal-routing.md`
- `references/workflow.md`
