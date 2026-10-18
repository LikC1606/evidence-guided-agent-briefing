# 25 道统计判断题的来源审核（2026-10-10）

## 结果与决定

完成 StatABench 中 A/B test 与多重比较两个主题的全部 25 道判断题审核：**16 题在记录的前提下支持原标签，2 题存在可证明的冲突，7 题未解决**。两处冲突的性质不同：`stata164` 与标准 Bonferroni 结论冲突；`stata180` 的无条件字面断言有反例，但补充独立性／PRDS 前提后原标签可以成立。

这些结果支持先用 **16 道原标签得到支持的题**做一次固定基础诊断，不能直接在全部 25 题上比较提示增益。冲突题和未解决题暂不评分，避免把更正确的推断算成模型错误。16 题仍是助手审核后的开发候选，不是经过独立专家裁决的确认性测试集。

本轮新增模型调用 **0**，没有方法增益或模型错误率结果。使用 8 份来源正文；另取得一份摘要，仅作背景线索。主题选择受此前发现启发，不能把本表的数量推广为 StatABench 或自然统计任务中的错误率。原始问题、标签、来源字段及此前结果均未改写。

## 逐题结果

“支持”均受逐题前提约束；“未解决”不等于标签错误。完整问题和具体依据保存在[逐题审核数据](../artifacts/statistical-claim-audit-20261010/question-audit.json)。

| 题号 | 原标签 | 审核 | 关键依据或限制 |
|---|---|---|---|
| stata55 | False | 支持 | 合适的 CUPED 调整可保持均值差无偏并降低方差；不是任何拟合方式均无偏 |
| stata56 | True | 未解决 | Type-I error 是零假设下概念，题末追加非零效应与样本数条件；未取得足以裁决整体命题的正文 |
| stata57 | False | 支持 | 阻塞可减少预测性 nuisance factor 引入的误差，绝对否定功效改善不成立 |
| stata59 | False | 支持 | 20 个独立真实零假设、α=.1 时，至少一次误报概率为 87.84%，不是 64% |
| stata62 | False | 支持 | 短观察期不必使同期随机化均值差有偏；长期外推是另一问题 |
| stata161 | True | 支持 | FDR≤FWER，属于弱意义的约束关系；全零假设时相等 |
| stata162 | True | 未解决 | BH 对 Bonferroni 的比较与泛指所有 FDR/FWER 方法不同；泛化有反例 |
| stata163 | Yes | 未解决 | 同一 p 值先写 .03 后写 .01；前者的 BH 判定还依赖后续排序值 |
| stata164 | False | 冲突 | 有效单项检验下 Bonferroni 的并集界不要求独立性，标准答案应为 True |
| stata165 | True | 支持 | Holm 弱支配 Bonferroni；允许拒绝集相同 |
| stata166 | False | 支持 | PRDS 是正回归依赖，原题写成 negative，不满足所述保证 |
| stata167 | True | 未解决 | 独立、连续、有效不必等于精确均匀 p 值；不足以保证 FDR 恰好为 q |
| stata169 | True | 支持 | Storey 原文明确 pFDR 条件于至少一次拒绝 |
| stata171 | True | 支持 | cherry 对选择集合内真零假设数给同时置信界；这里的 false 指误发现 |
| stata172 | True | 支持 | 按标准 BY 将水平除以调和因子 c(m)，可处理任意依赖 |
| stata173 | True | 未解决 | 独立统计量本身不足以推出 FDR 恰好为 q，缺少精确 p 值等条件 |
| stata174 | True | 支持 | 在零／备择两组混合模型中，local fdr 有条件后验解释 |
| stata175 | True | 未解决 | BY 对 BH 的弱支配关系不等于每个场景功效都严格更低 |
| stata176 | True | 支持 | FDR 控制期望 FDP，不保证每次实验实现的 FDP 都不超过 q |
| stata177 | True | 支持 | 两组模型下 local fdr(z)=Pr(H0\|z)；与 stata174 近重复 |
| stata179 | False | 支持 | 标准 BY 不需要输入精确相关结构 |
| stata180 | True | 字面范围冲突 | 无独立／PRDS 前提时 FDR≤q·π0 有反例；补充前提可成立 |
| stata181 | False | 支持 | Hochberg 在独立或规定的非负关联条件下有效 |
| stata182 | True | 支持 | Westfall–Young 共同置换使用联合统计量分布，反映依赖；需相应有效性条件 |
| stata183 | True | 未解决 | 已读文档未直接给出对 Holm 的统一功效比较证明，保留待核查 |

`stata167/173` 和 `stata174/177` 分别近重复。不能把每题都当成独立的机制证据，也不应因重复概念获得更多正确数而高估覆盖。

## 最小数学核查

**Bonferroni：保留上一轮结论。** 对 m=120 个有效单项检验，真零假设集合 I₀ 满足：

\[
P(\text{至少一次误拒绝})
\leq \sum_{i\in I_0}P(p_i\leq\alpha/120)
\leq |I_0|\alpha/120\leq\alpha.
\]

独立性没有出现在推导中。R 官方文档把 Bonferroni 列入控制 FWER 的方法，支持这一标准解释。[1]

