# EGAB 研究状态与历史索引

更新：2026-10-16。本页记录本地 FIRE、AppWorld 操作经验准备及此前探索；其他实验分支的结论以各自报告为准。

**FIRE 方向尚未验证 EGAB 的准确率提升。当前先审查历史经验能否提供可靠、可迁移的操作知识。**

[研究决策](fire-research-decision-20261016.md)记录了三组已有比较：完整 FIRE 与通用 EGAB 为 70/80 对 65/80，继续搜索规则为 68/80 对 68/80，ReasoningBank 组件改编为 25/32 对 24/32。这些实验有重叠，不能合并成独立样本；提示或实现存在不代表取得收益。

[最新候选审计](fire-action-knowledge-audit-20261016.md)回查了 6 条既有轨迹、17 条经验：11 条不宜作为已验证经验，6 条仅保留为假设，进入内容收益验证的候选为 0。具体风险包括摘要之间的实体归属混淆、摄入量与安全上限混用，以及把正确答案解释成未实际执行的操作。此次未新增模型调用，119 条保留记录未使用。

[文献与设计报告](egab-action-knowledge-research-20261016.md)说明后续内容增益验证的门槛。新增的 `egab.py memory-utility` 仅为可选离线组件，尚未启用到答题循环；旧 32 对实验注入的是多条经验整包，不能用于单条经验归因。

[操作经验组件](operation-memory.md)新增来源到实际操作的绑定、运行时条件选择，以及交付与使用记录，支持原始轨迹片段、工作流和规则三种呈现。工程接通与合成演示后，本轮另完成下述 AppWorld 真实来源准备；未修改原冻结 FIRE runner，未运行新的性能比较，也未使用 119 条保留记录。一般 agent 任务的收益可以表现为正确完成、参数填写、状态检查或效率，不预设必须新增搜索证据。

[操作经验比较工具](operation-study.md)提供固定内容的五臂协议、外部宿主/模型/搜索工厂接入与成本、正确性报告。合成 demo 仅验证执行和报告流程；固定官方 FIRE 源码的协议回归使用 encoder/search 依赖替身，均不构成经验收益或完整复现。FIRE 暂用于接入和机制诊断，119 条保留记录未使用。

[AppWorld 运行与来源准备](appworld-readiness-20261016.md)已在固定版本的隔离副本安装 LFS 源码和官方数据，完成原生初始化检查。来自两个 train 场景的手写操作轨迹均通过独立终态评分，共 4/4 项；已构建并审计一条认证及列表枚举经验候选。它们不算模型 agent 实验或经验收益，较长分页与恢复能力未验证。

[AppWorld 原生单任务适配](appworld-episode.md)接通原生 `base_react.solve_task`、零重试 transport、原子动作计数、provider usage 和独立评分。[此前两条真实 NO_MEMORY 基线](appworld-baseline-20261016.md)通过 7/7 与 2/2 终态测试，合计 13 次模型调用、165 次动作 API、140,606 tokens；另有一次 HTTP 401 尝试单独保留，原件不覆盖。

[AppWorld 五臂比较](appworld-study.md)已实现并完成[首轮真实开发运行](appworld-study-20261016.md)：两场景、五臂共 10 条均通过独立评分，64 次模型调用、806 次 API、698,062 tokens，经验六次及强提醒两次均实际交付。每条前后冻结身份审计和原始产物复算通过，无 unknown/missing，美元价格未知。WORKFLOW/RULE 相比本轮无记忆节省部分调用和 tokens，但强提醒同样出现节省且 tokens 更低；尚无经验内容的明确额外优势。两个场景的旧基线结果已知，这属于人工预选内容的完整任务开发诊断，不能归因于相同当前状态下的经验作用或推广成总体收益。下一步冻结相同中间前缀和剩余预算做配对诊断，再预选新场景。

## 2026-10-12 的 MemUAQ 阶段记录

**当前在 MemUAQ 上探索经验先验与证据支持，尚无经验证的通用 agent 改进或当前投稿稿件。**

最新结果见 [MemUAQ 首批真实对照报告](memuaq-discovery-results-20261012.md)：24 条训练生成并冻结 12 条 AWM 工作流，KUQ／UAQFact 各 24 道测试题，三组共 144 个 episode 全部完成。原始 JS 分别为：无记忆 50.8／82.5、Human Hint 63.3／97.5、AWM 52.5／85.0。48 道配对题中 AWM 没有得分超过 Human Hint 的题目。四例轨迹审计发现原 AR 可接受附带推测的拒答、Acc 包含匹配可误接收被否定的参考答案，以及时间／目标类别歧义。当前优先以 Human Hint 为强基线核查证据与评分，未进入路由器开发或扩量实验。

