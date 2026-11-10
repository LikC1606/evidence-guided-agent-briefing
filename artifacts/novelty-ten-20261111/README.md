# 十代理创新发现：报告与筛选证据

日期：2026-11-11。十个独立代理在最多三个并行子代理的限制下分批完成；任务和分工见[共享合同](shared/brief.md)、[十项分工](shared/assignments.json)与[完成状态](shared/status.json)。

[综合判断](../../paper/novelty-discovery-ten-20261111.md)：A02/A03保留为中优先级待测机制，A09保留一个尚缺轨迹的实证问题；当前没有新方法或任务收益通过验证。改进既有工作可以成为贡献，但必须有具体增量与公平对照。

| 方向 | 调研与判断 | 原始文献和读取范围 | 结构化候选 |
| --- | --- | --- | --- |
| A01 自然互补信息 | [报告](a01-natural-failures/report.md) | [来源](a01-natural-failures/sources.md) | [候选](a01-natural-failures/candidate.json) |
| A02 自动抽象 | [报告](a02-auto-abstraction/report.md) | [来源](a02-auto-abstraction/sources.md) | [候选](a02-auto-abstraction/candidate.json) |
| A03 问题与来源 | [报告](a03-active-questions/report.md) | [来源](a03-active-questions/sources.md) | [候选](a03-active-questions/candidate.json) |
| A04 经验组合 | [报告](a04-memory-composition/report.md) | [来源](a04-memory-composition/sources.md) | [候选](a04-memory-composition/candidate.json) |
| A05 决策压缩 | [报告](a05-decision-compression/report.md) | [来源](a05-decision-compression/sources.md) | [候选](a05-decision-compression/candidate.json) |
| A06 鉴别实验 | [报告](a06-diagnostic-experiments/report.md) | [来源](a06-diagnostic-experiments/sources.md) | [候选](a06-diagnostic-experiments/candidate.json) |
| A07 结构迁移 | [报告](a07-transfer/report.md) | [来源](a07-transfer/sources.md) | [候选](a07-transfer/candidate.json) |
| A08 经验采集 | [报告](a08-memory-acquisition/report.md) | [来源](a08-memory-acquisition/sources.md) | [候选](a08-memory-acquisition/candidate.json) |
| A09 信息评测 | [报告](a09-information-benchmark/report.md) | [来源](a09-information-benchmark/sources.md) | [候选](a09-information-benchmark/candidate.json) |
| A10 开放前沿 | [报告](a10-open-frontier/report.md) | [来源](a10-open-frontier/sources.md) | [候选](a10-open-frontier/candidate.json) |

## 实际做过的检查

- A01/A02/A03：旧ALFWorld回执的来源、动作与提问审计；没有新模型或环境动作。两个模型复用同36任务，216份回执不是216个独立任务。
- A06：重读冻结科学程序manifest并检查AST，3个程序状态/24个材料请求；没有重新执行历史2268次API，没有读取隐藏标签。
- A07：真实内存SQLite上的作者设计接口变化；普通枚举7个程序、14次训练候选执行、2个留出查询。构造例不算自然任务收益。
- A10：6条自然成功源、51步；13次唯一CPU重置/83个原生动作。普通状态修改屏障6/6成功；相同序列的回执复用明确记录，不能增加独立样本数。
- A04/A05/A08/A09：原始方法、源码或数据可得性筛选。没有把静态可实现性写成候选算法已经有效，也没有为缺自然案例的机制编造toy收益。

本轮新增模型调用为0，无训练或新增GPU评测。根代理的标准库复核和SQLite重复执行属于证据核对，不是额外独立试验。各方向的 `raw-result.json`、`probe.py`、A10的冻结案例/状态对照及命令保留真实执行边界。

## 保存范围

报告、来源和候选保存代理最终文本；A07经根代理抽查后修正了对MemCo映射构建方式的归因。各目录的 `source-provenance.json` 只记录检索URL、时间、快照与正文hash。工具的 `full_text` 标记不证明实际阅读完整，也不证明挑战页是论文；以 `sources.md` 的明确已读范围为准。

原报告提到的 `read-*.json` 与 `.deep-research` 完整检索缓存保留在本地研究目录，未逐份收入此包；对应成功读取的精简身份信息见各目录 `source-provenance.json`。第三方全文、PDF、数据集、模型权重、凭据与安装环境不重新分发。旧原生回执仍由[7B说明位置归档](../notice-position-control-20261110/README.md)和[14B复现归档](../notice-position-replication-20261110/README.md)提供。

冻结probe保留现场路径和依赖，不能宣称可在任意新主机直接重跑。A10需要原ALFWorld数据和固定runtime；只有JSON/AST、输入hash和离线计数不需要模型/GPU。输入/输出核对与计数结果见[validation.json](validation.json)，根代理独立重读的近邻与修订边界见[补充核验](root-source-review/sources.md)。
