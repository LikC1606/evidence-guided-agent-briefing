# AppWorld 原生单任务基线

`egab appworld-episode` 为一个 train 任务运行原生 `base_react` actor，再在独立进程评分。
AppWorld、其 experiment package、固定数据与依赖环境均为外置可选依赖；EGAB 不自动安装它们。
环境准备见 [AppWorld readiness](../history/docs/appworld-readiness-20261016.md)，实现见
[appworld_episode.py](../scripts/appworld_episode.py)。

未提供 `memory` 或 `procedure` 配置时运行 `NO_MEMORY`，沿用上游 ReAct prompt、parser、历史裁剪和 `solve_task` 循环。
可选的经验请求边界由 [AppWorld 五臂比较](appworld-study.md)生成配置；单次基线不能说明经验收益。
新的[论文开发试验](../paper/pilot.md)使用互斥的 `procedure` 配置运行四组完整任务，
不允许与旧 `memory` 或共享前缀混用。指定 `accepted_response_models` 时，
transport 在原生 parser 前拒绝名单外的返回模型，保留已产生的原始响应与用量。
此适配是可信本地集成，没有操作系统级沙箱。

## 配置与运行

保存下面的 JSON，并替换环境路径、endpoint 与适合任务的预算。环境四个路径均须为绝对路径；
`source` 是已安装的源码副本，`root` 是含固定数据的 AppWorld 工作根目录，
`cache` 是缓存目录，`python` 是该外置环境的解释器。
`model.wire_api` 可选 `chat_completions`（默认）或 `responses`；凭证只配置环境变量名，不写入 JSON。
Responses 使用 SDK 的 `stream=true`、`store=false`，并要求显式设置
`reasoning_effort="low"`、`"medium"` 或 `"high"`。`temperature` 仍为配置必填字段，
但只发送给 Chat Completions。
需要代理时将 `proxy_env` 设为已有环境变量名，否则用 `null`。
示例预算是有限开发设置，不代表通用推荐或已取得的结果。

```json
{
  "schema": "egab.appworld_episode_config.v1",
  "task_id": "27e1026_1",
  "experiment_name": "egab-native-baseline-unique-run",
  "environment": {
    "source": "/path/to/appworld-source",
    "root": "/path/to/appworld-root",
    "cache": "/path/to/appworld-cache",
    "python": "/path/to/appworld-venv/bin/python"
  },
  "model": {
    "mode": "live",
    "name": "gpt-6.1-sol",
    "wire_api": "responses",
    "reasoning_effort": "low",
    "base_url": "https://gateway.example/v1",
    "api_key_env": "APPWORLD_MODEL_API_KEY",
    "proxy_env": null,
    "temperature": 0,
    "max_output_tokens": 4096,
    "timeout_seconds": 120
  },
  "limits": {
    "max_steps": 40,
    "max_model_calls": 40,
    "max_api_calls": 800,
    "max_api_calls_per_step": 200,
    "max_total_tokens": 250000,
    "wall_seconds": 1200,
    "execute_timeout_seconds": 60
  },
  "seed": 123
}
```

```bash
egab appworld-episode run --config episode-config.json --out /path/to/new-episode-output
```

`out` 和 AppWorld 内的 `experiment_name` 均必须全新；命令拒绝覆盖已有结果，也不自动续跑。
`run` 使用配置的外置 Python，顺序启动 `actor`、`score` 子进程。
CLI 也暴露这两个内部阶段；正常运行使用 `run`，由它完成预留目录和归档配置。

## 执行与评分

actor 显式设置 `load_ground_truth=False`，仅接受 train 任务；私有终态测试不反馈 actor。
actor 关闭并保存数据库后，scorer 才调用原生 `evaluate_task`，仅保存测试数量与通过汇总。
`task_completed()` 只表示 supervisor 状态；正确完成以独立终态测试为准。

每次 generate 至多一次 HTTP 请求，transport 重试为零，不自动换模型或补发失败请求。
step、模型调用、原子 API 总数／每步数、token、墙钟和单次 execute 时限均需显式声明。
原子 API 计数在 execute 期间包装 `requester` 的 `_get`、`_post`、`_put`、`_patch`、`_delete`，
使用独立的单调列表，覆盖 `track=False` 与原生 tracker 重置；
`native_api_calls` 为该计数，`native_tracked_api_calls` 另报原生 tracked 数量。
execute 次数单列；宿主在 execute 外的完成状态轮询不计入动作 API 预算。
这不代表不可见的内部数据库操作或外部服务请求。seed 设置环境随机性，不转发模型 seed。

