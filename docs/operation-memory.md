# 操作经验组件

这是 [EGAB 协作 Agent](system.md)的可选经验组件。`egab collaborate --memory-bank PATH` 自动完成来源审计、运行时选择和交付；没有经验库也能为主 Agent 提供帮助。经验审核元数据、当前反馈交付和模型决策复查是不同机制；本组件不调用模型复查器。

`egab operation-memory` 将保存的执行记录整理为可检查、可选择的操作经验。
合成演示不调用模型，不证明任务性能提升。另已完成 [AppWorld 首批真实来源准备](../history/docs/appworld-readiness-20261016.md)，
包含两条手写操作轨迹和一条绑定候选；另有[两条真实模型无记忆基线](../history/docs/appworld-baseline-20261016.md)和
[AppWorld 五臂开发结果](../history/docs/appworld-study-20261016.md)，仍无明确的经验额外收益。原冻结 FIRE runner 保持不变。

## 内容与来源

经验草稿引用源轨迹中的实际动作和观察，构建时绑定源文件内容；`audit` 可重新检查这些绑定。
“实际执行过什么”与“推测应该怎样修复”分别记录，成功标签和事后解释不能将假设升级为已执行操作。
来源绑定验证记录对应关系，不证明解释正确或经验可以迁移。

宿主在选择前提供当前阶段、工具、显式剩余动作数和可观察状态，不从 prompt 猜测预算。
条件采用真、假、未知三种值；默认仅真值允许注入，
缺失状态不解释为假。未知或不适用时不新增经验，空选择保持原 prompt。该回退不删除经验库中的条目。
`--no-condition-gate` 用于显式对照，不提供新的适用性证据。
同任务或同任务组的来源不能用于目标任务；任务组和环境版本的正确划分由宿主负责。

同一份来源可按 `raw` 绑定的原始轨迹片段、`workflow` 工作流或 `rule` 规则呈现，便于比较原始材料与提炼内容。
三种呈现都保留同一组前置条件和完成检查；`raw` 不代表完整源轨迹。
新增 `compact` 呈现保留 `rule` 的指令和检查，把所有步骤中键、值均相同的参数绑定移到公共行；
有差异或缺失的绑定留在各自步骤。多步工具完全相同时，可通过 `Tool for all steps:` 共享工具标签，
仅在完整候选文本严格更短时采用；单步、混合工具及等长情况保留逐步工具。
`compact` 对条件和参数对象使用无空白 JSON，并省略无上限的空动作预算；有值的预算、条件内容、所有绑定和退出检查均保留。
检索评分仍使用原 `rule` 文本，来源内容与哈希不变。
字符预算不足时跳过，避免截去前置条件或完成检查。比较应记录实际输入、调用、工具动作与提炼成本，
不能把格式更完整当成方法有效。

检索始终使用整个经验库的 `rule` 文本，BM25 文档长度、文档频率与查询词 IDF 各计算一次。
`OperationRuntime` 只缓存最近一组 `(bank_sha256, query)` 的数字分数；查询或已验证经验库变化时重新评分。
每轮仍先完整验证经验库和输入，再用当前条目检查阶段、工具、条件与预算，重新生成呈现及决策记录。
不缓存旧选择、可变条目或不同查询的历史结果；独立 `select_operation()` 保持无缓存接口。
这减少本地重复评分，不改变来源内容、评分公式、排序规则或提示文本，也不代表模型调用成本减少。

运行时还复用最近一组已验证经验库与呈现格式对应的完整文本，只保存不可变字符串 tuple。
经验库或格式变化时替换该组缓存；`workflow` 额外核对每步参数的插入顺序，因为 bank 哈希忽略字典顺序，
而该格式保留参数原顺序。查询变化继续重新评分，文本按经验库条目顺序与当前分数绑定后排序。
所有输入及来源完整性仍先验证，当前条件、阶段、工具、剩余动作和字符预算逐轮重检；
返回的决策、`rendered_chars`、完整提示及哈希与无缓存接口保持一致。
缓存不保存完整宿主请求，也不按调用次数增长；额外文本空间取决于当前经验库在最近一种格式下的总长度，
`raw` 较长时也会占用更多内存。这项改动减少本地渲染，不减少交付给模型的经验内容或 token。

## 离线用法

以下输出路径须尚不存在；示例输入都是合成记录。

```bash
egab operation-memory build --sources examples/operation-memory --drafts examples/operation-memory/drafts.json --out /tmp/egab-operation-bank.json
egab operation-memory audit --sources examples/operation-memory --bank /tmp/egab-operation-bank.json
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format rule
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format workflow
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format raw --max-chars 4096
egab operation-memory select --bank /tmp/egab-operation-bank.json --state examples/operation-memory/state.json --query "Find all records" --format compact
egab operation-memory demo --out /tmp/egab-operation-demo
```

`demo` 在新目录中生成本地演示产物，供检查来源审计、条件回退和呈现差异。
示例文件为 [trace.json](../examples/operation-memory/trace.json)、[drafts.json](../examples/operation-memory/drafts.json)
及 [state.json](../examples/operation-memory/state.json)。

## 接入与记录

[FIRE 适配器](../scripts/fire_operation_adapter.py)提供可选接入点，宿主负责提供真实状态与执行记录。
选择结果与实际送入 agent 的内容分别记录，不能从检索日志推断经验已经出现在 prompt。

