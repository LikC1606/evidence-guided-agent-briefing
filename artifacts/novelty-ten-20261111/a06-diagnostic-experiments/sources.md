# A06 原始来源与阅读边界

检索/阅读：2026-11-11（Asia/Shanghai）；公开重写查询，mixed policy。
正文已实际读取的最接近方法共四篇；Search snippet 不用于证明方法。
缓存位于本目录 `.deep-research/sources/`，以下行号指对应正文快照。

## S1 — ERRORPROBE：初始候选的直接重叠

- 题名：Towards Self-Improving Error Diagnosis in Multi-Agent Systems。
- 作者：Jiazheng Li, Emine Yilmaz, Bei Chen, Dieu-Thu Le。
- 版本：Findings of ACL 2026，2063–2077，会议日期 July 2–7, 2026。
- 成功 Read 的 URL：https://aclanthology.org/2026.findings-acl.98.pdf
- 阅读范围：§3、§4.1–4.4、Algorithm 1、Limitations；没有审计作者代码或复现实验。
- 快照：`REF-94E7D49C43199FE6/ec6c36525f936c535c19b494c7fd26593dde763fe8fbb527e94217641d20eb54.txt`。
- §4.3，行461–505：Strategist 生成假设，Investigator 必须给每个假设工具证据，Arbiter 过滤空或不确定证据。
- 原文：“For every hypothesis h ∈ H, it must produce evidence Eh.”
- 同节：“CodeExec: Re-runs code snippets in a sandbox to confirm runtime errors.”
- §4.4，行507–580：经验不仅存描述，还含诊断 recipe、verification guard 和结构化上下文；验证后才能写入。
- 原文：“the diagnosis recipe ve, containing the canonical error pattern and verification guard”。
- Algorithm 1，行581–601：逐个 hypothesis 调用 Investigator；这段没有给出候选实验的显式联合区分/预算优化目标。
- 这一局部未描述不等于全文或全部相关工作绝不存在实验选择；不能据此主张首创。
- Limitations，行993–1028：明确承认 silent failures 和多 agent 推理延迟。
- 原文：“‘silent failures’, where agents produce technically valid but semantically incorrect outputs ... remain a challenge.”
- 决策：覆盖“工具验证后的诊断经验”；允许研究更窄的无显式异常探测，但没有证明改进有效。

## S2 — DoVer：干预验证与保留原上下文

- 题名：DoVer: Intervention-Driven Auto Debugging for LLM Multi-Agent Systems。
- 作者：Ming Ma et al.；读取 PDF 自报 arXiv:2512.06749v3，31 Jan 2026。
- 成功 Read 的 URL：https://arxiv.org/html/2512.06749
- 实际解析 URL：https://arxiv.org/pdf/2512.06749；HTML 入口自动回退到完整 PDF。
- 阅读范围：Introduction、§4.1–4.2、验证/不可判定定义；没有复现修复率。
- 快照：`REF-1E9E641FACE08FFA/bf3ecc89500ac95feeaab92c85bcb5f2c3393970e037d71f550a78559197dd80.txt`。
- §4.1，行351–400：保存状态和历史，对 suspected step 原位干预，保留此前所有步骤。
- 原文：“All steps are preserved before the intervened step”。
- §4.2，行401–460：每项干预三次执行，分别测成功、里程碑进展、干预是否执行。
- 原文：“The Inconclusive category is necessary because we frequently observe that agents fail to follow the intervened instruction”。
- 同节的 progress metric 可使用 human-annotated solution steps；本方案不得将该评价信息喂给运行时选择器。
- 决策：干预后验证、保留上下文和将未执行干预标不确定均已有明确先例。

## S3 — AutoSD：假设、预测、实验、观察循环

- 题名：Explainable Automated Debugging via Large Language Model-driven Scientific Debugging。
- 作者：Sungmin Kang et al.；本次读取的是 arXiv:2304.02195v1，5 Apr 2023。
- 成功 Read 的 URL：https://arxiv.org/html/2304.02195
- 实际解析 URL：https://arxiv.org/pdf/2304.02195；未核对后续正式发表版本的方法差异。
- 阅读范围：§2.2、§3.1–3.2、Figure 1、§5.6 qualitative failure analysis。
- 快照：`REF-AF3215FE1CA18986/f4d350a57f0054f2467d9d5038cd4d2ec163ed702a368311c4c66f2659caaaaa.txt`。
- §2.2，行226–248：直接沿用 Zeller 的 Scientific Debugging 五要素。
- 原文：“Hypothesis ... Prediction ... Experiment ... Observation ... Conclusion”。
- §3.1–3.2，行280–499：模型生成可执行 debugger/修改脚本；真实执行后再支持或拒绝假设。
- 原文：“the actual result ... decides whether the hypothesis was verified or not”。
- §5.6，行1076–1100：25个“所有假设被拒绝”的所选案例中，13个断点从未命中；另有无效表达式和多 print 不合协议。
- 原文：“breakpoints suggested by AutoSD were never hit”。
- 原文：“causing inaccurate hypothesis rejection”。
- 决策：实验本身失效导致错误归因并非新发现；上下文/覆盖有效性检查可修工程问题，单独不构成创新。

