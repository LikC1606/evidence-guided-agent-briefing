# 公开统计评测筛选与核查（2026-10-10）

## 本轮结论

两项候选中，**保留 StatABench 的统计断言题作为有条件候选**。A/B test 与多重比较两个主题有 25 道判断题，均不需要数据文件或工具执行。但已发现一处评分代码缺陷和一处标准统计定义下的参考标签冲突，不能直接用原始分数衡量正确性。

本轮完成候选筛选、离线评分复现和一个来源支持的标签核查，新增模型调用为 **0**。两项发现尚不足以构成论文，也没有证明证据提示有效。此前临床实验和固定审核结果保持冻结。

## 两项候选的实际任务

| 候选 | 公开数据与评价 | 与当前问题的关系 | 决定 |
|---|---|---|---|
| StatQA | mini 集 1,163 题；相关列与全部适用方法的集合完全匹配 | 方法选择任务；原论文已测试统计领域知识提示 | 不重复一般知识提示方案 |
| StatABench / Stat-Closed | 404 题：选择 58、判断 104、数值 6、其他 236；封闭答案直接匹配，其他形式使用模型裁判 | 有前提与统计断言题；部分可单轮运行，但概念题不等于临床证据解释 | 保留有限题集，先审核参考依据 |

StatQA §3.1 给模型列名、行数、数据类型与正态性，要求选择列和适用方法，并已测试 domain knowledge 提示。[1] 作者的统计知识提示代码还带一个示例，但已有 one-shot 对照，不能仅据此称其实验混杂。

StatABench 两个相关主题共 50 题：选择 8、判断 25、数值 1、其他 16。前 33 题全部 `dataset=0, code=0`。下一步只取其中 25 道判断题做来源审核，控制任务和评分复杂度。

StatABench §3.2 的 modify-and-verify 流程按旧模型答题结果改写、筛选题目；不能把这些题上的错误比例解释为自然统计问题中的错误率。§3.4 区分直接匹配与模型裁判。[2] 完整工具框架的历史成绩也不能预测当前模型在此子集上的表现。

## 发现一：相反的规范答案被评分器接受

作者 `compare_decision` 使用子串匹配：[3]

```python
if ground_str in response_str:
    return True, ""
```

复现作者的 `extract_answer → extract_decision → compare_results → compare_decision` 路径：`The answer is independent` 被提取为 `independent`；参考为 `dependent` 时，返回正确。

离线复现只执行四个已检查的函数定义，没有导入完整模块、读取凭据或调用模型裁判。对六种规范 token（Yes、No、True、False、dependent、independent）的 36 个有序组合，以规范 token 相等为契约检查：

- 唯一错误放行是 `dependent → independent`；反向被拒绝，相同 token 均通过。
- 按作者规则选择参考字段，实际 404 条记录中只有 `stata100` 使用判断标签 `dependent`；另两题为 `independent`。
- 这是相对于参考标签的评分错误，**不同时证明 `stata100` 标签本身正确**；其统计内容尚未审核。

若每题等权、每题一个答案、标签不变，且只考虑这一规范 token 碰撞，分数变化最多是全套 **1/404 = 0.2475 个百分点**，或判断子集 **1/104 = 0.9615 个百分点**。这是条件上限，不是实测影响。该题属于生存分析，不在下一步的 25 题子集中。

作者 README 所举 `data/result` 路径本次访问返回 404。本轮没有取得可重评分输出，不能断言其他位置不存在输出或作者排名发生变化。

复现命令：

```bash
python artifacts/statistical-evidence-feasibility-20261010/audit_closed_scoring.py
```

[脚本](../artifacts/statistical-evidence-feasibility-20261010/audit_closed_scoring.py)与[逐项结果](../artifacts/statistical-evidence-feasibility-20261010/closed-scoring-audit.json)保留源文件 SHA256、36 个输入和实际标签覆盖。原始文件未修改。

## 发现二：Bonferroni 题的参考标签与标准结论冲突

`stata164` 问：120 个假设使用 Bonferroni，是否能将至少一次第一类错误的概率控制在 α 以内，而不依赖检验间的独立性结构。原始参考答案为 **False**，`reference` 字段为 `Gemini`。[4]

在标准的有效单项检验前提下，命题成立。设真零假设集合为 I₀，各项在阈值 α/120 下满足第一类错误概率不超过 α/120。由并集界：

\[
\operatorname{FWER}
=P\left(\bigcup_{i\in I_0}\{p_i\leq\alpha/120\}\right)
\leq\sum_{i\in I_0}P(p_i\leq\alpha/120)
\leq |I_0|\alpha/120\leq\alpha.
\]

推导不使用独立性。R 官方 `p.adjust` 文档说明 Bonferroni 将 p 值乘以比较数，并将其列入提供 strong control of the family-wise error rate 的方法。[5] 不要求独立性不等于不要求有效单项检验；题目没有给出无效 p 值等例外，因此原标签与标准定义下的结论冲突。

这是助手的数学与来源审核，尚无独立专家复核。保留原始标签，不静默改写数据，不推广为错误率，也不将原因归给 Gemini 或题目改写流程。

## 下一步的边界

值得核查的问题是：**可验证的统计规则证据，能否帮助模型识别断言中的前提、量词和错误控制目标？** 目前只有候选材料，没有方法收益证据。

先审核两个主题全部 25 道判断题，每题保留原标签，另记录来源、适用前提及“支持／冲突／未解决”。这是受已发现案例启发的主题子集，不是代表性随机抽样。`stata162` 的“始终更不保守”和 `stata163` 的数值不一致只作待核查问题，不计为已确认错误。

参考答案可核查后再冻结可评价题集，做一次固定基础模型诊断。没有可重复推断错误就停止；若有，再比较无证据与来源明确的规则证据，并分别报告原标签分数和经来源核查的判断。当前不把单个评分 bug 升格为完整论文主线。

## 主要来源

1. [StatQA 论文](https://arxiv.org/pdf/2406.07815)，§3.1；[冻结版本数据](https://raw.githubusercontent.com/HKUSTDial/StatQA/3d5f6b5b6926600dc952f39d79dfdef82999aeeb/StatQA/mini-StatQA.json)。
2. [StatABench 论文](https://arxiv.org/html/2606.22977v1)，§3.2、§3.4；[作者仓库](https://github.com/youxin01/StatABench)。
3. [作者评分实现](https://raw.githubusercontent.com/youxin01/StatABench/main/evaluation/eval_utils.py)，本地快照第 48、124、182 行。
4. [作者封闭题数据](https://raw.githubusercontent.com/youxin01/StatABench/main/data/stat-closed.json)，`stata164`。
5. [R 官方 p.adjust 文档](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html)，Details。原始 HTML、正文、URL 和哈希均在[资料目录](../artifacts/statistical-evidence-feasibility-20261010/)。
