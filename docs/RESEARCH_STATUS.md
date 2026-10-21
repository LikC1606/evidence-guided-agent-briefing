# EGAB 当前研究状态

更新：2026-10-21。

当前问题是：历史经验能否在相同当前信息和工具预算下，改善 agent 的动作选择与任务表现？
先检查经验是否包含有来源、可迁移的操作知识，再比较任务正确性和实际成本。
目前尚未建立经验可推广的平均任务收益；weak 档三次重复复现未达到预注册判据（p=0.25）。
按 baseline 结果条件统计，四轮 headroom 实验曾显示紧凑经验救回 14/15、只弄坏 2/56；
据此提出的"失败救援"主张在 2026-10-21 的预注册失败富集检验中未获确认
（7 目标 × 3 臂 × 3 重复，紧凑 16/21 vs baseline 10/21，目标级 p=0.125，
救援 9/11 但出现 3 次模型错误破坏，判定 not_supported）。
论文结论因此为负面：描述性方向仍在，确认的机制与"紧凑更安全"不成立，
只剩"紧凑呈现比 raw 省 token"这一成本结论。见[主张记录](../paper/claim.md)。

## 当前论文推进

已按四到六周完整会议论文目标建立[论文工作区](../paper/README.md)，
包含引言工作稿、四臂实验协议与八条既有开发续跑的可追溯复算。
新主实验拟研究来源经验的内容价值、迁移边界与完整成本；该轮 AppWorld 四臂尚未运行。
主问题在 2026-10-20 改为 headroom 依赖：[ScienceWorld 108 集](../paper/headroom-result.md)
已完成；2026-10-21 完成 weak 档三次重复的
[复现实验](../paper/headroom-replication.md)（108 集）。
预注册主结局未复现（egab−baseline +9.75，3/9/0，k=3，p=0.25，
判定 not_replicated）；同一经验下紧凑呈现优于 raw 呈现的 +15.06（6/6/0，p=0.031）复现。
复现中的 baseline headroom 为 11.7，原实验为 27.4。
据此曾把主张从"平均增益依赖 headroom"改为"经验是失败救援干预"：
四轮 headroom 实验 71 个有效配对中，紧凑经验救回 14/15 个 baseline 失败，
在 56 个 baseline 成功中弄坏 2 个（均为预算终止）；raw 为 6/15 与 7/56。
2026-10-21 用 12 个新变体做 baseline 筛选（36 集，保留 7 个至少失败一次的目标），
再跑 7 目标 × 3 臂 × 3 重复（63 集）确认：紧凑 16/21、raw 13/21、baseline 10/21；
紧凑救援 9/11 但破坏 3/10（均为模型错误），目标级 p=0.125、一个目标反转，
预注册判定 not_supported；raw 救援 8/11、破坏 5/10。
结论改为负面：描述性救援方向保留，经确认的失败救援机制与"紧凑更安全"均不成立。
证据、可反驳条件与结果见[主张记录](../paper/claim.md)与
[确认结果](../paper/failure-recovery-confirmatory.md)；确认集按"baseline 会失败"预先筛选，
而不是继续跑已饱和的目标。
来源／开发抽样顺序已记录；[首轮开发配置](../paper/pilot.md)已实现：
3 个来源任务、4 个开发任务、四组各重复 2 次，共 32 次目标运行。
结构轨迹经验提取、固定词项检索、原生四组入口和总预算检查已接通；
这一受控改编会丢失部分来源上下文，不能当作完整 ReasoningBank 复现。
已核对作者代码并补充[方法对照与离线来源准备](../paper/reasoningbank-parity.md)：
保留任务、实际执行代码和公开反馈，准备模型 judge，再按成功／失败分支提取；
定向遮蔽凭据并校验来源哈希，不读取私有评分。
该链路尚未接入付费调用或四组目标运行；语义检索、持续注入和新计划仍待完成。
费用上限与价格依据尚未给定，真实来源采集和目标模型调用均未启动，新颖性也未确立。
旧人工候选筛选的停止裁决继续有效；已看过的任务不重新作为确认集。

## 已知结果

- ScienceWorld：headroom 108 集完成（weak/mid/strong 各 36 集）；weak 档三次重复复现另跑 108 集，0 基础设施错误。预注册主结局 egab−baseline +9.75（3 胜 9 平 0 负，k=3，精确 p=0.25）判定 not_replicated；egab−raw +15.06（6/6/0，p=0.031）复现。复现后的 baseline headroom 为 11.7，原单次实验为 27.4，原 weak 估计被偏低的 baseline 抽样抬高。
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
本轮完成论文工作稿、实验设计、既有结果复算、首轮执行准备和来源提取链路修正。
原生回归使用旧任务、临时环境与固定响应，不计为新的经验收益实验。
