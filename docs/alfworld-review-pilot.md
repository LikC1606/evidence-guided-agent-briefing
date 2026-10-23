# ALFWorld 即时决策复查开发实验

日期：2026-10-22。系统和组件名称见[系统说明](system.md)。

本轮的 6/12 属于**即时决策复查（ALFWorld 独立适配）**，此前将其简称为“EGAB”的表述范围过大。它没有接入 EGAB 历史经验构建、检索或交付链路，不能作为 EGAB 历史经验或完整系统的测试成绩。

相关论文为 [SAG: Selective Critique for Cost-Aware LLM Agents in Long-Horizon Decision Making](https://arxiv.org/abs/2610.07335v1)，benchmark 为 [ALFWorld](https://github.com/alfworld/alfworld)。从官方 `valid_seen` 开发集按固定路径哈希选择六类任务、每类两个，共 12 个任务。

三组共用固定权重的 `Qwen/Qwen2.5-7B-Instruct`、作者原始两条 few-shot、任务初始观察、宿主动作处理和预算。共同 few-shot 是基线提示的一部分；复查组没有额外的 EGAB 来源经验。各组关闭在线 SFT 和成功轨迹示例累积。

主对照为 SAG 冻结推理策略与即时复查，12 任务 × 两组，共 24 集，交错运行。查看部分回执后，再对同一批全部任务顺序运行 12 集无反馈 ReAct；它属于事后开发诊断。36 集均已完成并通过保存回执的一致性校验。

| 展示名称 | 历史原始 ID | 成功数 | 每集平均生成调用 |
| --- | --- | ---: | ---: |
| 无反馈 ReAct（事后诊断） | `react_frozen` | 9/12 | 18.75 |
| SAG 冻结推理策略 | `sag_frozen` | 9/12 | 22.9167 |
| 即时决策复查（ALFWorld 独立适配） | `egab_review` | 6/12 | 33.0833 |

原始 ID `egab_review` 保留在冻结计划和回执中，用于证据对应；不再把它作为展示系统名。这轮没有观察到该复查适配的成功率收益，生成调用也更多。即时复查对 SAG、对无反馈 ReAct 的成对 exact McNemar 双侧 p 均为 0.375，不能据此确认优劣或等效。

复查由实验脚本内独立定义的 `DecisionReview` 执行，没有导入主仓库 EGAB 或 `reviewg` 包。输入是当前任务与本集已执行动作、观察、拟动作及合法动作；生成最多 60 词的瞬时 note，让 actor 重问一次后决定动作，note 不进入持久历史。

ALFWorld 在 `put/move/drop/use` 动作前或距上次复查达到八次决策时触发，两种情况均在当轮重问。ALFWorld 只有终态二元奖励，这个 interval 不表示观测到了分数停滞。原 `reviewg` 原型按可见分数未提升触发停滞反馈，并把停滞 note 放到下一轮；因此本轮是独立适配，不能称原型原样复用。

样本只有 12 个开发任务、每组一次；共同后端也经历开发调整。本轮是冻结模型的推理策略比较，未复现 SAG 的完整在线学习协议，也不是官方 134 个 `valid_unseen` 任务的正式成绩。复查出现了把正确放置动作改成继续检查的失败案例；该诊断不构成对 EGAB 经验机制的否定或证明。

可复核证据保留在主仓库同级的 `egab-core-research-20261016/`；下列路径以该目录为根。原始回执、冻结计划和分析 JSON 保留原字节；报告已修正展示名称，并保存修正前的版本：

- 实际运行与复查实现：`benchmark-selection-20261022/run_pilot.py`，`DecisionReview` 与 `run`。
- 完整结果、逐任务成败与成本：`benchmark-selection-20261022/result.md`。
- 冻结范围与开发调整：`benchmark-selection-20261022/selection.md`、同目录的 `pilot-plan.json` 与 `validation.md`。
- 原始回执：`benchmark-selection-20261022/run-pilot/` 与同目录的 `run-actor-sanity/`。
- 原型触发与交付实现：`reviewg-system/src/reviewg/policy.py` 与同目录的 `agent.py`。