以下为本次重置后的准备过程，阶段性的“尚未运行”不代表上述最新状态。
此前多个方向积累了实现、探索性观察和负结果，但尚未形成适合继续投入的论文问题。
重置之后，用户选择了未来工作调研中的第一项；[首轮实验报告](evidence-state-prior-pilot-20261011.md)记录了三道底题、18 个 episode。双方均完成三道可恢复题，尚未观察到先验导致过早放弃；一个缺来源案例得到改善，另有一次输出截断。未进入路由方法开发或扩大实验。
随后完成[baseline 审查与修订](evidence-agent-baseline-revision-20261011.md)：当前提示增量不足，不能以此否定经验先验。选定 MemUAQ 的无记忆 ReAct、Human Hint 和 AWM 程序性记忆作为对照家族；尚未本地适配或运行新比较。
用户认可在已有论文上做扩展，现已准备 [MemUAQ 证据引导经验使用协议](memuaq-evidence-extension-protocol-20261011.md)、固定版本上游代码与 KUQ／UAQFact 派生输入。主实验保留原生 Wikipedia 环境；当前 Wikipedia 访问失败，embedding 服务尚未核实，因此没有新增模型生成或实验收益。
随后[运行准备](memuaq-runtime-readiness-20261011.md)已接通本地 Qwen3-Embedding-0.6B 与作者客户端，原生离线检查和六份开发配置加载检查通过。Wikipedia 仍不可访问，尚无真实训练／测试 episode；离线 smoke 指标不算研究结果。
用户要求实测后，[DeepSeek／GLM 的两次真实请求](memuaq-model-test-20261011.md)已通过原生动作／裁判解析，共 877 tokens；请求 `glm` 的响应模型字段为 `glm-flash`。Wikipedia 仍超时，没有完成真实工具交互或新增基准结果。
2026-10-12，改用用户指定的 `127.0.0.1:17897` 并设置研究客户端 User-Agent 后，原生 Wikipedia 页面与搜索均已取得有效结果；[访问验证记录](../artifacts/memuaq-extension-20261011/wikipedia-proxy17897-20261012-tn1rmcaa/verified-client.json)保存。此前超时使用的是 18081。真实基准实验尚未开始，embedding 持续运行能力仍待确认。

## 如何阅读现有材料

本文件是研究状态入口。`paper/README` 和工具入口中的旧阶段说明按日期阅读。
其余既有研究设计、结果报告、论文草稿、claim ledger 和路线计划均为历史材料；
其中的“当前主线”“主实验”“冻结论文故事”“下一步”“投稿就绪”等措辞只描述当时的阶段，
不代表现在仍采用该方向，也不授权继续其运行计划。

保留 CLI、脚本和技能说明是为了复现已有工作；实现存在、检查通过或产物完整，不等于方法有效。

## 历史材料索引

| 历史方向 | 入口 | 当前用途 |
| --- | --- | --- |
| EGAB／先验卡片与实验规划 | [旧论文故事](paper-story-lock.md)、[旧主张账本](paper-claim-ledger.md)、[工具与路径清单](repository-map.md) | 实现和探索记录，不作为有效性结论 |
| 先验材料效用分析 | [论文历史目录](../paper/README.md)、[旧分析稿设计](prior-material-analysis-paper-design.md) | 草稿与已保存证据，不作为当前投稿方案 |
| 证据对象对应与评分审计 | [探索性分析稿](../paper/evidence_obligation_analysis.md)、[旧对象错配计划](outcome-binding-mainline-20261010.md) | 局部案例与诊断，不作为已确立的主线 |
| 证据检索 agent／QUEST | [旧证据检索计划](evidence-seeking-agent-mainline-20261011.md)、[八题诊断](quest-natural-agent-pilot-results-20261011.md)、[四题复现](quest-relation-replication-results-20261011.md) | 两轮均未达到各自的继续门槛，不进入方法比较 |

上述索引用于找回已有记录，不是研究候选排序。具体结果以各报告的样本、端点和边界为准。

## 本次清理边界

- 重写项目与论文入口，撤下过时的主线、方法增益和投稿指引。
- 给技能、quickstart、协作交接和路径清单添加历史状态说明。
- 论文草稿、研究文档和实验脚本原位保留；冻结代码、原始请求／回复、评分和数据不改写。
- [清理前项目入口](archive/20261011-reset/README.before-reset.md)和[清理前论文入口](archive/20261011-reset/paper-README.before-reset.md)保留原始内容。

`artifacts/` 默认被 Git 忽略；仅选定的轻量结果及本轮审计来源显式纳入版本控制，其余产物仍保存在本地。
提交的摘要不等于完整复现实验包；大型数组、下载数据和未选入的完整运行轨迹没有一并发布。
`paper/analysis/`、`paper/figures/` 和 `paper/build/` 是历史分析与生成产物。
旧 submission manifest 只描述对应的历史版本，不证明当前仓库或论文已达到投稿条件。