宿主接入示例；`core`、`delegate`、`claim`、`bank` 和 `search_callback` 由现有宿主提供：

```python
from scripts.operation_memory import OperationRuntime
from scripts.fire_operation_adapter import ObservedOperationModel, bind_core

runtime = OperationRuntime(
    bank,
    task_id="unseen-task",
    task_group_id="unseen-fact-group",
    environment_id="fire-protocol-v1",
    query=claim,
    split="development",
)
model = ObservedOperationModel(
    delegate,
    runtime,
    core.utils.extract_json_from_output,
    host_state=host_state,
)
bound = bind_core(core, model, search_callback)
# The host's original argument list must use this wrapped model.
result = bound.verify_atomic_claim(*verify_args, **verify_kwargs)
```

`host_state` 由宿主提供真实可见的状态；`verify_args`、`verify_kwargs` 使用原调用参数，
其中模型参数替换为上面构建的 `model`，其他工具权限和预算保持原值。解析函数使用宿主的原 parser，
不重新猜测模型回复协议。示例沿用既有 FIRE runner 的解析函数；其他宿主传入自己的解析函数。
`environment_id` 应包含实际工具/API 版本，三份合成样例中的标识仅供演示。

`OperationRuntime(..., delivery="feedback")` 可在宿主报告交互错误后暂停追加经验，
默认 `delivery="continuous"` 保持既有行为。宿主通过实际 `action()` 的
`checks={"interaction_ready": False}` 标记待修复，明确为 `True` 后才恢复；
缺失或 `None` 不解除暂停，实际工具异常也会暂停。这里的 ready 只表示交互恢复，不表示任务成功。
模型回复中的自报、未执行或不匹配的动作不能解除暂停。
每次准备仍检查当前条件、阶段、工具与预算，暂停时保持原 prompt，
并在 `selection.delivery` 记录状态及触发暂停的执行事件 ID。
宿主应传入不含上轮额外经验的原始 prompt，让 runtime 管理每次追加；聊天历史中已存在的内容不会被追溯删除。
[ScienceWorld 接入](scienceworld-operation-memory.md)结合当前公开解析反馈、设备约束、导航重复和宿主就绪判断驱动这一策略。

`runtime.events` 保存内存中的使用记录；需要持久化时通过构造参数 `sink` 提供事件写入函数。
运行时仅为每次请求保留最终 prompt 哈希；完整 prompt 仍由 `prepare()` 返回给宿主并交由 delegate/transport 记录，
避免在长轨迹中再缓存每一轮的完整历史。所有渲染结束后才计算哈希，`submit()` 使用同一个请求哈希。
写入失败保留在 `runtime.sink_errors` 和对应事件的 `sink_error_type`，不会替换模型或工具的异常；
宿主应检查这些错误后再宣称日志完整。完整请求由 delegate/transport 记录，此处通过 prompt 哈希关联。
`runtime.source_trace(trace_id)` 仅导出宿主实际执行的动作，并保留显式 `split`；默认 `unspecified`，
确认集和未声明分区的导出均不能通过开发经验构建检查。不要用这个组件给已有整包结果分摊单条信用。

使用记录区分四个阶段：

- `selected`：选择器选中了经验。
- `delivered`：内容已写入请求并交给 delegate，记录为 `delegate_input`；不保证 provider 实际收到。
- `proposed`：记录回复和解析结果；只有 `proposed_action` 非空时才存在有效动作提议，尚未证明执行。
- `executed`：宿主记录了实际动作及返回观察。

没有选中经验时记录 `fallback`；没有有效动作和模型异常时 `proposed_action` 为 null，不能计作有效提议。

proposal 与实际动作匹配仅证明动作对应，不自动证明遵循了经验；该判断保留为未知，需宿主检查。
这些记录为区分未呈现、未遵循和执行后未奏效提供线索；任务成功仍不等于单条经验造成成功。
后续先比较未见任务的正确完成与实际成本，再诊断参数、规划、检查和纠错，收益不必限定为新增搜索证据。
原始轨迹、简单工作流和强提醒应作为对照，目标答案及确认集反馈不用于选择或更新。

既有负结果与保留数据的边界见[研究状态](RESEARCH_STATUS.md)；本组件不改变这些结论。
本轮增加固定官方 commit 的真实 FIRE 源码协议回归，版本和文件哈希见
[provenance](../tests/fixtures/fire-cd7cb4a/provenance.json)。测试从 `EGAB_FIRE_SOURCE_ROOT` 指定的位置读取源码，
未提供外部源码时明确跳过；encoder/search 使用依赖替身。
它检查上游接口约定，不构成真实模型和搜索环境的完整复现，也没有建立任务收益。
后续 [AppWorld 运行准备](../history/docs/appworld-readiness-20261016.md)已完成隔离安装、来源采集和独立终态评分；
[原生 episode](appworld-episode.md)另完成真实模型无记忆基线，未注入本组件的历史经验。
[AppWorld 五臂比较](appworld-study.md)在真实文档条件成立后提供一次经验交付机会。
ALFWorld 的独立[决策复查实验](alfworld-review-pilot.md)使用外置环境，没有接入本组件。

[操作经验比较工具](operation-study.md)在同一源库和预选经验上冻结五臂对照，
记录每次 delegate 输入、usage 与评分结果。它补充比较接口，不把交付日志或合成 demo 当成性能证据。
