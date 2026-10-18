# 先验适用边界核验：原生评分接受明显错误公式

2026-10-10。对SkillsBench固定commit `9a1f4dd5f7659f75707435da3ce854b6e48321d1`的`powerlifting-coef-calc`做了三份离线反例核验，**没有调用模型**。结论是：这个任务暂时不能用于研究先验材料的有效性，因为它的native scorer没有验证提交工作表中的实际分数。

任务公开技能明确要求DOTS按性别选择不同系数，并对男女使用不同体重clamp边界。原始输入有20名运动员，男性10、女性10。独立参考实现按公开技能公式计算，全部20条与原gold在0.01容差内一致。

我生成了三份结构完全相同的工作簿：

| 变体 | H列公式 | 原生pytest | 独立公式核验 |
| --- | --- | ---: | ---: |
| correct | 男/女分别使用公开系数和边界 | 11/11通过 | 20/20正确 |
| male-for-all | 男性系数和边界用于男女 | 11/11通过 | 10条错误，全部为女性 |
| zero-for-all | 所有行返回0 | 11/11通过 | 20条错误 |

三份工作簿均保留原始Data表、Dots身份字段、行数和列结构；G列仍是`SUM(D:F)`公式，H列仍是包含`ROUND`和`IF`的Excel公式。公式缓存用受限解释器写入，以排除未重算工作簿的影响。`male-for-all`的女性分数示例：原参考值250.687，提交值181.092；`zero-for-all`的首条男性记录参考值412.225，提交值0。所有错误变体仍通过官方测试。

缺陷来自评分源码本身：结构测试只确认前两行含公式、`ROUND`和`IF`；准确性测试从Data表重新计算DOTS，再和gold比较，没有读取Dots表H列的公式结果。因此测试证明的是“输入数据加测试内公式”，不是“agent提交的公式正确”。这也解释了为什么把条件错误写进输出后仍显示全通过。

## 对当前研究的影响

这不是agent实验结果，也不证明模型会自然丢失性别条件。它是一项评分有效性反例：如果直接在此任务上比较无先验、通用提示和领域规则，native成功率会把至少两种明显错误当作成功，任何先验增益或危害结论都不可信。

因此停止在此任务上调用模型。后续若继续，应先修复或另写一个读取提交H列缓存/公式语义的评分器，并独立确认公式条件；修复后的分数不能与原SkillsBench官方成功率混合。更优先的候选仍是有明确适用条件、且评分确实读取被评对象的任务。不能把本次三份人工构造工作簿的差异包装成自然agent误用率。

固定协议：[scope-boundary-verifier-protocol-20261010.md](scope-boundary-verifier-protocol-20261010.md)。复核材料：[preflight](../artifacts/scope-boundary-verifier-20261010-final/preflight.json)、[汇总](../artifacts/scope-boundary-verifier-20261010-final/summary.json)、[correct结果](../artifacts/scope-boundary-verifier-20261010-final/runs/correct/result.json)、[male-for-all结果](../artifacts/scope-boundary-verifier-20261010-final/runs/male-for-all/result.json)、[zero-for-all结果](../artifacts/scope-boundary-verifier-20261010-final/runs/zero-for-all/result.json)、[审计脚本](../scripts/audit_scope_boundary_verifier.py)。使用`openpyxl3.1.5`、`polars1.34.0`、`fastexcel0.16.0`、`pytest8.4.1`；公开参数与gold的20条匹配、三份native测试及独立公式核验均已记录。
