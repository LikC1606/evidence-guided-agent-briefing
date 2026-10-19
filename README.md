# EGAB：经验如何改善 Agent 任务表现

研究历史经验能否帮助 agent 选择有效动作，以及经验的来源、适用条件和交付方式如何影响任务结果。
当前尚未验证可推广的任务表现提升；具体证据和下一步见[研究状态](docs/RESEARCH_STATUS.md)。

## 当前入口

- [快速开始](docs/quickstart.md)：安装与离线演示。
- [操作经验](docs/operation-memory.md)：来源绑定、适用条件、选择与交付记录。
- [比较协议](docs/operation-study.md)：相同内容、预算和环境下的五臂比较。
- [研究设计](docs/egab-action-knowledge-research-20261016.md)：问题、文献与验证门槛。
- [论文工作区](paper/README.md)：四到六周路线、工作稿、实验协议与开发证据。
- [仓库地图](docs/repository-map.md)：当前模块和接口。
- [历史档案](history/README.md)：旧方案、论文稿、计划与实验报告。

```bash
python -m pip install -e .
egab doctor
egab self-test
```

原生宿主接口见 [AppWorld](docs/appworld-episode.md) 和 [OS](docs/os-interaction-episode.md)。
完整命令见 [CLI 参考](docs/cli-reference.md)，既有 skill 入口为 [SKILL.md](SKILL.md)。
工程检查使用 `make release-check`。

旧研究材料集中在 `history/`，原始字节与校验清单一同保留；历史复现先恢复原目录布局。
大型原始证据仍在本地 `artifacts/` 和外部研究目录，归档入口说明其保存范围。

Licensed under Apache-2.0.