## S4 — AgentRx：可执行 guards 和噪声证据的边界

- 题名：AgentRx: Diagnosing AI Agent Failures from Execution Trajectories。
- 作者：Shraddha Barke et al.；PDF 自报 arXiv:2602.02475v2，31 Aug 2026。
- 成功 Read 的 URL：https://arxiv.org/html/2602.02475
- 实际解析 URL：https://arxiv.org/pdf/2602.02475。
- 阅读范围：§3.1–3.4、§7 Limitations；没有复现 benchmark。
- 快照：`REF-E8E51246DD8D765A/9431f313e03173826591fff9855836a6b85b71044c47bddaf6378b88d4172ce7.txt`。
- §3.1–3.4，行520–610：从 schema/policy/前缀生成全局和动态约束；guard 决定是否检查，返回 verdict–evidence。
- 原文：“Constraints are checked either programmatically ... or semantically ... Both return a verdict–evidence pair”。
- §7，行1250–1268：弱验证信号、假阳性和下游信号会误导 judge。
- 原文：“identifying the smallest set of high-quality signals needed to separate true failures from noisy flags”。
- 决策：不应将“证据检查有 guard”或“减少噪声信号”本身包装为新颖机制。
- 作者博客先用于发现，URL：https://www.microsoft.com/en-us/research/blog/systematic-debugging-for-ai-agents-introducing-the-agentrx-framework/
- 博客与 v2 的样本数/效果口径不同，本报告不混用，也不引用博客效果数。

## L1 — 本地冻结公开诊断：本轮直接核验

- 路径：`history/paper/analysis/results/prior_diagnosis_recipe_raw/manifest.json`。
- SHA256：`357fb5a6c507e134bfd140016f9aa9fd6a3976db4bf61e7ea9ea40a96def8c51`。
- 读取对象：24个冻结 payload 的当前程序与 `diagnosis`；实际只有3个独立程序状态。
- `probe.py` 只读这里的公开诊断，未访问 evaluator labels 或 endpoint scores。
- fallback：ElementProperty 2268次调用、2268次错误，首错 KeyError: 'a'。
- neighbor：3个已有训练输入 probe 均 ValueError: too many values to unpack (expected 2)。
- working：已记录 ElementProperty 错误为0，同时存在1个全零列。
- 这些是已有回执的重新统计，不是本轮新执行错误日志基线。

## L2 — 本地结果说明与可追踪的 probe 缺陷

- `history/docs/prior-diagnosis-recipe-result.md`，行42–50：isolated-try 省略前序局部变量，制造两个修订的假错误；后续完整 helper 纠正解释。
- 同文件行72–82、90–106：正确修复 descriptor 不保证预测端点获益；所选案例只有一个性质任务、固定split/seed。
- 这些历史结果仅作为选题动机，不进入运行时条件；原始修订回执当前不在归档内，未冒称本轮重验这些数字。
- `history/paper/analysis/run_prior_diagnosis_recipe.py`，行85–112：可直接看到把 `attempted.body` 放入仅含np与结构参数的scope。
- `history/paper/analysis/audit_prior_diagnosis_recipe.py`，行14–38：完整 helper + exception trace 的直接修正。
- 当前 `scripts/diagnose_egab_failures.py`，`REPAIR_ACTIONS`/`REPAIR_SPECS`：失败标签映射固定修复建议，非运行时鉴别实验选择器。

## 未用于方法证明的线索与检索限制

- Insights Generator 作者页面已读，但仅摘要级介绍：https://labs.scale.com/papers/insights-generator 。未读其方法，不计入四篇正文。
- DoVer DOI 初读只返回 OpenAlex abstract，随后另读 arXiv 全文，结论依据后者。
- 首轮 AutoSD 长查询未找到目标，改为精确名称后找到并读全文。
- 5次检索的 DuckDuckGo 通道均 challenge；AnySearch/Bing 与直接论文读取仍成功，不将失败计作零命中。
- 停止原因是直接近邻与当前自然数据不能支持新方法差异，不是宣称整个领域不存在未解决问题。
