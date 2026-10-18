# 操作经验比较

`egab operation-study` 冻结经验与比较条件，接入外部宿主，并输出任务结果和实际成本。
当前的合成 demo 只验证工程流程；没有新的真实任务收益、通用 agent 改进或完整论文复现结论。

## 比较契约

五臂为 `NO_MEMORY`、`STRONG_REMINDER`、`RAW_BOUND_EVENTS`、`WORKFLOW`、`RULE`。
源库和人工预选 item 在运行前冻结；后三臂使用同一 item ID、内容哈希、来源及适用条件。
这里比较的是人工选定内容的呈现方式，不能作为自动选择器的成绩。
若任一格式超过声明的预算，`freeze` 明确失败，不换成另一条经验或截去条件。
`raw` 是绑定的源事件片段，并保留相同的前置条件和完成检查，不代表完整历史轨迹。
提醒和三种经验呈现均只在原生 `decision` 阶段交付；`forced` 阶段各臂都使用空 brief。
三种经验呈现保留相同的条件、工具及环境 gate，条件未知或不满足时回退。

来源与目标按任务及任务组隔离；任务组划分由宿主负责，同一事实的改写不能跨组。
目标标签仅供评分侧使用，不进入模型、选择器或运行时状态。确认集结果不回流更新。
冻结与 `audit` 检查输入身份和来源对应关系，不验证经验解释、条件判断或标签本身的正确性。

各臂使用相同的工具权限、原生预算、停止规则和解析器，并设置相同的实际调用上限。
每个 episode 重新调用工厂创建宿主、模型和搜索，
不能跨臂共享可变环境或模型会话。外部工厂保留宿主的真实决策循环；依赖未就绪时明确失败，
不会自动切换到合成环境。相同查询的公共工具缓存可用于控制返回波动；离线重放同一模型回复不能证明收益。
冻结范围包括 runner、经验组件、条件判断模块 `fire_memory_conditions.py`、FIRE adapter、
工厂文件及 `code_paths` 声明的额外源码；
`run` 在导入工厂前后核对来源与代码身份。

## 使用

先按[操作经验组件](operation-memory.md)构建来源绑定的 bank，再冻结比较计划：

```bash
egab operation-study freeze --bank /tmp/egab-operation-bank.json --sources examples/operation-memory --tasks examples/operation-memory/study-tasks.json --config examples/operation-memory/study-config.json --out /tmp/egab-operation-plan.json
egab operation-study audit --plan /tmp/egab-operation-plan.json
egab operation-study run --plan /tmp/egab-operation-plan.json --out /tmp/egab-operation-run
egab operation-study analyze --run /tmp/egab-operation-run
egab operation-study demo --out /tmp/egab-operation-study-demo
```

输出文件或目录使用尚不存在的新路径。示例 [study-config.json](../examples/operation-memory/study-config.json)
与 [study-tasks.json](../examples/operation-memory/study-tasks.json)使用本地合成工厂，
不调用模型提供商，也不包含保留任务。外部接入应替换为实际宿主、模型与搜索工厂，
并明确环境版本、数据来源、评分依据和模型参数。

## 外部工厂

配置使用 `egab.operation_study_config.v1`，由 `host_factory="module:function"`
统一创建宿主、模型与搜索回调。每个 episode 都调用一次该工厂，不复用上一臂的对象。

| 配置字段 | 用途 |
| --- | --- |
| `factory_config` | 工厂可见的公共参数；凭证从宿主环境读取，不写入计划 |
| `identity` | `host`、`model`、`search`、`environment_id` 与 `synthetic`，供核对运行身份 |
| `code_paths` | 必填列表，可用 `[]`；额外宿主、provider 或 parser 源文件纳入冻结检查 |
| `native_kwargs` | 原生 `max_steps`、`max_retries`、`diverse_prompt`、`tolerance`，各臂一致 |
| `seeds` | 预先固定的整数种子列表 |
| `max_memory_chars` | 每种经验呈现的字符上限，包含其提示包装 |
| `limits` | `max_model_calls`、`max_search_calls` 的统一上限，不替代原生规则 |

合成示例的实现都在工厂文件中，因此 `code_paths=[]` 即可。真实工厂接入时，
须在 `code_paths` 登记实际 native/core、parser、provider 及 search 实现的外部源码；
`identity` 字符串只能核对声明一致，不能证明实际执行的是哪份实现。

任务文件使用 `egab.operation_study_tasks.v1`。每条任务的 `public` 包含
`task_id`、`task_group_id`、`environment_id`、`split` 和 `claim`；另有预选 `item_id`
及布尔 `private_label`。工厂只收到 `public` 的副本；标签留在 runner 评分侧。
外部路径、代码身份和私有评分文件应按实际运行环境管理，不能把计划文件当作 agent 输入。
工厂是可信 Python 集成代码，本接口没有安全沙箱；完整计划包含私有标签，
只给工厂传入公共字段是一条数据接口边界，不能约束工厂自行读取其他文件。

工厂签名为 `create_host(*, task, seed, out, config)`，其中 `config` 仅为
`factory_config` 的副本，`out` 为本 episode 的目录。完整可运行示例见
[合成工厂实现](../scripts/operation_study_demo.py)；实际接入需替换其宿主、模型与搜索对象。
返回 mapping：

