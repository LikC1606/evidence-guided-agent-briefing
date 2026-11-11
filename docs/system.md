# EGAB 系统说明

系统实现记录始于2026-10-24；实验状态更新至2026-11-11。

EGAB（Evidence-Guided Agent Briefing）是配合已有主 Agent 的独立协作 Agent。它使用公开观察、资料工具和受支持的经验回答问题；主 Agent 负责规划、环境动作和最终提交。

[十代理共同设计](../paper/collaborative-frontier-20261111.md)将后续研究落到证据支持强度编译和宿主静默修复的行为实证，并保留两个数据待准入的备选。[有限原型、公开回执与交叉复议](../artifacts/collaborative-frontier-20261111/README.md)存于研究归档；本轮修复了原型的作用域误判，当前生产session、工具与回复协议未接入这些候选，也没有新的任务验收成绩。

[第二轮创新审计](../paper/novelty-discovery-ten-r2-20261111.md)区分模型提案、宿主执行、检索暴露和任务效果。记忆更新竞争与SQL测量问题仍是待测研究方向，当前接口没有加入相应准入器或学习器；[公开输入及CPU复算](../artifacts/novelty-ten-r2-20261111/README.md)提供检查入口。

ALFWorld的[受控位置实验与14B复现](../paper/results/notice-position-replication-14b-20261111.md)已完成：同控制器下前置相对尾置分别提高63.89、55.56个百分点，但两模型前置相对无说明均p=1。14B前置仍有5/36集零环境动作；这些结果没有验证当前通用协作接口的净收益或安全性，也不作为数据库修复的验收。各冻结设置分别报告。

当前工作树增加动作前可选建议 `brief()`，检索使用原始结构化字段，helper 可见本题已知属性、执行尝试和剩余预算。数据库新冻结默认 protocol 11，不给 actor 添加 ASK_EGAB 入口提示。较早完整v11测试使用原7B actor、14B helper、brief模式，baseline复用历史结果；baseline、无经验EGAB、保留经验EGAB各40题答对4/1/2题。后续32B helper的scope-repair完整冻结为9/40，对照复用baseline为4/40，见[公开账本](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/c-only-final-public-ledger.md)。它早于后续逐题修改，当前源码尚无新的完整40题验收。各轮配置、成本与适用范围见[实验索引](../experiments/README.md)。开发通过 `freeze --baseline-from` 复用配置匹配的 baseline，来源和历史成本单独标记。

指定开发题q10曾在原7B actor及14B helper配置下取得原生通过，详见[单题记录](../artifacts/research-records/clbench-database-20261022/q10-until-pass-20261024/review.md)。后续完整运行使用本轮实际历史，q10在B/C均失败，单题成功尚未稳定复现；完整成绩及输入分叉见[本轮记录](../artifacts/research-records/clbench-database-20261022/pilot-v11-14b-20261024/review.md)。

后续[q27单条建议修复](../artifacts/research-records/clbench-database-20261022/q27-single-command-20261024/review.md)原生通过，3 QUERY后提交1.11、reward=0.8；上轮为5 QUERY、reward=0.6667，总token从31,843降至26,581。数据库Adapter拒绝单个明确命令块中的多语句，helper在原预算内合成CTE，actor补ROUND后执行。最终864项回归、32子测试通过，旧q8的11个公开前缀仍静默；没有新完整40题结果。helper仍有错误能力描述，feed角色也缺全面独立核验；这些局部结果不证明一般建议质量或经验净收益。

后续[q27 public-evidence query guard 与 semantic assistance](../artifacts/research-records/clbench-database-20261022/q27-query-guard-20261024/review.md)针对actor把正确表名改错的轨迹启用显式guard干预。最终 attempt-05原生通过，2 QUERY、4 actor、1 helper，reward=0.8667、10,848 token；未重跑baseline。guard保留合法PRAGMA，基于完整目录拒绝不存在表名并把纠正反馈交给actor。前四次相同方向的开发尝试均未通过，已保留；本结果不代表默认实验臂或整体40题获益，表的feed业务身份仍待独立确认。当前完整baseline/B/C为4/2/1。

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