父进程按 `wall_seconds` 约束 actor，到期先发 `SIGTERM`，允许最多 45 秒关闭与保存，
仍未退出时强制终止。actor 保留期限标志，即使信号异常被原生执行器转成 observation，
后续 generate、动作 API 和 execute 也会停止。实际网络请求和 execute 的超时限制在当前剩余墙钟时间内。

token 预算在发送前按消息 UTF-8 字节数、每消息 256 及全局 1024 的 framing 预留输入，
再从剩余额度分配输出上限。这是保守预算估算，不是模型 tokenizer 测量。
响应必须含一致的 provider usage；Responses 的 output 用量包含 reasoning，不能只按可见文本计费。
Responses 必须收到终止事件且状态为 `completed`，才交给原生 parser；中断或失败不自动补发。
usage 缺失／无效时停止，已知部分保留，原始 usage 及流式事件落盘。
若实际 usage 超过预留或总上限，停止后续执行；已经产生的 provider 成本不能撤回。
美元价格未知时 `dollars=null`；原生循环中的零值成本占位不能解释为免费调用。

## 输出与结果口径

`config.json` 和 `implementation.json` 保存配置、adapter 与原生文件身份；
`adapter.py` 是本次执行的代码快照，actor 和 scorer 均运行这份文件。
启用经验比较时，`code/scripts/` 归档经验模块及本地依赖；两阶段在打开环境前检查哈希与实际加载路径。
`calls/` 保存实际模型请求、响应与时长，`actions.jsonl`／`trace.json` 保存宿主可见动作与观察。
这些原始产物可能包含任务数据，应按本地研究产物管理。
`actor.json` 报告执行状态、调用数、usage、API 计数与环境 seed，
`score.json` 保存独立评分汇总，`episode.json` 汇总两阶段结果。

`episode.status="scored"` 要求 actor 正常关闭、状态可计量且评分计数完整；它不保证答对。
此时 `task_success` 要求独立测试通过且 actor 未超过墙钟期限或 token 限额；provider／actor 失败、评分不全等情况为
`status="incomplete"`、`task_success=null`，CLI 返回非零，不能当作普通任务错误计分。
usage 不全也标为 `incomplete`；父进程触发期限后单列 `actor_deadline_exceeded=true`，
即使 actor 在清理宽限内正常退出，也不能报告任务成功。
provider usage 突破预留输入／输出限额时保留 `token_allowance_exceeded=true`，同样不能报告成功；
发送请求前因剩余额度不足而停机不等于已超限。
原始进程日志与未完成产物保留，不用成功运行覆盖失败尝试。

本轮 DeepSeek 请求实际返回 HTTP 401，保留为 provider 失败；随后使用当前配置的
`gpt-6.1-sol` Responses 完成了两条原生无记忆任务，独立终态测试分别 7/7、2/2 通过；
合计 13 次模型调用、165 次动作 API、140,606 tokens。完整口径与冻结产物见
[本轮基线报告](../history/docs/appworld-baseline-20261016.md)。这只验证两条开发任务的接入与完成，
不构成总体成功率、泛化或经验收益结论。

## 可选原生回归

常规测试不依赖 AppWorld；未配置外置环境时，原生集成测试明确跳过。
已准备上述运行目录时可执行：

```bash
EGAB_APPWORLD_READINESS_ROOT="$APPWORLD_READINESS" \
  "$APPWORLD_READINESS/.venv/bin/python" -m pytest -q tests/test_appworld_native_episode.py
```

这些测试使用临时 runtime、cache 和独立实验名，响应为 scripted，阻止网络连接。
原有四项覆盖空代码日志与独立评分、不可用 `track=False`／tracker 重置绕过的 API 总限额、
每步限额与总限额的关系，以及 SIGTERM 被 cell 捕获后仍禁止继续调用。
另有四项覆盖新增四组的完整原生请求、一次性交付、后续历史和模块快照；共八项。
五臂请求边界另见 [AppWorld study 原生回归](appworld-study.md#原生回归)。
