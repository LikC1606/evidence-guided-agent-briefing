# 十代理共同设计：讨论、原型与证据

2026-11-11。总判断见[研究方向综合稿](../../paper/collaborative-frontier-20261111.md)和[P10联合决定](p10-synthesis/joint-decision.md)。优先做B宿主静默修复的自然实证与A证据支持编译资格；D合成新增关系、C取证机会消失等待数据准入。本轮没有新算法或完整任务收益成立的结论。

十位真实参与者分批工作，最多三个子代理同时运行。代理互相发出具体质疑并回应，P01–P03又在后续原型和文献完成后恢复复议。[交流索引](shared/discussion-index.json)记录152条发送/接收摘要、39个有向同行关系，每人至少联系两位同行。摘要含双方回记，不能当152条唯一消息；索引也不独立证明工具送达或研究质量。

## 十位参与者及修订

| 参与者 | 责任 | 主要交付 |
| --- | --- | --- |
| P01 | 记忆与依赖种子，合并到A | [初稿](p01-memory/proposal.md)、[修订](p01-memory/revision.md)、[最终复议](p01-memory/final-review.md)、[消息](p01-memory/messages.jsonl) |
| P02 | 协作实际检验与因果边界 | [初稿](p02-coordination/proposal.md)、[修订](p02-coordination/revision.md)、[最终复议](p02-coordination/final-review.md)、[消息](p02-coordination/messages.jsonl) |
| P03 | 统计语义与原题约束 | [初稿](p03-semantics/proposal.md)、[修订](p03-semantics/revision.md)、[最终复议](p03-semantics/final-review.md)、[消息](p03-semantics/messages.jsonl) |
| P04 | 宿主动作与原生重放 | [修订](p04-tool_evolution/revision.md)、[来源](p04-tool_evolution/sources.md)、[候选](p04-tool_evolution/candidate.json)、[命令](p04-tool_evolution/commands.md) |
| P05 | 取证机会与调度 | [修订](p05-information/revision.md)、[来源](p05-information/sources.md)、[候选](p05-information/candidate.json)、[结果](p05-information/result.json) |
| P06 | 合成新增关系 | [修订](p06-verification/revision.md)、[来源](p06-verification/sources.md)、[候选](p06-verification/candidate.json)、[结果](p06-verification/probe-result.json) |
| P07 | 自然队列与后续审查 | [修订](p07-natural_evaluation/revision.md)、[来源](p07-natural_evaluation/sources.md)、[公开87配对](p07-natural_evaluation/public-pairs.json)、[单人29对范围审查](p07-natural_evaluation/manual-review.json) |
| P08 | 有限编译及消费者原型 | [修订](p08-algorithm/revision.md)、[来源](p08-algorithm/sources.md)、[候选](p08-algorithm/candidate.json)、[两项运行命令](p08-algorithm/commands.md) |
| P09 | 最近方法操作矩阵 | [修订矩阵](p09-prior_art/revision.md)、[来源](p09-prior_art/sources.md)、[候选](p09-prior_art/candidate.json)、[消息](p09-prior_art/messages.jsonl) |
| P10 | 共同收敛与资源规格 | [联合决定](p10-synthesis/joint-decision.md)、[修订](p10-synthesis/revision.md)、[候选](p10-synthesis/candidate.json)、[消息](p10-synthesis/messages.jsonl) |

各目录另保留 `proposal.md`、`candidate.json`、`sources.md` 与交流摘要。首轮候选状态是当时快照，最终选择以联合决定及复议为准。E/I/?分别表示原文或回执直接证据、推断、未验证；完整论文缓存未随包分发。

## 实际检查及其边界

- **自然审计**：同一已暴露开发冻结40题、87次新交付建议与下一receipt。机械分类40文字计划/27匹配某条建议SQL/16不同SQL/4下一步ANSWER，不是错误率或独立样本。29对单人诊断与4条后续审查分开保存，未读取隐藏答案或任务评分。
- **原生入口**：三历史状态、7次唯一reset、34动作，prefix全匹配。健康alias一致；两个直接提案非法，不能当两个合法策略对比。已跑第三臂是identity阻断，同动作披露及actor续跑仍未跑。
- **有限后端**：P05五个有限例被普通action-partition cover/优化静态规划解释；P06五个SQLite例被普通lazy键检查逐例追平。它们均为作者构造例，不是自然任务收益。
- **自动编译原型**：q18有限诊断编译、q25消费者字面量提取可运行；跨domain与大小写错误不关闭检验，健康收窄可给正面见证。只有一条作者SQLite聚合实际执行；未运行原数据库或任务续跑。传统后端覆盖是逻辑分析，没有独立方法比较成绩。

## 可移植离线复核

在仓库根目录执行：

```sh
/usr/bin/python3 -I -B artifacts/collaborative-frontier-20261111/shared/verify_public.py \
  --output /tmp/egab-collaborative-frontier-check.json
```

该入口只用标准库，运行P05、P06、P07及P08两项，共五个公开CPU入口，逐字节对照结果；另核对公开投影字段、q18数值见证、原生fixture身份与重放计数、Python语法。[根代理复核结果](shared/public-verification.json)保留实际范围。它不重新执行ALFWorld，也不提供独立语义标注或任务效果复现。

原生CPU执行的环境镜像、game文件与运行依赖仍在外部，见[P04命令](p04-tool_evolution/commands.md)。P02初版probe和从完整源JSON重新提取P07配对需要外部源；公开投影回放不需要这些源。各lane自己的verification/manifest记录当时文件身份，最终归档身份以[总清单](evidence-manifest.json)为准。

[共同合同](shared/contract.md)、[花名册](shared/roster.json)、[最终状态](shared/status.json)、[根代理原文定位](shared/root-sources.md)与阶段交接均保留。第三批曾遇调研代理服务502，已从文件恢复完成；该中断不记为算法或环境失败。

本包不含第三方论文全文、模型权重、原始完整数据库、隐藏评分或生产凭据。本轮新增benchmark模型评测/训练/生产SQL为0；调研代理本身不计入实验模型调用账本。原型未接入生产EGAB，既有正式成绩保持其原冻结范围。