`brief(candidate=None, context=None, max_model_calls=None)` 供主循环在正常生成动作前拉取可选建议。无新信息或资源不足时返回 None，宿主不注入消息；同一观察与候选动作已通过 brief/chat 讨论时，不重复调用。数据库 adapter 需要新的相关正向证据：实际SQL对象属性、明确任务对象或已有具体属性调查前提；普通错误、空结果和重复尝试本身不足以触发。实际成功统计的具体任务矛盾、明确建议的成功后续回执仍可讨论。自动历史正文及回读限于目标与依赖，只将实际展示的历史标为已讨论；显式chat仍可讨论错误和其他检索资料。通用 adapter 只判断新增公开观察或历史信息。`queries_remaining=0` 或 `actor_calls_remaining=0` 时静默，chat 仍可讨论已有结论。brief 与 chat 共用推理实现、请求数、调用数和任务截止时间；失败成本保留在 report/events。start、observe、close 均不调用模型。

数据库会话还可接续一个内部调查目标：合法交付的建议含唯一、明确的 JSON/代码观察命令，或以 Suggested query、Exact command、Execute 等标记引出的分号结尾命令时，后续同阶段的实际回执与该命令严格匹配，下一次 brief 可继续解释结果。匹配保留字面值、LIMIT/OFFSET；普通成功查询不会因此全部触发咨询。一次真实咨询消费旧目标，新建议可替换它，cancel/close 清除它。泛泛建议或多个备选命令仍可正常交付，只是不自动追踪；不要求主 Agent 回传请求编号。匹配不证明采纳、语义正确或调查已经解决，observe 仍为零模型。

数据库Adapter在回复工具交付前检查明确命令块是否包含多条SQL；拒绝与修正使用原步骤和调用预算，不依赖可选宿主校验器。命令抽取与调查跟踪共用实现，识别代码、精确QUERY JSON、标注普通文本及换行/注释，忽略字符串和注释中的分号。分别标注的备选或步骤仍可交付；Follow this with / Then compute等明确后续命令会使多步说明不再被误认成唯一目标。通用环境不套用SQLite规则，检查也不认证SQL语法、业务语义或能力描述正确。

属性调查可由本轮尚未讨论的结构或目录前提触发，即使其后还有成功的普通统计查询。brief/chat 共用现有观察游标；讨论过的前提不会因为新的普通成功查询再次触发。相同字段的属性决策先合并来源，优先保留有新来源的未知项，再截取至三条，避免重复历史结构挤掉新问题。

完整属性表结构也可触发值级调查：字段已知时检查实际键值及数据集身份，不再请求同一结构；这一路不要求前条建议含唯一命令。若接续的实际结果已给出完整结构，咨询明确使用新结构解释旧错误，转向尚未观察的值和总体。计数排名任务保留分组、被计数实体和最多/最少方向，返回类型为标签。成功的COUNT/GROUP BY/ORDER BY可在咨询预算允许时提示核对总体、数据集身份及重复计数；提示不否决查询或答案，也不认证语义正确。

属性行计数单独形成总体调查。候选可来自目录或已观察结构，被计数短语中须明确包含属性；条件中提到属性不会改变产品粒度。本题的代表记录、限定计数和整表COUNT(*)保留来源定位，结果别名受支持，零限定计数不证明整个表为空。下一目标随实际观察推进，不依赖actor原样执行旧建议。比较feed时，题目/表名词汇、旧版名称标记与共有词项仅用于选择调查候选；复用已测操作数，建议由SQL计算所需比较和取整，避免把类别属性子集当成全部属性行。表的业务身份始终需要公开证据，不由候选排序认证。

数据库检索内部使用 `RetrievalIntent`，分别清理 task/question 的原始说明，candidate 和近期观察仅提取字段值，不把 JSON 键、转义换行或截断包装作为语义。当前已观察到的相同属性在选择前排除，计入 relevance 省略；保留不同结构、类型和环境修订。adapter 的 `prepare_turn` 统一准备原题、实际咨询目标、显式要求、预算和进度索引，并完整呈现到 `request`；通用 session 直接使用该文本，不再解读数据库 gap 种类或补写缺列/schema 规则。Generic 使用自己的呈现，保留原始 JSON 和任务。

