# 单个科学问题的持续先验

一次求解有一份记录。开题前，EGAB 按用户问题从指定的官方文档或手册（本地 Markdown 或文本）中选择段落，保留原文、出处和行号。文档说明有哪些可考虑的机制；它本身不验证这些机制在当前条件下是否成立。[研究决策](decisions/0014-maintain-priors-within-a-scientific-problem.md)

在调用测量工具前，Agent 可以写下假设、这次实验能区分什么、应检查的返回字段、预期值和容差。成功返回可比较的值时，系统把支持或反证连到该假设。工具报错、数据截断、字段缺失或类型不符只留下待补证据。探索性读取也可以保留，后来提出的假设不能追认先前的读数为预测命中。这是可检验的工作假设，目前不估计贝叶斯后验概率。

开题时，通用 Agent 最多看到两段带引用的资料节选。实验中，EGAB 在工具结果旁至多提醒一句：例如“实测 1.40 cm，落在预测区间 0.75–0.85 cm 之外”。普通命中和相同条件下的相同反证不反复提示；新出现的证据缺口、相互矛盾的读数，或新条件下首次支持修订预测的读数，可以触发提示。完整记录随题保存。Agent 自己决定是否改假设、再测或作答。没有登记预测、或给合法调用附上无效预测，都不妨碍宿主执行原本有效的调用。[顾问角色约定](decisions/0015-egab-advises-the-host-agent.md)

## 使用

在已配置模型的环境中，用同一个问题描述、ID 和状态文件可以在下一次启动时继续使用本题的资料、假设和观测。独立运行默认创建新文件。不合并跨题操作经验库。续接这里指研究记录；实验数据、工具和外部设备仍由宿主提供。

```bash
egab run --task-file question.txt --task-id experiment-A \
  --problem-source manual.md --problem-source instrument.txt \
  --problem-state experiment-A/prior.json
```

SDK 中可将 `ProblemPrior` 传给 `Agent.run(..., problem_prior=prior)`。在 AutomationBench 官方运行器中，`--problem-prior` 在同一个 baseline 上启用该功能；开题的资料是公开 API 目录和可选的 `--problem-source` 手册。两种版本单独运行，不能用旧版本的 600 题分数衡量这个扩展。[通用 Agent](../scripts/agent.py) · [官方适配器](../scripts/benchmark_automationbench_baseline.py)

通用 Agent 可显式启用 `--problem-evidence-tool`（SDK：`AgentConfig(problem_evidence_tool=True)`）。Agent 登记预测后得到编号，可用 `review_problem_evidence({"hypothesis_id":"H2"})` 查询假设、资料引用、直接前一版假设和实测依据。数值详情包含允许区间、偏差和超界距离；等于边界算命中。查询占一次工具调用，不新增实验观测。宿主也可直接调用 `prior.evidence_review("H2")`。

每条新假设记录登记前最近一次成功返回的同工具、同参数观测。这样即使 Agent 给同一读数换一个解释，仍能看出它是否已见过这一条件。这个标记不表示此前一定返回了所需字段，也不证明不同条件在统计上独立。旧文件缺少登记时序时显示“未知”，不倒推其预测有多早。

## 实测

以网格加密为例，题目给出待检验预测：网格间距减半，积分绝对误差应缩小四倍（误差比容差 0.2）。开题时检索了[实验手册](../examples/problem-prior/refinement-notes.md)，资料解释误差比与收敛阶的关系，没有给出这段程序的误差比。测量工具实际计算左端点积分与解析积分的绝对误差，再将粗网格误差除以细网格误差。[可运行示例](../examples/problem-prior/quadrature.py)

早期一次开发运行中，物理 GPU 0 上的 Qwen2.5-7B-Instruct 作了 5 次模型调用、4 次工具调用。初始区间数为 12 和 48 时，比值分别为 1.97183、1.99303，均与 4 不符。原假设及其复测分别保留反证；第二个条件另有 2 次重复读取，系统只记一次独立反证。模型没有在第二个条件上预先登记一个接近 2 的替代预测。它在最终答复中列出了两个读数，却将其误称为“接近四”；这些读数实际更符合接近 2 的误差比。

