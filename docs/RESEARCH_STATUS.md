# EGAB 当前研究状态

更新：2026-10-18。

当前问题是：历史经验能否在相同当前信息和工具预算下，改善 agent 的动作选择与任务表现？
先检查经验是否包含有来源、可迁移的操作知识，再比较任务正确性和实际成本。
目前尚无经验相对同信息控制的明确额外收益。

## 已知结果

- AppWorld：五臂、相同前缀与内容比较均完成；已确认经验交付，尚未观察到相对强提醒或无记忆的明确额外收益。后续候选的自然基线已能正确处理预选机制，相关批次按原条件停止。
- OS：来源 294 完成格式诊断和模型恢复；同类缺口仍只有一个来源组，经验比较门槛未满足。流中断、重复来源和未知用量保留原记录。
- SWE：来源侧准备与部分固定镜像初始化预检完成；MONAI 4642 已通过环境与空提交检查。855 尚未拉取或启动，也未执行真实模型、来源任务或评分。清理后本地空间已超过旧磁盘门槛；继续执行仍需独立冻结预算和评分隔离，`ready_for_live=false`。
- FIRE：经验来源与适用条件已审计，尚未验证准确率提升。

当前可用组件是[操作经验](operation-memory.md)、[五臂比较](operation-study.md)、
[AppWorld 接口](appworld-episode.md)和 [OS 接口](os-interaction-episode.md)。
研究依据见[经验研究设计](egab-action-knowledge-research-20261016.md)。

## 证据与历史

- [SWE MONAI 恢复记录](../history/docs/swe-monai-recovery-20261018.md)
- [AppWorld 内容比较结果](../history/docs/appworld-content-study-20261017.md)
- [AppWorld 自然基线与停止结果](../history/docs/appworld-next-candidate-screen-20261017.md)
- [OS 来源恢复](../history/docs/os-source-recovery-20261017.md)与[阶段收尾](../history/docs/os48-technical-rebuild-20261017.md)
- [FIRE 来源审计](../history/docs/fire-action-knowledge-audit-20261016.md)
- [完整阶段状态原文](../history/snapshots/docs/RESEARCH_STATUS.md)
- [历史总索引](../history/README.md)

旧报告中的“下一步”表示当时计划。归档不修改实验结论、原始结果或冻结哈希。
这轮只整理仓库结构，没有启动新实验。