候选、近期执行和待调查命令中的明确表名优先获得相关结构位置，再补其他角色和替代表。此排序帮助检查当前对象，不确认其业务身份。任务摘要保留被计数实体的原文片段；“lines of product attribute data”按外层行数计数，不取 of 后的修饰实体，并明确传递 median 等统计量。清单只是部分词法提取，原题的层级、平局和边界等条件仍然有效。简单 AVG 与 median 不符时可提示讨论，不构成 SQL 否决。

数据库候选矛盾、重复候选、最新错误/空结果/重复查询优先于历史信息；历史主动提示须与原题或候选的完整表名精确关联，一次选择一个对象。仅因近期成功查询访问同名表，或原题匹配历史类别标签，不触发咨询：这些关联不证明任务缺口，也不确定总体或新旧 feed。相关历史结构和标签仍可在后续明确缺口或显式 chat 中使用。实际 request 先放原题和主 Agent 问题，再把具体错误列作已知障碍，要求推进原题的一次决策；候选、要求、预算和进度也由 adapter 呈现。原题只出现一次，brief/chat 的 job 和请求历史均记录原始问题，渲染文本仅用于本次模型输入。建议给出精确公开命令及其信息目的，或说明具体证据不足；最新错误不自动成为必须修复的查询，完整结构已排除的标识符无需重查。矛盾候选在 JSON 前标注替换，gap 索引仅含原因和来源。

当前原始 action/observation 与历史 Q 正文各展示一次，M 保留索引；进度仅列来源、属性种类、表/列、outcome 和重复关系，不再复制 schema、SQL 或结果。原始来源若已退出可见历史，必须先回读才可引用；索引不扩大引用范围。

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

会话内部同时准备正文可见范围与 helper 工具：默认 read_public_evidence 的 evidence_id 选项只包含被省略或文本截断的来源，空集合时省略该工具。新资料结果被截断后，下一决策同步更新工具集合和选项。完整可见但 stale、schema.complete=False 的来源仍可引用，无需回读；当前确认仍需主 Agent 的新执行。宿主直接使用 session.tools 的读取能力和自定义同名工具合同保留。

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

数据库 helper 的领域输入由同一 adapter 整理：原题共同动作说明和开题旧查询计数从词法清单排除，公开数据库描述单独保留一次，避免丢失“各数据集各有一组表”等语义；背景中的所有类别不会都变成本题数据集条件。原题、任务条件、咨询目标和进度定位在 request 中呈现。session 随后展示当前回执和历史资料，stale/不完整属性保留原限制。结构化检索中的缺失字段/表错误须匹配完整标识符，当前完整目录可排除已覆盖的历史子集。输入清单不启用 SQL/答案否决，也不推断字段实际含义；通用 adapter 保留原任务文本。

类别发现每次最多保存一份部分画像：最多八个标签、标签总长 256 字符，单独保留 NULL 观察及已观察/保留/遗漏标签数，始终 complete=False。单标签加 NULL 可表示两种观察状态，不能解释为业务编码。带过滤、连接、排名或空结果的查询不产生此画像。后题可组合当前结构与同字段画像，区分“字段已知、编码未知”和“已有受限值观察”；新结构不会刷新迁移前的编码或单位。完整结构缺少字面 brand 字段且目录有属性表时，可提示探索该表示，而不推断品牌缺失、数据集映射或连接覆盖率。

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

`egab collaborate` 逐行处理 start、observe、brief、chat、cancel、close，兼容旧 ask。close 只关闭当前任务，进程可再次 start 并复用受支持经验；EOF 退出并关闭未关闭会话。可选 --out 保存 events.jsonl 与 report.json；多任务报告带 sessions 列表。字段见 [CLI 参考](cli-reference.md)。

## 研究边界

数据库新冻结默认 protocol 11、`--assistance-mode brief`，在正常 actor 生成前拉取可选建议；所有臂使用原系统提示，静默不注入消息。ALFWorld 使用 collaboration_interface_revision=4 显式聊天：可选工具说明放在原生续写点之前，并恢复每集各至多一次的 stagnation 与低预算 check-in。原环境、执行和原生评分归主宿主，全部额外成本计入。旧冻结与负面结果不改写，交付通过不等于任务净收益。