**BH：新验证的无条件范围反例。** 设两个零假设都真，q=.05，U 在 [0,1] 均匀，p₁=U。令 p₂ 将 [0,q/2) 与 [q,3q/2) 两个等长区间交换，其他部分保持不动：

| U 的区间 | p₂ |
|---|---|
| [0,q/2) | U+q |
| [q/2,q) | U |
| [q,3q/2) | U−q |
| [3q/2,1] | U |

p₁、p₂ 的边际分布都精确均匀，但相互依赖。BH 在前三段发生拒绝，故全零假设下 FDR=FWER=3q/2=.075，超过 q·π₀=.05。该反例否定 `stata180` 未限制依赖结构的字面命题；**不否定独立或 PRDS 下的 BH 界**。SciPy 官方文档明确给出这些依赖前提。[2]

**歧义只用于排除，不强行改标签。**

- `stata162`：m=2、q=.05、p=(.022,.9)，Bonferroni 拒绝第一项，BY 不拒绝。这否定“所有 FDR 方法始终更宽松”，但不否定同水平 BH 对 Bonferroni 的拒绝集包含关系。
- `stata163`：排第二的 .01 满足 BH 阈值 .01；排第二的 .03 可以因后续排序值不同而被拒绝或不被拒绝。脚本保留三个具体向量。
- `stata175`：两个独立备择 p 值均位于 (0,.001)、q=.05 时，BH 与 BY 的功效均为 1。弱意义上的“不更高”与严格“更低”不能混用。
- `stata167/173`：独立 Uᵢ~Uniform(0,1)，取 pᵢ=(1+Uᵢ)/2。它们连续且有效，因为 P(pᵢ≤t)≤t，但 q=.05 时 BH 不拒绝，FDR=0。题目可能默认精确检验，故保留未解决。

上述是数学构造，不是采样得到的模型失败。检查使用有理数阈值和区间长度；结果在[反例记录](../artifacts/statistical-claim-audit-20261010/counterexamples.json)。

## 证据与复现边界

逐题数据区分来源正文直接支持（E）、基于明确前提的推导（I）、尚未核验（?）。来源注册表保留实际读取 URL、原始文件哈希、定位和已验证摘录；原始 404 题快照哈希也保留。

已完成两项针对性检查：反例计算通过；25 条记录覆盖、原标签保留、来源哈希和摘录对应检查通过。未运行项目全量测试，没有导入作者评分模块、执行外部代码或调用模型裁判。可复现命令：

```bash
python artifacts/statistical-claim-audit-20261010/check_counterexamples.py
python artifacts/statistical-claim-audit-20261010/audit_questions.py
```

部分原论文地址无法取得正文，Project Euclid 的 HTTP 200 返回访问拦截页，不作为论文证据。相关失败保存在本轮资料目录；`stata169` 改用实际读到的 Storey 与 Tibshirani 正文 Appendix Remark A，而非搜索摘要。[3]

## 下一次实验的范围

只对上述 16 道候选做一次固定基础提示诊断，先看是否出现有来源支持的推断错误。首轮不增加多个提示或模型，不使用冲突和未解决题制造低基线。若全部正确，停止在这套题上开发提示；若发现明确错误，再固定题目和证据，比较证据提供前后的行为。观察到的错误仍是开发信号，不用于确认性增益结论。

本轮支持的研究问题进一步缩小为：**统计规则的适用条件和量词，是否比一般知识提示更能帮助模型校验推断？** 数据是否足够难、证据是否有额外收益，尚待这一次基础诊断；当前没有完整论文贡献证据。

## 正文来源

1. [R 官方 p.adjust](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html)，Details：Bonferroni、Holm、BY 及 Hochberg/Hommel 的有效性条件。
2. [SciPy 官方 false_discovery_control](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.false_discovery_control.html)，定义与 Notes：FDR、独立／正回归依赖、q·m₀/m。
3. [Storey 与 Tibshirani：Statistical significance for genomewide studies](https://pmc.ncbi.nlm.nih.gov/articles/PMC170937/)，Appendix Remark A：pFDR 条件定义。
4. [CUPED 作者论文](https://exp-platform.com/Documents/2013-02-CUPED-ImprovingSensitivityOfControlledExperiments.pdf)，§3.2，公式 (4)–(5) 及无偏条件。
5. [NIST 随机阻塞设计](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm)，Blocking used for nuisance factors that can be controlled。
6. [qvalue 官方手册](https://bioconductor.org/packages/release/bioc/manuals/qvalue/man/qvalue.pdf)，第 1、7 页：局部 FDR 后验解释。
7. [cherry 官方手册](https://cran.r-project.org/web/packages/cherry/cherry.pdf)，第 1、16–17 页：同时置信界与 Pick。
8. [multtest 官方手册](https://bioconductor.org/packages/release/bioc/manuals/multtest/man/multtest.pdf)，第 33–35 页 mt.maxT，第 51–52 页有效性条件。

[Always Valid Inference 摘要](https://arxiv.org/abs/1512.04922)只作 `stata56` 的背景线索，没有用于关闭该题的审核。
