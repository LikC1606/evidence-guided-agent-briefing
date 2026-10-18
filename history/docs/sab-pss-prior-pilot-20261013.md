# ScienceAgentBench：什么先验在 PSS 任务中起作用

**本轮在第 45 题上观察到：明确的库接口知识足以让 DeepSeek 在两次调用预算内完成任务；概念知识组没有完成。完整计分公式和自动检查没有显示额外收益。** 这是单任务的机制诊断，不是已验证的通用方法或论文贡献。

**后续更新：** [原生多轮 self-debug 的新对照](sab-interface-native-pilot-20261013.md)中，PSS 原始组两条新轨迹均成功，分别使用 1、2 次调用；接口组都是 1 次。本报告的 0/2 不能解释为稳定的能力缺失。新增 RRV 任务上，原始组 9、3 次调用失败，接口组均首次通过，给出了接口知识减少修复的跨库线索。

## 对照结果

统一告诉所有条件：数据为 pandas DataFrame，受试者 ID 位于名为 `subject` 的索引，十个 PSS 条目是普通列。每个条件做两条新轨迹，每条严格两次模型调用：初次生成，随后一次错误修复或复核。模型为配置好的 DeepSeek，temperature 0.2、top_p 0.95、每次最多 2000 completion tokens。未复用旧轨迹作为新条件结果。

| 先验条件 | 首次生成：全行数值正确 | 一次复核后：官方通过 | 复核后：全部 13 人数值匹配 | 两条轨迹总 tokens |
|---|---:|---:|---:|---:|
| 原始概念知识＋库推荐 | 0/2 | 0/2 | 0/2 | 6,918 |
| 有来源的完整计分规则 | 2/2 | 2/2 | 2/2 | 10,291 |
| 相同计分规则＋自动检查反馈 | 2/2 | 2/2 | 2/2 | 11,073 |
| 仅补充库输入／输出接口 | 2/2 | 2/2 | 2/2 | 7,452 |

前三组的顺序在生成前随机冻结。接口消融是看到 API 错误后新增的事后诊断，不能作为事先注册的主检验，也不是与前三组交错随机化的实验。两次重复是相同任务上的采样重复，不是两个独立任务；这些比例不能外推成 benchmark 成功率。

## 机制与可支持的判断

原始知识介绍 PSS 的用途并推荐 BioPsyKit，但没有说明如何调用它。统一数据结构说明之后，两条原始组轨迹仍先把可调用的 `pss` 当作模块，修复后又把全部 66 个问卷列传入只接受 10 个 PSS 条目的函数，因列数校验失败停止。最终代码还猜测了错误的返回列名，但这些访问尚未执行，不能计作已发生的第三种错误。

完整规则文本明确了条目选择、反向计分、两个分量及总分。模型据此直接用 pandas 实现评分，两次初次生成均正确。自动检查组的初次生成同样正确，反馈只确认规则通过；**没有发生语义修复，不能宣称自动检查改善 agent。** 两组使用完全相同的初始科学知识文本，均有一次复核机会。

关键消融仅补充公共 API 的可调用形式、输入必须选十个条目、返回列名及索引保留规则，不提供反向计分公式或子量表条目集合。模型两次都直接调用 BioPsyKit 完成任务。这说明完整规则组的收益在本题上并不需要显式提供科学计分公式；库本身已经封装这些计算。接口材料的总 tokens 也低于完整规则材料，但只有一个任务，不能推断普遍的成本优势。

当前最有用的先验候选因此是**能决定下一次工具行动的输入条件和输出接口**。宽泛概念没有补上这些缺口。这里仍存在边界：两次调用是很短的修复预算，原始组在更多修复轮次下可能成功；本轮没有测量它的最终能力上限。

## 来源、评分与环境

计分规则和接口事实来自公开的 [BioPsyKit 0.14.0](https://pypi.org/project/biopsykit/0.14.0/) wheel 中 `questionnaires/questionnaires.py::pss`、`questionnaires/utils.py::_compute_questionnaire_subscales` 和包导出文件。下载文件 SHA256 与 PyPI 元数据一致，保存了原文和哈希。计分 convention 明确假定 0–4，4/5/7/8 条反向计分；来源没有被替换成 SAB gold 程序。

先运行未修改的 SAB verified 参考程序。它通过官方评分，并通过来源规则检查。官方 evaluator 对无表头 CSV 却无条件丢弃第一行，只评 12 位受试者；因此另做生成完成后的全行数值审计。已构造检验：仅把第一人总分加 1，官方仍通过 12/12，来源检查和全行审计均拒绝。这不是修改原评分，而是验证独立审计确实覆盖漏评行。

来源规则检查只读任务输入和生成输出，按两组均已给出的 R1–R6 验证，不访问 gold、参考程序或隐藏阈值。反馈仅报告违背的规则，不输出应得分数。官方 gold 审计只在最终生成结束后执行，结果不进入任何模型提示。

这套检查是手工写的，几乎包含本闭式计分任务的完整求解公式，不能包装成通用的 evidence compiler。它在本轮是诊断工具；没有观察到其独立增益。

复用 SAB 系统提示和代码提取，运行于固定的 Python 3.10 CPU 禁网容器；新增 BioPsyKit 0.14.0 与 pandas 2.2.3，并保留之前的运行环境。参考程序资格检查在新环境完成。控制器采用所有条件相同的两次调用预算，**不是作者最多十次修复的原生 self-debug 复现**。原生实验与代码保留不改。

## 探索记录与停止判断

在统一 schema 前先做了三组各一条轨迹：原始组失败，完整规则／检查组成功，但三组首次执行均失败，检查组没有获得规则失败反馈。这个结果受数据索引和 API 错误混杂，单独保留，没有并入表中的两次重复。

本轮共 11 条轨迹、22 次调用、49,644 tokens：初步探索 6 次、统一 schema 对照 12 次、接口消融 4 次。所有响应均正常结束，没有输出截断或 API 错误。

目前停止增加本题重复与提示变体：完整规则已经饱和，检查没有额外增益，接口消融解释了主要差异。下一步若要推广，应在其他真实任务上检验接口知识是否减少修复调用，并与允许更多修复的原生 agent 比较；不能把本题的 0/2→2/2 写成通用科学推理改善。

## 可复查产物

- [统一 schema 的对照汇总](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/schema-controlled/summary.json)
- [接口消融汇总](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/api-ablation/summary.json)
- [初步探索](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/summary.json)
- [完整规则材料](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/method-evidence.txt)与[接口材料](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/api-evidence.txt)
- [来源记录](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/sources/pss-source.json)
- [漏评行检验](../artifacts/egab-future-work-refresh-20261012/execution/semantic-prior-pilot/checker-sanity/result.json)
- [执行脚本](../scripts/run_sab_pss_prior_pilot.py)

各次 prompt、response、usage、初始与最终代码、执行反馈和官方评分保存在对应 `jobs/<repeat>/<arm>/`。受限 benchmark 数据保留在本地，不重新分发。
