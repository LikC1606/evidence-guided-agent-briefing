# 仓库地图

日常入口为 [README](../README.md)、[系统说明](system.md)、[快速开始](quickstart.md)和[研究状态](RESEARCH_STATUS.md)。常用 interface 为 `EGAB(...).start(...)` 后被动 `observe`、按需 `chat`，可用 `cancel(reason)` 结束当前咨询；其他进程使用支持多任务的 `egab collaborate`。

| 内容 | 路径 |
| --- | --- |
| 独立协作 Agent、`chat`、取消、任务共享预算与 `ask_egab` | `scripts/collaboration_agent.py` |
| helper 的 message/sources 合同、schema 和完整修复示例 | `scripts/collaboration_reply.py` |
| 旧 ask/reply_to/response_to 握手 adapter | `scripts/collaboration_legacy.py` |
| 内部数据库 / 通用公开 JSON 解释 adapter | `scripts/collaboration_domain.py` |
| 每会话公开 source registry 回读与有界算术 | `scripts/collaboration_information.py` |
| 本轮引用依赖、当前证据交付与宿主呈现 | `scripts/collaboration_evidence.py` |
| OpenAI-compatible 模型调用 | `scripts/agent_model.py` |
| 资料工具与 `Tool` 扩展接口 | `scripts/agent_tools.py` |
| 命令分发与 stdio 多任务接入：`start / observe / chat / cancel / close`，兼容 `ask` | `scripts/run_collaboration.py`、`egab.py`、[CLI 参考](cli-reference.md) |
| 内部通用模型与工具循环 | `scripts/agent.py` |
| 工具循环调试入口 `egab run` | `scripts/run_agent.py` |
| 兼容经验构建、审计与条件选择 | `scripts/operation_memory.py`、[操作说明](operation-memory.md) |
| 安装与工程检查 | `pyproject.toml`、`Makefile`、`tests/` |
| 合成经验示例 | `examples/operation-memory/` |
| 研究协议与旧结果 | `paper/`、[ALFWorld 独立适配记录](alfworld-review-pilot.md) |
| ALFWorld 对照；新冻结 collaboration interface revision 4 使用 message/sources 回复，说明置续写点前 | `scripts/benchmark_alfworld.py`、[测试合同](alfworld-collaboration-benchmark.md) |
| CL-BENCH 数据库对照；新冻结 protocol 9 使用 message/sources 回复 | `scripts/benchmark_database.py`、[实验协议](database-experience-benchmark.md) |
| 数据库 adapter 使用的窄经验 implementation 与离线模型 worker | `scripts/experience_memory.py`、`scripts/local_model_worker.py` |
| 公开 SQLite 回执标注、结构提取与数据库建议检查 | `scripts/database_evidence.py`、`scripts/database_assistance.py` |
| 零 LLM 调用的 SQLite 双向认知覆盖契约（`ECC v2.1`）SDK 与 `egab coverage-contract` CLI | `scripts/epistemic_coverage_contract.py`、[使用说明](epistemic-coverage-contracts.md)、[论文](../paper/epistemic-coverage-contracts.md) |
| 历史文档、计划和论文 | [history/](../history/README.md) |
| 历史原始证据 | 本地 `artifacts/` 与外部研究目录；部分轻量证据随 Git 保存 |

领域选择使用已有 `environment_id`，不猜任务内容。`clbench-database` 使用数据库 adapter；默认 `collaboration-v1 + experience=True` 保留数据库兼容行为；其他环境使用通用 JSON adapter，不支持自动经验归纳。工具按会话持有，不随 `experience` 改变。证据只交付本轮引用及依赖，不把 registry 全量固定到主 Agent 输入。

stdio 的 `close` 关闭当前任务后可再次 `start`，EOF 才退出；多任务归档报告带 `sessions`。旧 `ask / response_to` 保留兼容。新 interface 尚未完成真实模型重跑，旧冻结、v7 负面结果和此前 ALFWorld 结果保持，不把结构或接口验证当作表现收益。

以下高级兼容能力不是接入协作 Agent 的前置步骤：

| 内容 | 路径 |
| --- | --- |
| FIRE 兼容五臂比较 | `scripts/operation_study.py`、[比较说明](operation-study.md) |
| FIRE 宿主接入 | `scripts/fire_operation_adapter.py` |
| ScienceWorld 经验与公开反馈处理 | `scripts/scienceworld_operation_adapter.py`、[接口](scienceworld-operation-memory.md) |
| AppWorld 原生运行与比较 | `scripts/appworld_episode.py`、`scripts/appworld_study.py`、[接口](appworld-episode.md) |
| OS 原生单任务运行 | `scripts/os_interaction_episode.py`、[接口](os-interaction-episode.md) |

外置 `egab-core-research-20261016/reviewg-system/` 是历史复查原型；`benchmark-selection-20261022/` 保存此前 SAG / ALFWorld 的独立适配。它们没有评测当前协作 Agent。

`scripts/` 还保留旧先验材料和证据编译接口。完整旧模块清单见[归档地图](../history/snapshots/docs/repository-map.md)。历史脚本中的 `plan/`、`paper/` 和旧文档路径按原布局解释，运行前按[归档恢复说明](../history/README.md)恢复。
