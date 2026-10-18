# AppWorld 五臂经验比较

`egab appworld-study` 在外置 AppWorld 中比较同一条预选经验的不同表示。
它复用 [operation-memory](operation-memory.md) 的来源审计、内容身份和渲染，
通过 [原生 episode](appworld-episode.md)运行 `base_react.solve_task` 与独立终态评分。
源码为 [appworld_study.py](../scripts/appworld_study.py) 和
[appworld_memory.py](../scripts/appworld_memory.py)。外部环境准备见 [readiness](../history/docs/appworld-readiness-20261016.md)。
首轮两个开发场景的真实运行与结论见 [五臂结果](../history/docs/appworld-study-20261016.md)。
同一文档前缀的配对续跑与独立成本核算见 [相同前缀诊断](appworld-prefix-study.md)。
另有独立的[四臂内容正式结果](../history/docs/appworld-content-study-20261017.md)：
八条续跑全部通过，未观察到批量策略的新增采用或来源经验相对无记忆的调用/API 收益。
该内容协议及其同场景开发例外不改变本页五臂接口的排除规则。
随后完成[不同机制的四条自然基线](../history/docs/appworld-next-candidate-screen-20261017.md)：
歌曲极值、转账聚合和最新请求退款均通过，未发现预选机制覆盖的实际缺口，
按冻结门槛结束本批候选；一次自行恢复的沙箱模块错误另行保留。
最新[既有轨迹回查与裁决](../history/docs/appworld-existing-trajectory-audit-20261017.md)固定七组 41 条尝试，
仅建立一个场景上的显式错误与恢复线索，未达到重复自然缺口门槛。
当前暂停人工内容筛选及收益比较；保留本页协议用于回查，重启条件见该报告。

## 比较对象与条件

五臂为 `NO_MEMORY`、`STRONG_REMINDER`、`RAW_BOUND_EVENTS`、`WORKFLOW`、`RULE`。
后三臂共用同一来源、item 和内容哈希；强提醒只提示核查文档、参数、完整性与任务结果。
全部表示须在共同字符上限内完整放下，否则冻结失败。

当前仅支持人工预选的 AppWorld Spotify 工作流候选。任务意图由公开 instruction 的原文摘录人工标注，
运行时核对 instruction 完全一致；这不代表自动选择器表现。
actor 必须在当前轨迹中实际取得 `spotify.show_playlist_library`、`spotify.login`、
`supervisor.show_account_passwords` 三份兼容 API 文档，条件才成立。
观察器只读取已经发生的 `api_docs.show_api_doc` 返回，不额外调用 API、不读取隐藏数据库或任务答案。
缺失文档为 unknown，不触发注入；不兼容合同阻止注入。

每个 episode 只有一次机会，落在条件成立且预算允许提交的首个请求上。
`NO_MEMORY` 同样消耗这次机会，但不追加文本。输入预算不足时不消耗机会。
brief 瞬时追加到原生裁剪后消息的副本，原生历史、prompt、parser 和循环继续沿用。
追加内容计入预算预留和 provider 实际 usage。选择、请求交付和提供商实际接收是不同事件，
HTTP 失败时不能把交付回执解释为已被模型处理。

## 输入与冻结

配置 schema 为 `egab.appworld_study_config.v1`，字段为：

- `environment`、`model`、`limits`：沿用 episode 配置。
- `seeds`：显式、不重复的环境 seed；不宣称控制模型随机性。
- `max_memory_chars`：同一字符上限。
- `provenance_paths`：已有环境下载、补丁、依赖与任务选择等来源文件的绝对路径。

任务文件 schema 为 `egab.appworld_study_tasks.v1`，`tasks` 中每项字段为
`task_id`、`task_group_id`、`instruction`、`split`、`item_id`、`intent`。
只接受公开 train 任务及 `split="development"`；group 必须从原生 ID 推导，
并排除经验库全部来源场景。`intent` 格式为 `{"value": true, "quote": "公开任务原文"}`；
也可标注 false 或 unknown (`null`)。boolean 标注必须提供 instruction 中的原文摘录。

```bash
egab appworld-study freeze --bank /path/to/bank.json --sources /path/to/sources --tasks /path/to/tasks.json --config /path/to/config.json --out /path/to/new-plan.json
egab appworld-study audit --plan /path/to/new-plan.json
egab appworld-study run --plan /path/to/new-plan.json --out /path/to/new-run
egab appworld-study analyze --run /path/to/new-run
```

freeze/audit 不初始化 provider，不产生模型费用。计划冻结经验、任务、渲染内容、确定的五臂顺序、
预算、本地与原生代码、依赖版本、公开数据库/说明/API 文档及 provenance 身份。
不扫描 ground truth 内容。运行前重新检查身份；代码或数据变更需要新计划。
凭证只通过配置的环境变量读取，不能写入 plan。

## 运行与复算

每次 run 需要新目录，生成独立 run ID。每个 episode 使用独立进程、新 experiment 和 cache，
从初始数据库开始，actor 禁用 ground truth，关闭环境后才由独立 scorer 评分。
历史基线不替代本轮 `NO_MEMORY`，既有失败产物不覆盖，无自动重试或模型切换。
基础设施失败、usage 未知或未完成产物会停止后续 episode，后续条目保留为 missing。
普通任务未完成、正常到达步数上限和预算停止可评分；停在上限前与实际超限分别记录。

`plan.json`、`run.json` 和 `implementation/` 记录计划、运行及代码身份；
`episodes/*/study-record.json` 绑定各次执行的原始文件哈希。
`memory-events.jsonl` 记录真实文档观察、selected/fallback 与 `delegate_input` 回执。
actor memory 汇总区分 opportunity、submitted、delivered；NO_MEMORY 的 delivered 始终为零。
`analyze` 验证归档身份，从原始模型 usage、动作 API、actor 与独立 score 复算，
给出相对无记忆、强提醒及 raw 的配对正确性和成本变化。
unknown 与 missing 不进入有效配对；已知部分成本仍保留，美元价格未知为 `null`。

这是完整任务层面的开发比较，不是从相同中间前缀出发的因果实验。
可选的相同前缀模式须先离线重放、冻结边界身份，再从该状态继续五臂；其适用范围另见上述协议。
重复 seed 和同场景变体不增加独立场景数。没有实际交付的运行不能作为经验收益证据；
两条已知基线结果的开发任务也不能支持确认性、泛化或总体成功率结论。

## 原生回归

常规测试使用隔离替身；真实 AppWorld 回归是可选依赖，缺失环境时明确跳过。

```bash
EGAB_APPWORLD_READINESS_ROOT="$APPWORLD_READINESS" \
  "$APPWORLD_READINESS/.venv/bin/python" -m pytest -q tests/test_appworld_native_study.py
```

该回归使用 scripted 响应、临时数据根目录和独立实验名，拦截网络与 actor 私有任务文件读取，
检查三文档 gate、五臂一次交付、消息副本、API 精确计数、helper 快照加载和独立评分。
另有一个任务五臂完整 freeze/audit/run/analyze 回归，验证执行产物可独立复算。
它只验证执行协议，不构成真实模型的任务收益证据。
