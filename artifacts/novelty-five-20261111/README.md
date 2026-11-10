# 五方向创新筛选：报告与可执行证据

日期：2026-11-11。五个方向由五个独立代理分别调研和测试，最多三个子代理并行，根代理统一串行执行本地模型生成。此包是探索性筛选证据，不能作为完整任务收益或新颖性成立的证明。

总判断见[综合报告](../../paper/novelty-screen-20261111.md)。五项宽泛方法主张均未通过独立创新筛选；可实现组件与论文贡献分别报告。

| 方向 | 报告 | 文献 | 机器结果 |
| --- | --- | --- | --- |
| N1 恢复原生行动 | [报告](n1-progress/report.md) | [来源](n1-progress/sources.md) | [结果](n1-progress/result.json) |
| N2 双风险干预 | [报告](n2-causal-risk/report.md) | [来源](n2-causal-risk/sources.md) | [结果](n2-causal-risk/result.json) |
| N3 前提与主动核验 | [报告](n3-applicability/report.md) | [来源](n3-applicability/sources.md) | [结果](n3-applicability/result.json) |
| N4 最小动作纠错 | [报告](n4-action-patch/report.md) | [来源](n4-action-patch/sources.md) | [结果](n4-action-patch/result.json) |
| N5 局部撤销 | [报告](n5-revocation/report.md) | [来源](n5-revocation/sources.md) | [结果](n5-revocation/result.json) |

## 归档范围

[evidence.zip](evidence.zip)含103个文件：冻结输入/选择规则、五项测试源码、模型原始响应、原生回执、错误诊断、报告与运行说明。解压后仍按五个独立目录及shared目录组织。[逐文件清单](evidence-manifest.json)记录每项大小与SHA256。此轮共102次本地模型调用、104,624输入token、1,735生成token；没有新模型API或GPU租赁。

各方向的JSON和报告另提供可直接浏览的副本；原始日志及带现场绝对路径的冻结Python源码留在zip内。N2浏览版报告的源码链接指向该zip，其他原文及其字节级原始报告仍在证据包保留。

同一state/action的原生结果复用明确记录，不计成新的独立trial。N3保留原文本和原生chat模板的两批判断，N1保留普通行动指令与第2轮ReAct的必要补测；两项都改变了原先偏正面的解释。N5首次14步解析诊断与修正后的90步完整测试分开保留。N4的成功控制是已知历史成功状态的单步重放，不是新的完整任务评测。

论文来源的完整第三方正文、PDF、网页检索缓存、模型权重和数据集不重新分发。各sources.md保留原始引用、版本、方法定位、已读范围及本地快照hash；文中提到的完整`.deep-research`正文缓存仅在本地研究目录保留，未包含于此zip。Doyle仅读官方摘要，原PDF下载失败的边界明确保留。

冻结脚本保留现场路径和运行依赖，以说明真实执行来源；不冒称可在任意新主机直接重跑模型。完整历史回执由仓库原有ALFWorld归档提供。标准库离线核对不需要模型、GPU、原始数据集或网络。

## 离线复核

在仓库根目录执行：

```sh
python -I -B artifacts/novelty-five-20261111/verify_bundle.py
```

[根代理核对结果](offline-verification.json)验证全部archive成员hash、102条请求与响应身份、token分母，并直接遍历回执重算N1简单对照、N3模板补测、N4终态控制与N5状态更新等价。它没有导入五个代理的分析器，也没有将离线复核冒称全任务独立复现。

详细执行命令也存于每个方向的commands.md及zip中。模型与原生环境生成的证据仍有小样本、人工条件、同一模型家族、既有任务和选择性诊断状态的限制；所有方向均未确认任务净收益。