EGAB 本体接受独立模型注入。数据库 benchmark 也可在冻结时用 `--helper-model-path/--helper-model-name` 指定独立 helper，保持主 Agent 的模型、提示与执行路径；默认仍用单 worker。独立 helper 的配置和权重哈希单独冻结，运行复用既有离线 worker，并将两模型实际调用合并为全局有序账本，用于咨询编号、题级和整臂成本。符合原 actor 合同的历史 baseline 仍可直接复用。

数据库 `freeze --entry-control` 增加无帮助控制臂，在 brief 模式下完全静默且不创建 EGAB/session。`--assistance-mode chat` 保留 v9 三臂及 v10 四臂：控制与 B/C 使用相同 ACTOR_INSTRUCTIONS + CHAT_ACTIONS，ASK 消耗 actor 调用但仅返回 no_information。该控制不调用 helper、经验或资料工具；原 QUERY/ANSWER 执行和评分路径不变。

分析保留原 C-vs-A/B 逐题对照，并增加 control_vs_baseline、B_vs_control、C_vs_control 的原生分数和完整调用/token/生成耗时差值。control-vs-baseline 衡量加入求助入口及空帮助路径的整体影响，B/C-vs-control 衡量真实协作相对空帮助的影响；它们不单独证明建议语义或主 Agent 采用。真实四臂已完成：B/C 与空帮助 reward 相同，token 分别多 5.62%/6.92%，没有观察到额外收益。

本轮修复历史结构进度定位、缺列诊断多余的表角色推断及数据库 request 遗漏 SQLite 环境三个输入问题；独立 helper 接入后相关回归为 710 项及 32 个子测试通过，全仓仍有历史失败。7B/14B 两例同输入诊断已完成：7B 仍重复查结构或混淆字段，14B 只给泛泛找表/字段建议且不引用来源，均未通过建议质量检查。保留全部证据的 14B 精简视图仍编造 brand 或混淆数值标记与文本标签，未并入运行时；此前两项表达试验也已撤回。本轮共 10 次 helper、56,638 token，另计 4 次启动、164 token；没有 actor、SQL、评分或 baseline，也没有新任务收益，详见[最新报告](../artifacts/research-records/clbench-database-20261022/source-bound-advice-20261024/review.md)。[此前完整/精简对照](../../egab-core-research-20261016/clbench-database-20261022/adapter-view-evidence-load-20261024/run/review.md)与[原题决策回放](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-task-decision-fragments-20261023/review.md)的负面结果继续保留。回放使用新预算重建公开状态，不是旧会话精确续跑；复用 baseline 的冻结副本、来源和历史成本独立记录，run 不创建其会话或推理。

v9b 冻结前通过594项相关测试及32个子测试、Python3.10干净安装25/25及wheel构建152项必需文件检查；18项冻结源码hash与当时工作树一致。这些历史检查不代表本轮工作树验证。真实模型公开合成预检r5早于末次长T投影修复，为9/9合法交付且含预期引用，但两个预期资料工具仅一个实际执行，计算场景未执行calculate，不能据此主张末次修复后的真实模型行为、语义正确或任务收益。pilot-v9在冻结和合成预检后发现长T来源问题，未进入真实benchmark推理；修复后的全新pilot-v9b通过原生120题合成预检，再从头完成真实三臂120题，未拼接旧A。

历史数据库v9b三臂答对4/40、3/40、3/40，平均reward为0.046665 / 0.0416675 / 0.0416675，总token为534,170 / 805,538 / 897,415。B/C相对A均丢失1题、没有救回题，成本为1.51/1.68倍；C与B逐题成功相同、成本多11.41%，尚无经验净收益。B的7/12次咨询形成合法新交付，其余5次request_limit；C的5/7次形成合法新交付，其余2次delivery_limit。C的4条合法回复包含9次历史引用并展开10次历史正文交付；B/C均无协议错误或缺必需字段错误，schema错误1/2次均为sources超量。这些计数证明结构交付，不能证明建议正确或主Agent采用。该开发序列已反复使用，不支持泛化或显著性结论。

历史v8b为4/3/4题，C的11次回复均不可用、历史经验未交付；其冻结和成绩保留。此前ALFWorld开发测试两组均为9/12。具体结果见[研究状态](RESEARCH_STATUS.md)、[数据库实验](database-experience-benchmark.md)和[ALFWorld协作测试](alfworld-collaboration-benchmark.md)。旧研究和宿主兼容入口见[仓库地图](repository-map.md)。
