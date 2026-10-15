# EGAB 先验有效性综合分析

本报告只分析已经完整结束的冻结实验。此前启动的三臂接口契约实验在 `4/30` 个请求后中断，不纳入任何统计或结论。

## 证据概览

| 实验 | 条件 | validated recovery |
|---|---|---:|
| Stokes 根因先验 | N / P / R | `1/6` / `1/6` / `6/6` |
| Stokes 固定预算消融 | N / B / D / R | `0/6` / `6/6` / `0/6` / `5/6` |
| 跨任务动作/检查消融 | A / AC | `9/10` / `8/10` |

这三组实验共同覆盖四个任务身份和五个冻结失败状态；两个 Stokes 状态属于同一任务。所有实验都使用同一类 held-out relative-L2 门禁，成功程序的误差均远低于各自阈值。

## 结论一：先验有效性来自可执行动作，而不是抽象解释

固定预算实验是最有辨识力的一组。B 只提供环境事实和精确配置 `pc_factor_mat_solver_type='mumps'`，结果为 `6/6`；D 只提供“错误发生在 factorization、早于 sampling”的诊断，结果为 `0/6`。因此，知道失败属于哪一阶段本身没有产生可交付修复；能够直接改哪一行 PETSc 配置才产生了稳定收益。跨任务动作卡 A 也达到 `9/10`，支持同一方向。

更准确的表示不是“增加领域知识”，而是：

```text
失败签名 -> 当前环境可用的精确编辑 -> 可执行交付条件
```

该表示把搜索空间压缩成一个短动作路径。它解释了为什么 B 的平均 completion 约为 `13.8k`，而无先验 N 约为 `24.4k`、诊断 D 为 `24.6k` 且全部触及预算上限。

## 结论二：R 的优势不能归因于根因解释本身

第一组实验中 R 为 `6/6`，N/P 各为 `1/6`，但 N 和 P 的多数请求因返回空对象或达到 completion 上限而没有可评分程序。固定预算实验重复了这个现象：D 六次全部到达 `24,576` token 上限。因此 R 的优势同时包含两部分：提供了环境特定的 MUMPS 动作；让模型停止无约束搜索，生成较短的可执行方案。

现有数据不能估计“在已经生成完整程序的条件下，根因解释本身的纯信息增益”。论文中应把这称为 **operational prior effect**，而不是 information-only causal effect。

## 结论三：泛化检查卡没有显示独立收益

跨任务 A/AC 是检查消融：两组 schema-valid 都是 `10/10`，所有请求都正常停止，validated recovery 分别是 `9/10` 和 `8/10`。配对比较中只有一对不同，其余九对相同。这个结果不支持“通用检查卡提高恢复率”，但也不足以支持“检查卡有害”。

AC 的三个失败是交付契约错误：一次把列表型 `agent_knobs` 当成字典，两次遗漏 runner 要求的 `solver_info.element_degree`。因此检查卡没有解决真正的瓶颈；它没有把输入类型和输出字段写成精确契约。

## 统一机制模型

现有结果把 agent 修复过程分成三层瓶颈：

1. **搜索/预算层**：无动作先验时，模型持续搜索并截断；
2. **干预选择层**：没有环境特定动作时，模型不能稳定选择正确 API 或后端；
3. **交付契约层**：即便动作选对，仍可能因输入类型或输出字段遗漏而被 runner 拒绝。

真正的 PDE 数值误差不是主要瓶颈。一旦 MUMPS/API 修复和输出契约都正确，所有成功程序都得到稳定的高质量 held-out 解。

## 可写入论文的主张

> 对失败驱动的数值 agent，最有效的先验不是更长的领域解释，而是一个环境特定、可执行且契约完整的最短修复路径：失败签名对应到具体编辑，再对应到可验证的交付条件。

该主张比“某种先验帮助 agent”更强，因为它给出了先验的结构假设，并且由动作/诊断消融和跨任务动作实验共同支持。

## 不能声称的内容

- 不能把 `6/6` 对 `0/6` 解释为根因知识的纯因果效应；预算截断严重混杂；
- 不能把 A/AC 的 `9/10` 对 `8/10` 解释为检查卡降低性能；只有一对不一致；
- 不能把这些比例当作 EGAB 的一般成功率；
- 不能声称结果已跨模型、跨 endpoint 或跨非 PDE 任务验证；
- 不能把未完成的三臂接口契约实验计入证据。

## 论文设计建议

论文主问题应收窄为：

> **先验如何把失败证据编译成环境可执行、契约完整、可验证的最短修复路径？**

现有实验已经足以支撑“动作性”和“紧凑性”两个机制结论。接口契约实验可以作为后续工作，不应继续消耗大量模型请求，除非后续只做一个小规模、预注册的 A vs A+精确契约对照，并把契约违规单独作为终点。

## 结果文件

- [根因先验结果](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/stokes-root-cause-prior-results-20261008.md)
- [固定预算消融结果](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/stokes-prior-factorial-results-20261008.md)
- [跨任务动作/检查结果](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/pde-action-checks-cross-task-results-20261008.md)
- [跨任务机器结果](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-action-checks-cross-task-20261008/analysis.json)
