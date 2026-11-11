# 第二轮十代理创新筛选归档

日期2026-11-11；起点仓库`56a1520`。这是新增十个独立方向的文献与可行性筛查，承接[第一轮](../novelty-ten-20261111/README.md)。
[综合结论与优先级](../../paper/novelty-discovery-ten-r2-20261111.md)区分真实记录、推断和待测假说；没有新增任务收益或训练结果。

| 方向 | 报告 | 原始方法与结构化决定 |
| --- | --- | --- |
| B01 负面搜索经验 | [报告](b01-negative-evidence/report.md) | [来源](b01-negative-evidence/sources.md)、[候选](b01-negative-evidence/candidate.json) |
| B02 异步建议 | [报告](b02-asynchronous/report.md) | [来源](b02-asynchronous/sources.md)、[候选](b02-asynchronous/candidate.json) |
| B03 目标恢复与执行归因 | [报告](b03-goal-drift/report.md) | [来源](b03-goal-drift/sources.md)、[候选](b03-goal-drift/candidate.json) |
| B04 同信息能力互补 | [报告](b04-complementarity/report.md) | [来源](b04-complementarity/sources.md)、[候选](b04-complementarity/candidate.json) |
| B05 经验选择偏差 | [报告](b05-selection-bias/report.md) | [来源](b05-selection-bias/sources.md)、[候选](b05-selection-bias/candidate.json) |
| B06 弱验证与错误归属 | [报告](b06-weak-verifiers/report.md) | [来源](b06-weak-verifiers/sources.md)、[候选](b06-weak-verifiers/candidate.json) |
| B07 记忆写入对旧查询的影响 | [报告](b07-bank-interference/report.md) | [来源](b07-bank-interference/sources.md)、[候选](b07-bank-interference/candidate.json) |
| B08 经验内化与撤回 | [报告](b08-internalization/report.md) | [来源](b08-internalization/sources.md)、[候选](b08-internalization/candidate.json) |
| B09 协作贡献归因 | [报告](b09-credit/report.md) | [来源](b09-credit/sources.md)、[候选](b09-credit/candidate.json) |
| B10 SQL测量失真 | [报告](b10-database-discovery/report.md) | [来源](b10-database-discovery/sources.md)、[候选](b10-database-discovery/candidate.json) |

[十项机器汇总](candidate-summary.json)、[文件身份清单](manifest.json)、[独立复核](shared/root-checks.md)保存决定和证据边界。`fetched-source-identities.json`只记录抓取身份；实际读到的正文范围以各`sources.md`为准，浏览器challenge和摘要不能算方法正文。

## 三个主要复算入口

以下命令在仓库根目录运行，使用标准库，不调用模型。输出写到新建临时目录；需CPython，原运行SQLite版本为3.45.1。

```bash
replay_out=$(mktemp -d)
bundle=artifacts/novelty-ten-r2-20261111
python3 -I "$bundle/shared/independent-check.py" --repo . --out "$replay_out/receipts.json"
python3 -I "$bundle/shared/replay-bank-exposure.py" \
  --inputs "$bundle/b07-bank-interference/public-replay-inputs.json" \
  --frozen-source "$bundle/shared/bank-frozen" --out "$replay_out/bank.json"
python3 -I "$bundle/shared/replay-sql-binding.py" \
  --inputs "$bundle/b10-database-discovery/public-q36-extract.json" --out "$replay_out/sql.json"
```

- 回执复算使用仓库已有216份说明位置回执。36份7B无说明回执有710次完整原题输入、541步、7次放置提案被执行为加热；文本不一致总数不作错误率。
- 记忆复算只使用40条公开任务/记忆投影与两份原冻结的第一方源码。39/39初始快照匹配，269个相关配对中65个集合变化、58个丢失未修改且仍`current`的旧事实。`current`及公开属性验证不等于语义正确；未运行actor，也未证明任务损害。
- SQL复算只在零数据行内存库中编译4条原SQL，复现外层字段捕获；不访问原数据库或隐藏答案。原错误早于timeout，不能把正`LIMIT`在该例中当抽样偏差。

对应根代理结果：[回执](shared/independent-check.json)、[记忆](shared/bank-independent-check.json)、[SQL](shared/sql-independent-check.json)。这些入口重算的是本轮观察，不是新任务效果。

## 保存范围

每个方向保存报告、来源定位、候选JSON和已产生的CPU probe/raw结果。B07公开投影不含动作、评分标签或终态结果；B10节选仅含原题、公开QUERY回执、已交付建议和公开schema。原完整数据库开发JSON仍在历史外部路径，身份在各raw结果及[定位记录](shared/database-raw-locations.json)中。

B04的12条公开结果保存了逐候选分数、token及原文件哈希，下载URL与固定commit见[清单](b04-complementarity/public-downloads.json)；没有重发完整第三方程序。B06保存公开源码URL/哈希与构造输入的接口输出，不重发第三方源码。B08只审计论文成本输入，不给数值ROI。原代理probe保留历史路径，复算这些额外分支需要按来源清单恢复外部输入；它们不是全部自含的运行包。

不归档第三方论文全文/PDF缓存、模型、数据库、环境安装或凭据。来源抓取成功不保证方法已读，源码哈希也不等于已锁定论文正式实验版本。历史正式成绩和原始冻结文件保持原字节；本轮新增的是审计与候选，不是当前系统的新功能。