本题的先验与观测（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-20261123/quadrature-qwen25-7b-dedup/problem-prior.json`） · 最终运行轨迹（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-20261123/quadrature-qwen25-7b-dedup/trace.json`） · 迭代与未成功尝试（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-20261123`）

## 把详细反馈放进每轮提示的配对结果（2026-11-23）

每题比较同一个已有单题先验的 Agent：旧版使用简短反馈，候选版在每轮行动前展开区间、带符号偏差和下一实验提示。两边使用相同题目、资料、工具和 Qwen2.5-7B-Instruct，温度 0，最多 9 步、9 次模型调用，每次最多 2,048 输出 tokens，只用物理 GPU 0。每版每题跑一次。积分是已知失败的开发例；另一个问题是冻结的模拟弹簧校准。判据分别考察测量前的预测、最终解释和成本。

| 任务与实际读数 | 旧版：第二次测量前的预测；最终答复 | 每轮详细反馈：第二次测量前的预测；最终答复 | 模型调用 / 工具调用 / 总 tokens（旧 → 详细） |
| --- | --- | --- | --- |
| 积分误差比：12 格 1.972，48 格 1.993 | 仍预测 4 ± 0.2；正确报告两值并解释为约两倍，对推断局限说明不足 | 仍预测 4 ± 0.2；重复测量 7 次，步数用尽，无答复 | 5 / 4 / 8,343 → 9 / 9 / 20,096 |
| 弹簧表读数：2 N 时 1.40 cm，5 N 时 2.60 cm | 5 N 预测 1.40 ± 0.05 cm；最终判断固定零偏并限定了结论范围 | 5 N 预测 2.00 ± 0.05 cm；另读 5 N 六次，步数用尽，无答复 | 3 / 2 / 3,473 → 9 / 8 / 14,582 |

两版在这两题上都没有完成合格的事前修正。弹簧手册允许固定偏移或仅改变增益两种解释；它们在 5 N 时分别预测 2.60 和 3.50 cm，在见到新读数前承诺其中任一数值都能区分解释。旧版积分答复与早期运行不同，即使温度为零也不能用一次历史生成代替成对记录。

逐轮展开反馈的版本未设为默认。最初接入按需查询时，离线回放两条旧版轨迹（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-numeric-20261123.Zk090786/default-replay.json`） 验证了关闭该工具时 8 条模型请求与当时的旧版相同。这是改为一次性顾问提醒之前的兼容性检查。上表没有评测按需查询或顾问提醒的任务成功率。

对上表四条原始轨迹（两道题）回放顾问提醒（本地归档：`/data/lzh/workspace/outputs/research/egab-advisory-replay-20261123.gFGsRYdh/report.md`）：冻结原始 Agent 行动后，23 次测量会产生 8 条提醒，另 15 次同条件同预测的重复测量均无提醒。这个结果只验证何时发言；论文的能力结论仍要比较同一官方 Agent 在相同预算下有无 EGAB 的完整评测成绩。

顾问版的[完整 AutomationBench 600 题对照](automationbench-adviser-evaluation.md)另行记录真实模型结果与提示使用情况。

积分冻结判据（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-numeric-20261123.Zk090786/rubric.md`） · 积分旧版逐项评分（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-numeric-20261123.Zk090786/baseline/score.json`） · 积分详细反馈逐项评分（本地归档：`/data/lzh/workspace/outputs/research/egab-problem-prior-numeric-20261123.Zk090786/candidate/score.json`） · 弹簧冻结判据（本地归档：`/data/lzh/workspace/outputs/research/egab-prior-transfer-spring-20261123-Jx5JJ7/rubric.md`） · 弹簧两版评分与原文（本地归档：`/data/lzh/workspace/outputs/research/egab-prior-transfer-spring-20261123-Jx5JJ7/scores.md`）
