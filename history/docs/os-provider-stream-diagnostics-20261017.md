# OS 响应流诊断

2026-10-17。针对[第二来源审计](os-independent-source-audit-20261017.md)的第 48 题中断，
先只读核查旧证据，再修正当前执行器的流错误处理。旧批次保持关闭，结果仍为三条 `correct`、
一条未评分的 `unknown`，没有恢复、替题或新增任务评分。

## 原始证据能说明什么

中断请求耗时约 2.991 秒，SDK 交付了 25 条事件，其中 20 条为文本增量，
最后一条是顶层 `error`，错误码为 `upstream_stream_read_error`。
没有合法终态、`response.json` 或 usage；部分文本没有执行。
现有回执未保存逐事件时间，也没有更深层服务日志，不能据此判定具体上游、网络或 SDK 根因。

只读快照核对了旧六批共 2,016 个文件的路径与 SHA256；
前五批逐项等于此前的完整快照，第六批保留原冻结合同、停止状态和交付通过回执。
旧报告的仓库哈希描述其当时版本，当前代码改动不会回写这些历史绑定。

## 当前执行器修正

离线复现确认了两个本地边界问题；第二个并未在本次真实中断中发生：

- 原实现忽略顶层 `error`，只在流结束且缺终态时泛化为 `ProviderFailure`。
  如果错误之后又出现 `completed`，它可能继续接受结果。现在遇到错误立即停止，
  不消费后续完成事件、不执行部分文本、不评分或重试。
- 原实现先退出 stream context，再处理终态。若退出时异常，已收到终态中的 usage 可能未入账。
  现在先保留合法终态与可核实 usage，再以基础设施故障停止；已知消耗只记一次。
  缺 usage 仍保留未知，不从文本长度推算。

新增 `stream-diagnostic.json` 使用固定枚举、计数和整数 HTTP 状态，
只保留允许的错误码，不复制错误 message、headers、端点或响应 ID。
原始事件仍另存。SDK 也可能将嵌套错误在 yield 前转为异常，
因此诊断中的事件数指 SDK 实际交付并保存的事件数，不是全部网络 SSE 帧数。

## 离线验证

最终四个测试文件共 **156 项通过，零失败、错误或跳过**，包括 episode、worker、
复用的 AppWorld transport 回归及实际安装 SDK 的 14 项内存 HTTP／SSE 测试。
SDK 测试禁用真实 socket、子进程和容器，覆盖分片字节流、错误后完成事件、
401／429／503、EOF、读超时、连接中断、三种终态的关闭异常及普通成功。
另有第二次请求错误保留第一次用量、日志大小上限与墙钟截止的 episode 回归。

最初 SDK 测试因其平台 headers 调用 `uname` 而被测试的禁进程 fixture 拒绝；
将 `platform.platform` 固定为合成值后通过。这是测试环境修正，没有放开外部 I/O。
最终代码、测试、JUnit、日志及旧证据哈希由外置 `unit-tests.json` 绑定。

独立健康探针控制器另有 **74 项纯模拟测试通过，零失败、错误或跳过**，
覆盖冻结哈希、一次性 claim、运行前审查、环境隔离及各类失败记账。
审查补严了损坏回执的处理：可从原始合法终态恢复已知 usage，但回执完整性失败仍使探针失败。
此前 74 项测试回执与日志原样保留，最终版本另存，不把两次测试数量累加。

此前 15 类严格原生预检绑定的是旧 transport；不能自动当作当前修改版的原生运行验证。
本轮尚未调用 worker、原生初始化、Docker 或评分。离线测试不证明当前上游可用或稳定。

## 合成健康探针

已另冻并在独立运行前审查通过后执行一次静态请求：仅发送 `Return exactly STREAM_OK.`，
使用 `gpt-6.1-sol`、Responses、low、`store=false` 和零 SDK 重试，
输出最多 64 tokens，请求超时 30 秒，总预算 32,768 tokens／60 秒。
一次性 claim 在读取凭证和请求前落盘；未发送旧任务指令、轨迹或部分文本，
未调用 worker、容器、原生动作或评分，也没有恢复第 48 题。

**探针结果为 `failed`，没有补发。** 返回模型为 `gpt-6.1-sol`，HTTP 200，
11 条 SDK 可见事件中有 2 条文本增量，终态为 `response.completed`；
没有记录 stream 或关闭异常，完整回执及运行后冻结校验通过。
但实际文本为 `STREAM_OK`，缺少预先固定的 `STREAM_OK.` 末尾句号，
因此精确输出断言失败，控制器记录 `ValueError`。没有放宽断言或覆盖原结果。
这表明该次响应流完整结束，不能将它报告为整个健康探针通过。

探针墙钟约 22.328 秒，usage 完整：input 4,227、output 6、合计 4,233 tokens；
美元成本未知。合同、运行前审查、claim、原始请求／事件／终态、结构化诊断与 `result.json`
分别保留。交付检查结果另存 `delivery-verification.json`，与探针判定分开记录。

该次合成响应完整结束不能证明服务稳定、旧请求已恢复或上游根因已消除。
后续任何原生任务恢复仍须另冻任务协议，披露重复来源、本次中断和累计未知成本。

## 研究结论与原件

本轮修正基础设施处理，不提供经验收益证据。自然缺口与模型恢复仍只有 294 一个来源组，
`gate=false`。150 条 OS 保留任务和 119 条 FIRE 保留记录继续不用。
原研究任务账本仍为 29 次 provider 请求、已知部分 143,504 tokens，
完整 usage 和美元成本未知。另列的合成探针为 1 次请求、4,233 tokens；
总体累计为 30 次请求、已知部分 147,737 tokens（input 143,792、output 3,945）。
总体完整 usage 和美元成本仍为 `null`，探针的完整 usage 不补齐旧请求缺失，也不计作零成本模拟。

外置目录 `os-provider-stream-diagnostics-20261017/` 保存只读审计脚本、
`source-audit.json`、离线测试证据及独立健康探针合同／记录。
旧六批证据原样保留，不将未知结果改成任务失败。

API 语义依据为实际读取的 OpenAI 官方文档：
[Streaming API responses](https://developers.openai.com/api/docs/guides/streaming-responses)，
以及 [Responses streaming events](https://developers.openai.com/api/reference/resources/responses/streaming-events#error)。
文档区分文本增量、完成和错误事件；它不解释本次服务返回的特定错误码根因。
