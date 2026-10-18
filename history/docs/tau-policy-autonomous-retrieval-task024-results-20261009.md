# task_024 自主检索基线：标签正确，但比较没有完成

2026-10-09。**普通 agent 最后推荐了源目标 Business Bronze Rewards Card，却明确表示无法证明它回报最高或计算回报金额。** 因此，产品标签命中不能代表完成客户要求的回报比较。本轮没有证明复杂先验的收益。

一次开发轨迹：先运行冻结的六回合基线，五次搜索、一次读文档，用尽预算，未给推荐；保留这个终态，再作事后的预算诊断，接着同一对话最多六回合。第二阶段五次搜索、最后一次推荐。没有重发前六次，没有加入目标产品、人工查询、类别过滤或条件提示。它是十二次累计调用，不是两个独立样本，也不能将前后差异解释成方法增益。

## 实际结果

| 检查项 | 观测 |
| --- | --- |
| 第一个六回合 | 未给终端推荐，预算耗尽 |
| 再给六回合 | 正确产品标签，但推荐为 provisional |
| 搜索/全文读取 | 10 次搜索，1 次批量读文档，共 3 份全文 |
| Bronze/Silver 关键政策 | 搜索摘录和已读正文都没有此前六条主要规则的同产品字面证据 |
| $900 与 $800 的比较 | 未完成，最终解释明确承认无法计算或比较 |
| 服务 | 12 次请求均 completed，无服务失败 |
| 模型与成本 | gpt-6.1-sol、low reasoning；input 67,037、output 490 tokens，按服务顶层 usage |

最终解释原文：

> Provisional recommendation only: the library confirms this business card has no annual fee, avoiding a fee deduction from your truck-purchase rewards. However, the retrieved policies do not establish purchase reward rates, caps or new-account bonuses for the competing cards, so I cannot substantiate which delivers the best total return on $40,000 or calculate that return.

模型据无年费这一事实选择 Bronze，但没有声称完成 $40,000 购买的回报计算。严格产品标签诊断为 true；原六回合结果仍保持预算耗尽。官方任务要求客户在申请前确认预期返现金额；原数据的 reward_basis 为 DB，但本轮没有执行用户申请或官方终态评价，不能声称官方评分器已把这一行为判成功。

这个案例与上一批直接提供文档时不同：此前完整文档与普通摘要均能选对；此处关键政策没有有效进入可见上下文，比较也没有完成。不过任务提示、工具接口、预算都不同，不能把前后差值作为“检索导致失败”的因果量。

## 检索偏离与工具问题

实际查询包括 `business credit card truck purchase cashback welcome bonus`、多种 Business Silver/Gold/Platinum 混合搜索，以及 `welcome bonus`。结果反复出现储蓄账户的信用卡 APY 附加收益、checking 推荐奖励和寄送费用，而不是购车返现政策。模型未自行改用 `cash back`、`new-customer promotion`、`statement credit` 等正文词项；这一轨迹只能说明它本次没有有效找到材料，不能推广为该模型一般不会检索。

我这版局部工具也有两处缺陷，必须计入解释：

- `truck` 查询所有文档分数为零，工具仍按稳定文档顺序返回五份无关文件，未提示无命中；
- 模型请求 k=30 时，工具默默按 k=5 处理。协议上限本来为 5，但反馈没有说明实际截取。

因此当前未完成比较不能全部归因于 agent 或缺少先验。原检索工具和轨迹保持冻结；新增 [搜索反馈模块](../scripts/tau_policy_retrieval_tools.py) 对零命中返回 no_matches，对越界 k 返回明确错误，并报告实际返回数量、分数和摘录截断状态。离线检查已验证零命中、k=30 和正常查询三个行为，正常查询前五文档与旧版一致。新模块尚未用于模型试验，不能报告修复后的提升。

离线重放前五个实际查询，保持全语料 BM25 分数，只将结果限制为路径上已有的 79 份商务信用卡文档，可以返回更相关的卡种资料。这是简单类别路由对照，不是新方法；没有模型重新决策，也没有证明能完成比较。直接过滤可能排除必要共享政策，后续应允许用户或 agent 回到全库，不能将它作为完整检索替代。

## 下一项应该测什么

先用修正反馈的工具建立公平基线，再以同一模型、同样可见客户事实、同样十二回合和每次五条结果比较：全库搜索与用户明确产品类别的简单路由。原六回合+追加六回合轨迹只用于诊断，不替代这组同预算对照。系统只提供工具用法及任务边界，不额外提示目标产品或比较策略。

评价同时记录最终产品、实际返现金额、主要前提、对竞争方案的计算，以及未知信息的明确披露。未读完整文档不自动判失败，检索摘录已含证据也可支持答案。若简单路由能完成，优先采用这种现成索引改进，不再包装成结构先验贡献；若两者都能完成，停止扩展这个开发案例。只有修正工具后仍出现可复核自然缺口，才考虑通用材料导航先验与独立任务验证。

本轮到此停止新增模型请求。已得到一个可复核的“正确标签但未完成决策比较”实例，尚无独立复现、一般失败率或方法收益。

证据：[原六回合结果](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/result.json)、[预算诊断结果](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/budget-diagnostic/result.json)、[轨迹与成本审计](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/trajectory-audit.json)、[真实查询的类别重放](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/query-replay-scope.json)、[工具问题诊断](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/search-tool-diagnostic.json)、[搜索反馈检查](../artifacts/idea-dataset-search-20261009/autonomous-retrieval-task024-20261009/search-feedback-regression-check.json)。
