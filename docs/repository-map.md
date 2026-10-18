# 仓库地图

日常入口为 [README](../README.md)、[研究状态](RESEARCH_STATUS.md)和[快速开始](quickstart.md)。

| 内容 | 路径 |
| --- | --- |
| 经验构建、审计和条件选择 | `scripts/operation_memory.py`、[操作说明](operation-memory.md) |
| 五臂比较与成本记录 | `scripts/operation_study.py`、[比较说明](operation-study.md) |
| FIRE 宿主接入 | `scripts/fire_operation_adapter.py` |
| AppWorld 原生运行与比较 | `scripts/appworld_episode.py`、`scripts/appworld_study.py`、[接口](appworld-episode.md) |
| OS 原生单任务运行 | `scripts/os_interaction_episode.py`、[接口](os-interaction-episode.md) |
| CLI、安装和工程检查 | `egab.py`、`pyproject.toml`、`Makefile`、[CLI 参考](cli-reference.md) |
| 合成示例与测试 | `examples/operation-memory/`、`tests/` |
| 历史文档、计划和论文 | [history/](../history/README.md) |
| 历史原始证据 | 本地 `artifacts/`；部分轻量证据随 Git 保存 |

`scripts/` 还保留先验材料、证据编译和旧基准的兼容接口；这些工具的存在不表示它们属于当前研究主线。
旧模块的完整路径清单见[归档地图](../history/snapshots/docs/repository-map.md)。
历史脚本中的 `plan/`、`paper/` 和旧文档路径按原布局解释，运行前按[归档恢复说明](../history/README.md)恢复。