| 返回字段 | 契约 |
| --- | --- |
| `identity` | 本次实际宿主、模型、搜索和环境身份，须与配置一致 |
| `core` | 提供原生 `final_answer_or_next_search`、`must_get_final_answer`、`verify_atomic_claim` 的宿主模块 |
| `model` | 原始 delegate，`generate(prompt)` 返回 `(response, usage)`；runner 记录每次调用 |
| `search` | 原始搜索回调，保留工具参数与返回 |
| `parse` | 宿主原 parser，不能用诊断逻辑修复回复 |
| `host_state` | 可选回调，提供真实观察、显式预算与工具状态 |
| `close` | 可选资源清理回调 |

此接口目前要求 FIRE 兼容的循环；它不是任意环境的通用执行接口。
其他环境须提供真实适配与独立评分后再运行，不能仅改 `identity` 名称。
当前调用入口为 `core.verify_atomic_claim(public['claim'], model, **native_kwargs)`。
当前评分将宿主接受的布尔终答与 `private_label` 精确比较，尚未接入任意环境的终态评分器。

## 输出目录

```text
run/
  plan.json
  report.json
  episodes/episode-000001/
    episode.json
    model-calls.json
    search-calls.json
    memory-events.json
    native-result.json
```

`episode.json` 绑定计划身份及其余四个文件的哈希；`analyze` 会核对这些记录和实际调用计数。
`analyze` 可在原源码路径移动后读取已归档记录，不重新验证当前可执行源码；运行前的代码检查使用 `audit`。

## 报告怎么解释

每次实际交给 delegate 的输入和返回 usage 单独保留，包括原生 FIRE 解析失败的调用，
避免只从最终成功解析的回复累计成本。请求写入 delegate 不保证 provider 已接收；
完整 API 请求和 provider 回执仍由模型工厂记录。
usage 中的 `input_tokens`、`output_tokens` 均为非负整数时，才计为可测调用。
任一次 usage 缺失或格式不满足契约，episode 的 token 总数为 `null`；
`known_input_tokens`、`known_output_tokens` 仍保存已知部分，原始 usage 保留。
这不影响可独立评分的终答。demo 的 token 数是本地空白分词估算，不是 provider 计费值。

`score` 仅在布尔终答可与私有标签比较时取值；配对的完整任务结果使用 `task_success`：

| episode 状态 | `score` | `task_success` |
| --- | --- | --- |
| `completed` | 与私有布尔标签是否一致 | 同 `score` |
| `no_accepted_answer`、`budget_exhausted` | `null` | `false` |
| 基础设施失败、中断或缺失记录 | `null` 或无记录 | `null` 或无记录 |

无终答和耗尽预算计为未完成，避免只比较成功返回的 episode；基础设施失败或缺失记录不当成答错。
每臂报告 `status_counts`；配对要求同一任务各 seed 的两臂结果齐全且 `task_success` 可测，
否则该任务不进入该项配对。应同时检查完成状态、调用与 token 成本、`paired_tasks` 和 `paired_groups`。
`report.status="ok"` 表示所有计划 episode 均有可评分布尔终答，答错仍可为 `completed`；
存在缺失或其他 episode 状态时，报告为 `incomplete`，CLI 返回非零。
除 `paired_vs_no_memory` 外，报告还提供三种格式相对强提醒的 `paired_vs_strong_reminder`，
以及工作流、规则相对相同源事件的 `paired_vs_raw`，并汇总可测的成本差，便于区分内容与格式的贡献。

任务与任务组是独立样本单位；同题多次生成用于观察随机波动，不能增加独立 N。
主结果看完整任务正确完成和实际成本，selected/delivered/proposed/executed 日志只用于机制诊断。
动作对应、终答被宿主接受、无异常以及工具返回成功，都不自动代表任务正确完成。
若经验臂只减少动作或 token，就按效率结果报告；若小规模结果没有稳定增益，不扩成新选择器或更大经验库。

## 当前接入边界

FIRE 用于接口和机制诊断。固定官方 commit 的源码协议回归替换 encoder/search 依赖，
外部源码位置由 `EGAB_FIRE_SOURCE_ROOT` 提供，缺失时明确跳过；
版本和哈希见 [provenance](../tests/fixtures/fire-cd7cb4a/provenance.json)。
这不能称真实环境的端到端复现；既有负结果不因新增 runner 改写，119 条保留记录不触碰。
[AppWorld 运行准备](../history/docs/appworld-readiness-20261016.md)已完成隔离安装、两条手写训练操作轨迹与独立终态评分，
并构建一条来源绑定的候选。本页 `operation-study` runner 执行 FIRE 协议；
AppWorld 使用独立的 [appworld-study](appworld-study.md)入口，以原生终态测试评分。
[原生 NO_MEMORY episode](appworld-episode.md)已验证真实模型与 provider usage，
[两条开发基线](../history/docs/appworld-baseline-20261016.md)均通过独立终态测试。
[首轮 AppWorld 五臂结果](../history/docs/appworld-study-20261016.md)另重新运行了两个场景的十条 episode，全部通过；
经验已交付，尚未观察到相对强提醒的明确额外收益，美元价格未知。
不能从来源或无记忆基线的通过推断经验收益。
AppWorld 任务正确性须使用独立终态测试，不能用 `task_completed()` 状态替代。

当前状态与历史比较见[研究索引](RESEARCH_STATUS.md)。
