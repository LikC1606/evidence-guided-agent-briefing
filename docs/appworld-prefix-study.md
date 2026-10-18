# AppWorld 相同前缀配对诊断

`egab appworld-study` 可从相同的公开文档读取前缀继续五臂比较。
它沿用 [完整任务比较](appworld-study.md)的经验、门控、一次交付、终态评分和原始产物复算。
本模式将交付前的探索路径固定下来，比较条件于这些开发任务及其前缀的续跑结果。
提供商采样仍未受环境 seed 控制，单次配对不建立稳定效应或泛化结论。
首轮真实续跑与成本解释见 [开发比较结果](../history/docs/appworld-prefix-study-20261016.md)。

## 前缀范围

第一版只接受 `NO_MEMORY` 原件中连续、一轮模型调用对应一次 execute 的文档读取。
只允许受限 Python 语法调用 `api_docs.show_api_doc` 和 `show_api_descriptions`，
并逐项校验原子 API 确实都是文档 GET。未知 usage、失败动作、其他工具或任意 Python 调用均拒绝。
原件不能包含历史经验注入；目标仍排除经验来源的整个场景。

```bash
egab appworld-study prepare-prefix --episode /path/to/original-no-memory-episode --before-call 3 --out /path/to/new-prefix
```

该步骤只读取原配置、公开任务、实现身份、边界前的请求/响应/动作，以及边界上尚未发送的新请求。
不读取未来响应、评分、最终数据库或私有答案。它生成独立 `capsule.json`，
然后在新原生环境中重放并保存 `probe/prefix-boundary.json`，不请求模型，也不运行评分器。
原始 episode 与既有计划保持不变。

每个实验臂都从初始数据库开始，由原生 parser、history 和 execute 重放 capsule。
历史响应只在 `replay/calls/` 归档，明确标记 `historical_replay`。
每步必须匹配代码、工具输出、API 参数和顺序；门控文档通过本次真实 API 返回重新观察。
不复制旧门控日志，也不将原件的后续响应交给 actor。

首个续跑请求发送前，必须匹配未注入的完整消息，以及离线 probe 的数据库变化文件指纹、
Python 随机状态、受限循环变量、原生计数、实际 API 序列和门控文档。
数据库检查点只是状态身份的一部分，不能单靠 `save_state/load_state` 恢复完整 actor。
消息或状态不符会保留失败产物并停止，不发送续跑请求。

## 冻结配置

在原有 study config 中同时增加：

```json
{
  "prefixes": [
    {
      "task_id": "692c77d_1",
      "seed": 123,
      "path": "/path/to/new-prefix/capsule.json",
      "boundary_path": "/path/to/new-prefix/probe/prefix-boundary.json"
    }
  ],
  "replay_wall_seconds": 120
}
```

每个 task/seed 恰好一个前缀。任务、模型配置、公开指令和原生代码身份须匹配，
每种预算都须有正的残额。`freeze` 将 capsule 和 probe 边界完整嵌入新计划，
同时绑定原文件身份；`audit/run/analyze` 继续使用原入口。
代码或数据改变后必须创建新计划，不能改写旧冻结产物。

## 预算与成本

历史前缀消耗的调用、步骤、API 和 provider tokens 从完整逻辑路径预算中扣除。
历史 provider usage 不算本轮支出；本轮模型请求仅从续跑开始，`calls/001` 表示首个续跑请求，
其原始逻辑位置等于历史前缀调用数加一。经验在这个请求获得唯一一次机会。
brief 仍计入实际请求预算和 provider usage，不进入原生持久 history。

旧记录没有精确的边界总墙钟时间，因此 `limits.wall_seconds` 在本模式中明确为新冻结的统一续跑时间，
不是对历史剩余墙钟的估计。重建另受 `replay_wall_seconds` 约束，父进程覆盖两段时间。

分析主成本字段报告续跑模型调用、tokens、API 和时间。
`historical_prefix_usage`、`logical_total_tokens`、`logical_native_api_calls`、
`reconstruction_native_api_calls` 和 `reconstruction_seconds` 分开保存历史消耗及重建开销。
actor 原始 API/execute 计数包含实际重放，分析先核对原始计数再提取续跑成本。
价格未知仍为 `null`；不把缺失 usage 或失败请求的提供商处理状态推断为零。

每条运行归档代码、capsule、边界回执、数据库检查点、历史重放标记、续跑请求及独立终态评分。
`analyze` 可用这些归档独立核对；未知结果不进入有效配对，基础设施问题会停止后续运行。

## 验证

公开 fixture 单元测试检查读取边界、语法与 API 白名单、精确 usage、预算扣除及重放一致性。
可选原生 scripted 回归覆盖 probe、五臂续跑、单次交付、状态不符时零续跑请求，
以及完整 freeze/audit/run/analyze。它们验证协议，不计为真实模型收益。

```bash
EGAB_APPWORLD_READINESS_ROOT="$APPWORLD_READINESS" \
  .venv/bin/python -m pytest -q tests/test_appworld_native_prefix.py
```
