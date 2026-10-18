# OSInteraction 单任务执行器

`scripts/os_interaction_episode.py` 执行一次有界 `NO_MEMORY` episode。
原生 OSInteraction、Docker 镜像、数据和两个运行环境均由调用方另行准备，发布包不包含它们。
该入口不创建经验、不选择任务、不重试模型请求，也不实现经验收益比较。
来源选择见[OS 来源准备](../history/docs/experience-next-direction-20261017.md)，
首次真实尝试及 framing 故障见[来源发现记录](../history/docs/os-source-discovery-20261017.md)。

## 执行边界

父进程用 OS 自有 `OSRecordedTransport` 复用既有 HTTP 客户端并发送 Responses 请求，模型只接收 system prompt、
原生公开 instruction 和历史动作/命令反馈。
`os_interaction_worker.py` 在独立、无模型凭证的进程内读取可信数据，
核对文件与 instruction 哈希，调用原生 `reset/interact/complete`。
初始化和评分事件只保存命令哈希、exit code、阶段、耗时及资源异常标志；
初始化脚本、评分脚本、输出、finish reason 与异常文本不进入模型历史或导出日志。
评分结果只返回终态 aggregate 与清理记录。

模型的 Bash 在独立 Docker 容器中运行：无网络、宿主挂载、Docker socket、特权或凭证，
512 MiB 内存、0.5 CPU、128 PIDs，`no-new-privileges`，移除 `NET_RAW` capability。
容器内以 root 完成用户、组和权限任务；这不隔离拥有宿主 Docker 权限的父/worker 进程。
启动时核验镜像、Docker inspect、容器内 cgroup、环境白名单、网络和 socket。
每次 Bash 独立启动，工作目录和 shell 变量不跨动作保留，文件状态保留。

## 配置与运行

配置 schema 为 `egab.os_interaction_episode.v2`，顶层字段必须为：

| 字段 | 内容 |
| --- | --- |
| `task` | 严格三个公开字段：`sample_index`、`instruction`、`instruction_sha256` |
| `worker_python` | 已安装原生依赖及 Docker SDK 的独立 Python 绝对路径 |
| `system_prompt` | 调用方冻结的完整 system prompt |
| `model` | `mode/name/wire_api/reasoning_effort/max_output_tokens/timeout_seconds/input_framing_tokens`；live 模式另有三个环境变量引用 |
| `limits` | 正整数 `max_model_calls/max_rounds/max_total_tokens/wall_seconds` |
| `worker` | 下表中的可信 worker 配置 |

live 模式使用 `wire_api=responses`、`reasoning_effort=low`，
`base_url_env/api_key_env/proxy_env` 保存环境变量名，`proxy_env` 可为 `null`。
端点与凭证在运行时解析，不写入配置或研究记录；worker 只接收环境白名单。
`scripted` 模式用显式 `responses` 字符串数组代替三个环境变量引用，usage 明确标记为合成。
对本地假 HTTP 服务使用 live transport 的预检必须另外标注为合成调用。
`input_framing_tokens` 必须为非负整数，在公开消息字节估计之外显式预留 provider 开销，
不计作已消费 tokens，也不从实际 usage 中扣除。当前合成修复检查使用 `16384`；
调用方应在任何新正式运行前冻结该值。旧 v1 schema 会被拒绝，须保留旧配置及其实现快照。

| worker 字段 | 约束 |
| --- | --- |
| `environment` | `os_interaction` |
| `source` | 含 `src/tasks/instance/os_interaction/task.py` 的原生源码根绝对路径 |
| `data_file/data_sha256` | 可信 JSON 路径与完整字节 SHA-256 |
| `prompt_path` | 原生 prompt JSON 绝对路径 |
| `image_id` | 完整 `sha256:` Docker 镜像 ID |
| `sample_index/public_instruction_sha256` | 必须与 `task` 一致；instruction 按空白规范化后取 SHA-256 |
| `max_round/task_wall_seconds` | 必须与父进程的轮次、墙钟上限一致 |
| `command_timeout` | 单命令硬超时秒数 |
| `run_id` | 本次运行唯一身份，用于容器命名、label 和兜底清理 |
| `max_output_bytes` | 可选，默认 4,000,000；单命令合并输出上限 |

用含 `httpx` 与 OpenAI SDK 的 actor Python 调用：

```bash
python scripts/os_interaction_episode.py --config /absolute/path/config.json --out /absolute/path/new-output
```

输出目录必须不存在。调用方应先冻结代码、原生源码、提示词、数据、镜像、依赖、
实际预算和固定任务清单；单任务入口本身不承担 campaign 身份冻结。
实时请求保留完整 history，不注入评分或前一题轨迹。

## 预算与异常

每次生成最多一次 HTTP 尝试，SDK 重试为零；保存原始请求、响应、stream 事件及 provider usage。
模型返回值必须与请求模型名一致，Responses 终态事件与响应状态都必须为 completed。
已接收的合法 usage 先入账，再处理模型、终态或墙钟异常，避免丢失可知消耗。
请求前为公开输入、显式 framing 和输出预留 token；
缺失 usage、超预留、未完成 stream 或 provider 错误均为基础设施失败，禁止继续动作或请求。
未知费用保持 `null`。

收到顶层 `error` 事件后立即关闭流并停止，后续 `response.completed` 不能使该请求恢复为可执行结果。
如果已收到合法终态，随后 stream 的 context close 抛异常，先保存终态与可核实的 usage，
再按基础设施失败停止，不执行动作或评分。无 usage 的终态仍不能推算费用。
这是当前工作树的故障处理修正，不修改此前各批冻结的执行快照。

每次实际 Responses 调用另存 `calls/NNN/stream-diagnostic.json`：
记录已保存事件数、文本增量数、合法终态类型、整数 HTTP 状态及固定枚举的结束原因／异常类别。
错误码只保留允许的少量值，其余记为 `other`；不复制 message、headers、端点或响应 ID。
诊断与原始 `events.jsonl` 分开，后者仅包含 SDK 实际交付的事件。
部分错误封装会被 SDK 在交付事件前转为异常，此时不能声称保存了全部网络 SSE 字节。
具体诊断与验证见[响应流诊断](../history/docs/os-provider-stream-diagnostics-20261017.md)。

达到轮次、调用或可预留 token 上限时，显式调用 worker 的 `limit` 转为
`task_limit_reached`，再进行一次终态评分；不会额外生成一轮或伪造 `Act: finish`。
命令超时或输出超限销毁整个容器并返回环境错误，结果保留 `unknown`。
评分另有 30 秒墙钟；评分命令超时、资源错误或未知 exit code 不得解释为普通 `incorrect`。
清理另有 20 秒墙钟，父进程在 worker 退出或被杀后按本次 `run_id` label 再次检查清理。

`episode.json` 区分 `completed`、`budget_exhausted`、`infrastructure_failure`，
以及评分的 `correct/incorrect/unknown`；`stop_batch` 指示 campaign 是否必须停止。
输出还包含 `public-history.json`、逐次 `calls/`（含 `reservation.json`）、`step-*.json`、合规 `grade.json`、
`trusted/` 中的 worker 事件和清理记录、`parent-cleanup.json`。
外部 campaign 必须保留所有已启动和未启动项，基础设施错误不得自动重试或换题。
