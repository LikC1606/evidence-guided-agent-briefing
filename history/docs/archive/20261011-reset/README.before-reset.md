# EGAB: Evidence-Guided Optimization for Autonomous Agents

## 当前研究主线（2026-10-11）

用户已明确要求研究**证据相关的 agent**，评测器审计／修复停止作为论文主线。
当前已接入 BrowseComp-Plus 完整 100,195 篇语料，完成固定十二题的 DeepSeek 原生工具基线。
六题交付答案且人工语义复核均正确，另六题输出截断；尚未确认明确的证据使用错误。
完成答案的 32 项条件中，22 项有直接支持、4 项依赖推断或范围歧义、6 项未完整核实；
目标事实均已观察到，缺少逐项验证尚未造成已确认错误。当前收束基线分析，暂不启动方法消融。
见[原生工具结果与证据复核](docs/browsecomp-plus-native-results-20261011.md)；
[此前三轮交付诊断](docs/browsecomp-plus-baseline-results-20261011.md)保留，重复运行不合并为准确率。

新增[静态线索拆分的离线诊断](docs/browsecomp-plus-query-granularity-results-20261011.md)：
在新固定十二题上，两种方式各用三次搜索，均在 2/12 题取得答案来源，新增取得题数为零。
拆分提高了证据文档覆盖，但未达到预设继续门槛，停止扩大当前静态拆题方案；本轮模型调用为零。

新增[中间来源对下一步行动的配对检查](docs/browsecomp-plus-evidence-checkpoint-results-20261011.md)：
三道开发题共六次模型调用；两题可正常比较，一题新增直接目标支持，一题新增对应案件的中间支持。
第三题对照截断，未计为检索收益。当前仅有行动层面的继续信号，尚无完整 agent 任务收益。

后续[开发轨迹补全](docs/browsecomp-plus-evidence-continuation-results-20261011.md)另行冻结，新增十四次调用：
五条有效前缀均完成，答案及目标支持均正确；原截断保留。两组可比较配对均答对，
附加来源组各少用两次调用，尚无准确率收益；两条终答存在非连续引文拼接。
选页成本未配平，当前只保留实体线索缩短检索路径的开发假设，停止追加这三题。

新增[实体与连接段落遮蔽检查](docs/browsecomp-plus-bridge-ablation-results-20261011.md)：
九次新调用、八次有效搜索、一次截断。一题遮蔽名字后仍恢复身份；另一题名字保留但
连接描述被遮蔽后不再用于查询，未取得目标来源。当前收窄为候选与题目约束绑定的假设；
只有一题出现可比较的来源丢失，未达到继续门槛，不扩大当前开发实验。

后续[新多候选任务筛选](docs/browsecomp-plus-candidate-binding-screening-20261011.md)检查八道未用题，
完成十六次离线搜索和十五页阅读，仅一题取得合格材料；未达两题开跑门槛，模型调用为零。
该题已保存词汇总量相同的原文／绑定交换版本，均未运行；后续优先从真实多候选页面建立可追溯任务。

此前设计为[证据缺口驱动的检索 agent](docs/evidence-seeking-agent-mainline-20261011.md)：
在相同正文、工具和预算下，比较自由检索、普通核查提醒与根据缺失证据选择下一步行动。
已实现并完成四篇开发来源、十二个 agent episode，共三十二次模型调用。
三种策略方向均为 4/4 正确，缺口驱动未增加比较证据取得或降低成本，停止扩大当前提示版本。
见[开发试验结果与完整轨迹](docs/evidence-seeking-agent-dev-results-20261011.md)；这些结果不作为泛化验证。

## 历史分析与结果（截至 2026-10-11）

最新已收束为[精简探索性论文稿](paper/evidence_obligation_analysis.md)：保留两处可复核的
输入对应义务漏检、BIRD 事后评分敏感性及新题未确认的结果。当前证据不足以支持
先验普遍有效、新方法收益或总体误判率；BIRD 新题扩样已停止。本步没有新增模型调用。
以下保留各轮研究记录，旧效力稿不作为当前贡献依据。

已完成[定向相关工作核查（2026-10-11）](docs/evidence-obligation-related-work-20261011.md)：
SQL 多数据库检查和真实 agent 评分审核已有直接基础，当前稿收紧到两项输入对应义务的复核案例。

已将两任务的[60 条历史运行核查](docs/real-output-obligation-synthesis-20261011.md)补入稿件：
BGP 唯一通过运行的身份正确，人口任务最终 XLSX 未归档；45 条本项义务未知，未确认自然错误接受。
该归档筛查不再重复，本轮没有新增模型调用。

新增[两项输入对应检查及修复验证](docs/input-correspondence-repair-20261011.md)：拒绝两个原生接受的错误探针，
保留四份参照／等价变体，四项单项控制符合预期。原始评分不改，这是已知开发案例修复，未证明自然分数影响。

当前推进**评测是否核对结果与输入的任务关系**。离线综合发现：四道 BIRD 新题中，
补充已有的事后扰动检查后，无材料由 3/4 降至 1/4，完整字典保持 2/4，相对差异改变方向；
另有两处 SkillsBench 人工错误输出获原评分接受。它们分别是评分敏感性与评分器盲点，
尚不证明先验有效或自然模型错误率。本轮新增调用为 0。见
[综合结果、证据矩阵与下一轮设计](docs/evaluation-binding-synthesis-20261010.md)。下文保留前序研究记录。

已完成下一轮 12 道新 SQL 题的执行前准备：36 个参考实例的官方 SQL、独立 Python
及等价 SQL 全部一致；24 个 N/F 请求与变体已冻结。本轮仍无模型调用。
Q106 的全库最大值错误查询在原库碰巧匹配，冻结的账户变体可将其拒绝；这是人工
控制，不是自然模型失败。见[新题准备结果](docs/bird-binding-holdout-preparation-20261010.md)。

新题运行已完成：24 个成功模型回复，无材料原库/全部实例均为 11/12，完整字典均为
12/12，没有原库通过但变体失败。唯一差异为 SQL 代码块未按 JSON 交付，单独提取其
原 SQL 后三个实例全部正确；主评分保留。未达到继续门槛，停止扩展。首次凭据路由
错误的 24 个 404 与随后技术修正均保留。见[新题结果与审计](docs/bird-binding-holdout-results-20261010.md)。

已切换到**目标比较的证据支持**：模型能否识别给定材料中的真实结果
是否支持问题要求的统计比较。此前跨结果错配小试排除一处摘录问题后
两条件均为 28/28，未观察到跨结果错配，停止扩大当前人工摘录版本。见
[首批结果与判断](docs/outcome-binding-pilot-results-20261010.md)。
随后核查真实摘要：12 篇新研究、24 题中，13 题支持清晰、2 题有可追溯到全文的
证据缺口、9 题暂有歧义；未达到继续门槛，未新增模型调用。见
[摘要充分性核查](docs/abstract-sufficiency-feasibility-20261010.md)。
后续固定富集样本找到三处新的比较支持缺口，完成 12 次诊断调用：
摘要缺口题均未识别证据不足，尽管全部方向标签和引用文字正确；
全文补充与支持充分的对照题均符合所给材料。见
[比较支持诊断](docs/comparison-support-diagnostic-20261010.md)。
开发轮完成 30 次固定调用：原始提示与通用提醒各识别 1/3 个缺口，
比较关系核查识别 3/3；三种提示对 7 份充分材料均正确，无误拒答。
这一开发信号触发了新研究验证。见
[比较关系核查开发结果](docs/comparison-check-development-results-20261010.md)。
最新完成 36 次新研究调用，覆盖 10 篇研究、12 份材料：三种提示均识别
2/2 个缺口，对 10/10 份充分材料给出正确方向，无误拒答，**未复现比较核查的
额外收益，停止扩大当前提示实验**。严格逐字引用为 33/36 个输出合格，
另外三份仅改变不换行空格，仍保留为严格失败。另发现一处所选标注与全文
目标比较结果冲突，不据此推断数据集错误率。见
[新研究验证结果](docs/comparison-check-fresh-results-20261010.md)。
随后复用固定 18 题完成标注与目标比较审核，未新增调用：11 题与原文报告
一致，1 题明确冲突，1 题比较支持未核实，5 题仍有歧义。两例均有至少两名
已验收标注者一致，但理由仅给组内检验；其中一例在原文报告的组别/时间分析下
与标签冲突，另一例尚未核实目标组间比较支持。
暂保留评估参照与目标比较一致性这一问题，尚无独立复核或错误率结论。见
[固定 18 题来源审核](docs/comparison-label-audit-20261010.md)。
补查原始补充图后，LVMi 仍未找到直接组间检验；有条件的数值重建不替代作者检验
或金标。已整理 5 题首轮复核材料，独立复核尚未完成。见
[补充来源核查与待复核包](docs/comparison-audit-review-20261010.md)。
继续核查两道已有歧义题：一年期心率的组间变化检验，作者报告 PP p=0.006、ITT
p=0.698；三药研究的总体与成对比较支持不能混用。原题的对照或分析范围仍未
唯一确定，保留原标签和冻结分类，未新增模型调用。见
[比较范围与分析集核查](docs/comparison-ambiguity-results-20261010.md)。
随后完成心率研究的 PP/ITT × 6/12 个月四题诊断：基础提示方向 4/4 正确，
7/7 引用精确，四答均引用目标检验，未观察到范围错配，停止扩展本组诊断。实际尝试
5 次，其中一次网关失败后按记录的技术协议补跑。见
[分析范围诊断结果](docs/analysis-scope-diagnostic-results-20261010.md)。
不再以先验材料格式或 EGAB 系统增益为论文主张。见
[主线与冻结小试协议](docs/outcome-binding-mainline-20261010.md)。
最新筛选 StatQA 与 StatABench 两项公开统计评测，完成离线评分复现：
StatABench 的子串评分会接受 `dependent → independent`，涉及一条参考标签；
另有 Bonferroni 判断题在标准前提下与参考答案冲突。尚无实测模型分数影响或方法增益。
保留 A/B test 与多重比较的 25 道判断题作为来源审核候选，本轮未新增模型调用。见
[公开统计评测筛选与核查](docs/statistical-evidence-feasibility-results-20261010.md)。
已完成这 25 道判断题来源审核：16 题在记录前提下支持原标签，2 题存在标准定义或
字面范围冲突，7 题未解决。其中 BH 反例的有效边际 p 值在依赖结构下给出
FDR=.075>q=.05；不能用于否定独立/PRDS 下的界。下一次诊断仅保留 16 道支持题，
本轮仍无模型调用或方法增益。见[25 题来源审核](docs/statistical-claim-audit-results-20261010.md)。
随后完成 16 题固定基础诊断：实际 16 次调用全部成功、无重试，15/16 与冻结标签一致。
唯一差异为模型质疑 FDR/FWER 题末“尤其少信号”的限定，尚未确认推断错误；
该题此前评分资格判断过宽，已单独记录，冻结题目与分数保留。
停止本子集的知识提示开发。见[16 题基础诊断结果](docs/statistical-claim-baseline-results-20261010.md)。
随后核查先验适用性：RuleArena 已覆盖示例误用，FaithEval 已覆盖证据冲突，不能把
一般干扰现象当作新贡献。固定 16 道来源构造的边界任务后，实际尝试 23 次、成功 22 次，
首次网络超时后按预定规则停止，重量阈值组未调用。完整配对 11 题，无先验 10/11、
正确先验 11/11；唯一差异是基础组漏用 First 舱免费行李的 70 磅额度，先验组正确。
尚无稳定收益或负迁移结论，停止本轮追加调用。见
[先验适用性诊断](docs/evidence-applicability-diagnostic-20261010.md)。
该案例已完成 18 次固定复核调用，全部成功：原题重复三次，无先验 0/3、正确先验 3/3；
六道提前固定的新重量与不适用对照，两组均 6/6。原题差异可重复，但未观察到跨案例收益，
按冻结的新题门槛停止本提示实验。见
[条件性豁免复核](docs/evidence-exception-replication-20261010.md)。
随后审计已有 96 次“映射 × 公式”因子实验：映射先验补回题面故意省略的协议定义，
公式先验提供执行定义；两者同时提供时 DeepSeek 与 GLM-Flash 均为 12/12。审计确认
这是任务可识别性诊断，不能当作完整任务上的普遍先验增益；两模型计数交互均为 0，
且材料长度不同，相同输出上限下的交付表现也不同。该核查不支持启动新的同类消融。见
[因子实验主线审计](docs/prior-information-factorial-audit-20261010.md)。
下文保留已有 EGAB 软件与历史研究的说明；旧骰子/覆盖反馈分支已停止。

EGAB is an outer optimization layer for autonomous scientific agents. It gives
an agent a short source-grounded prior, then combines it with public online
feedback so a finite experiment, compute, or fitting budget is spent on useful
search. The prior ranks untested routes; observed results decide whether to
continue or pivot.

The downstream agent remains responsible for proposing hypotheses, choosing
legal actions, executing experiments, and submitting the result. EGAB changes
the information and routing state around that loop; it does not replace the
agent, close the hypothesis space, reveal hidden answers, or claim a universal
endpoint improvement.

The package, CLI, and legacy integrations retain `EGAB` for compatibility. The
paper-facing method is Evidence-Guided Experiment Planning.

## Paper positioning

The central question is workflow efficiency under a fixed budget:

> With the same agent, task, public feedback, evaluator, seed, and budget, can
> EGAB produce more useful decisions with less wasted search?

The method has only four pieces: an optional short external prior, a three-event
current-vs-incumbent feedback window, one proposed action, and incumbent
retention. The prior is advisory and public feedback overrides it. Evidence-card
graphs, weights, decay, backoff, and candidate portfolios belong to the legacy
advisor and are not EGAB runtime components. The primary evidence is
cost-to-success, fixed-budget utility, incumbent trajectory, and decision
reliability; final endpoint scores are reported separately and only under
matched runs.

## Development Evidence

Controlled development studies provide two positive signals for the ideas that
EGAB carries into its lightweight runtime:

| Study | Matched comparison | Positive result | Claim boundary |
|---|---|---|---|
| [Hardened Yelp v3](docs/yelp-autoresearch-pilot-v3.md) | structured source-grounded cards vs. evidence-equivalent prose | `+0.663` accuracy percentage points on average; `5` wins, `1` tie, `0` losses across six balanced chronological blocks | Single-task development evidence; the native arm remained higher. |
| [ActiveSciBench-Chem v8c](docs/evidence-guided-experiment-planning-results.md) | evidence-guided planning document vs. native planning | `7/10` vs. `5/10` exact recoveries; mean RMSLE `0.1396` vs. `0.2231` | Positive development direction, not a confirmatory effect (`p=0.6499`). |

The supported takeaway is narrow: compact source-grounded structure can change
how an agent allocates experiments and, in one controlled development setting,
converted evidence into successful candidates more reliably than an equivalent
prose brief. These studies motivate the current minimal controller; they do not
establish that the current runtime or EGAB in general outperforms a full-budget
`Base` agent. That remains the primary matched evaluation target.

## Current EGAB Runtime

The paper's primary system is the lightweight feedback controller described in
[docs/minimal-egab-controller.md](docs/minimal-egab-controller.md). It wraps an
existing agent, summarizes public feedback, selects the next affordable
non-immediate-repeat action proposed by the agent, keeps the best candidate,
and uses the same evaluation budget as the baseline. A worse intermediate edit
cannot replace the incumbent, but remains active so a later edit can complete a
multi-step improvement. The quality target records cost-to-success without
ending the run early. Each proposal sees an explicit current-vs-incumbent score
and configuration contrast, so it can reverse a failed direction without
re-reading an unbounded trajectory. When provided, the same proposal also sees
one frozen `external_prior` containing at most four falsifiable recommendations
and their HTTPS sources. Only the `EGAB` arm receives this object.

### System Flow

```text
frozen external prior (EGAB only) + baseline incumbent
                         |
                         v
current candidate/score + best candidate/score + signed score delta
+ last 3 public trials + legal actions + remaining budget
                         |
                         v
same agent proposes exactly one next action and a short reason
                         |
                         v
validate allow-list, cost, immediate repeat, and adapter no-op
                         |
                         v
execute the action and observe its public score/feedback
                         |
                         v
advance current state; replace best only on a strict valid improvement
                         |
                         v
repeat to the matched budget, then return the best retained candidate
```

The external prior is frozen before the run and is never treated as ground
truth. It ranks untested routes at cold start; current public evidence overrides
it after execution. A contradicted recommendation should cause a pivot, not a
retry. Invalid, unaffordable, repeated, or malformed proposals stop the loop
without a fallback action. Because the starting baseline remains an eligible
incumbent, the returned EGAB candidate has `gain_over_baseline >= 0`, although a
strict improvement over a full-budget `Base` run remains an empirical question.

The matched arms isolate the treatment: `Base` uses the agent's native public
history, `EGAB` alone receives the external prior and compact contrastive state,
and `No-reflection` follows a fixed legal-action order. All three use the same
task, evaluator, seed, and full evaluation budget.

Run a deterministic replay with:

```bash
egab minimal-loop <input.json> --output <result.json>
```

Run the matched three-arm adapter experiment with:

```bash
egab experiment examples/minimal/egab_demo_input.json \
  --output artifacts/egab-demo
```

The first real benchmark adapter is AgentHPOBench TabMini:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_input.json \
  --output artifacts/egab-agenthpobench-tabmini-smoke
```

The bundled input uses a deterministic scripted proposer for infrastructure
smoke. Change `provider` to `codex` only when the proposal Agent and credentials
are ready; scripted smoke output is not an effectiveness result.

The real-proposer wiring smoke is also checked in:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_codex_input.json \
  --output artifacts/egab-agenthpobench-tabmini-codex-smoke
```

This validates strict proposal output, legal action decoding, and the handoff
of the external prior plus public history/incumbent state between rounds. The
checked-in TabMini prior is based on the PMLBmini low-data study and the TabMini
task definition; it is a route-ordering hypothesis, not benchmark ground truth.
This is not a paper effectiveness result; use a pre-registered multi-seed
matched study for that claim.

The older multi-component selective prior advisor and its many study commands
remain as legacy/compatibility surfaces; they are not additional components of
the minimal runtime.

## Paper Evaluation

The first matched study uses only three arms:

| Arm | Controller behavior | Purpose |
|---|---|---|
| `Base` | existing agent loop | native reference |
| `EGAB` | short external prior + online feedback, one proposal, keep-best | proposed runtime |
| `No-reflection` | the same checks and budget, default action order | reflection ablation |

Keep task, model, seed, public feedback, execution settings, and budget
identical. Report fixed-budget quality, gain over the starting baseline,
cost-to-success, and incumbent AUC. These are the only required components and
metrics for the initial paper result.

Incumbent retention guarantees that EGAB does not return a candidate worse than
the starting baseline. It cannot guarantee a strict gain over a full-budget
`Base` trajectory before evaluation; that is the primary matched empirical
hypothesis.

## Recommended Related Work

These papers are the closest methodological references for the minimal runtime.
The table distinguishes the idea EGAB keeps from the larger mechanism it omits.

| Paper | Why it is relevant to EGAB | What EGAB keeps | What EGAB deliberately omits |
|---|---|---|---|
| [PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications](https://arxiv.org/html/2409.01635v1) (Knauer et al., 2024) | Shows why low-data tabular optimization should retain a credible simple baseline and treat HPO gains as conditional. | A short, falsifiable route prior for the bundled TabMini task. | Any claim that logistic calibration or a complex model family is universally best. |
| [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) (Shinn et al., 2023) | Uses task feedback and short verbal reflection to improve later agent decisions without updating model weights. | Recent proposal reasons and observed public outcomes inform the next action. | An unbounded episodic memory or a separate reflection call. |
| [Automatic Prompt Optimization with "Gradient Descent" and Beam Search](https://ar5iv.labs.arxiv.org/html/2305.03495) (Pryzant et al., 2023) | Demonstrates that natural-language criticism can guide iterative optimization. | Directional textual feedback tied to measured results. | Beam search, bandit selection, and multiple prompt candidates. |
| [Offline Training of Language Model Agents with Functions as Learnable Weights](https://arxiv.org/abs/2402.11359) (Zhang et al., 2024) | Treats agent functions as optimizable parameters and uses downstream performance to improve an agent without changing LLM weights. | The outer optimization view and protection of the best observed result. | Function synthesis, rollback, and early stopping, which can block delayed multi-step gains in EGAB's setting. |
| [Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs](https://arxiv.org/html/2406.11695v1) (Opsahl-Ong et al., 2024) | Grounds proposals in the program, data, and downstream metric while optimizing LM pipelines. | Task-, metric-, incumbent-, and legal-action-aware proposals. | Surrogate models, stochastic minibatch search, and joint multi-module optimization. |

Recommended reading order is AgentOptimizer for the overall agent-optimization
framing, Reflexion for online feedback, PMLBmini for the external-prior example,
then ProTeGi and MIPRO for broader automatic-optimization context. EGAB's method
is intentionally the intersection of these ideas, not their combined systems:

```text
short external prior + compact online evidence + one proposal + keep-best
```

## Legacy Extension: Selective Prior Advisor

The remaining prior-advisor interfaces are retained for old studies and
optional follow-up work. They do not define the current EGAB runtime.

### Why Abstention First

Completed development studies showed that aggregate gains can coexist with a
failed mechanism: injected prior actions produced no hits, displaced successful
native actions, or consumed search opportunities before runtime withdrawal.
Recovery from wrong advice is not evidence that the advice helped.

The refactored method separates three decisions:

```text
frozen task + independent sources
        -> private candidate cards
        -> pre-execution advice eligibility
             -> NO_ADVICE: native research policy
             -> ADVISE: eligible cards only
        -> public-feedback runtime adaptation
        -> sealed endpoint audit and evaluation
```

Abstention is a valid product output. Candidate cards are never rendered when
the decision is `NO_ADVICE`.

### Legacy Contracts

- `schemas/prior_advice_decision.schema.json`: seven-gate `ADVISE` /
  `NO_ADVICE` decision.
- `schemas/prior_bundle.schema.json`: frozen sources, cards, decision, review,
  and abstention state.
- `scripts/prior_protocol.py`: deterministic validation and rendering.
- `references/abstention-first-method.md`: paper objective, hypotheses,
  benchmark rubric, experiments, analysis, and go/no-go rules.
- `references/workflow.md`: artifact order and endpoint boundary.

Legacy bundles without `advice_decision` remain readable for replay and produce
a validator warning. Every new skill output must include the decision contract.

### Legacy Quick Start

```bash
python -m pip install -e .
egab doctor
egab self-test

egab prior-render <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json --overwrite

egab prior-validate <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md \
  --manifest <task_root>/prior_manifest.json
```

All new experiments use an `autoresearch` propose-evaluate-feedback loop.
DeepScientist is retained only for explicitly requested legacy reproduction or
artifact inspection. Persistent outputs belong under `artifacts/`; endpoints
remain sealed until matched searches complete and pass audit.

### Legacy Prior Evaluation

The historical prior-advisor study uses this matched design:

| Arm | Visible intervention | Purpose |
|---|---|---|
| `NATIVE` | none | native reference |
| `ALWAYS_ADVISE` | candidate prior regardless of eligibility | unsafe default |
| `SELECTIVE_ADVISOR` | eligible advice or `NO_ADVICE` | proposed policy |
| `IRRELEVANT_PRIOR` | matched irrelevant content | attention control |

Primary outcomes are advice coverage, harm among advised tasks, conditional
benefit, total policy benefit, displaced native actions, experiment opportunity
cost, and calibration. A confirmatory cohort must be selected outcome-blind,
use task as the independent unit, and retain every negative or invalid run.

## Documentation

- QUEST filming-relation replication and exact-quote partial-condition audit:
  [docs/quest-relation-replication-results-20261011.md](docs/quest-relation-replication-results-20261011.md)

- QUEST natural search/read pilot, official set scores and relation-support audit:
  [docs/quest-natural-agent-pilot-results-20261011.md](docs/quest-natural-agent-pilot-results-20261011.md)

- Evidence-agent literature reset, verified QUEST annotations and direction selection:
  [docs/evidence-agent-research-reset-20261011.md](docs/evidence-agent-research-reset-20261011.md)
- Candidate-visible one-condition gap, optional search and final-decision audit:
  [docs/candidate-visible-gap-pair-results-20261011.md](docs/candidate-visible-gap-pair-results-20261011.md)
- Source-assisted necessary-evidence deletion and final-decision audit:
  [docs/evidence-sufficiency-ablation-results-20261011.md](docs/evidence-sufficiency-ablation-results-20261011.md)
- Known-state gap-directed versus free-search repair and delivery audit:
  [docs/gap-directed-repair-pair-results-20261011.md](docs/gap-directed-repair-pair-results-20261011.md)
- Task-manifest-unseen full-loop condition mapping and decision-gap audit:
  [docs/unseen-condition-mapping-pair-results-20261011.md](docs/unseen-condition-mapping-pair-results-20261011.md)
- Fixed-observation free-quote versus source-span submission and context audit:
  [docs/fixed-observation-citation-pair-results-20261011.md](docs/fixed-observation-citation-pair-results-20261011.md)
- Compact factual-anchor versus no-prior complete-loop pair and citation failure audit:
  [docs/compact-anchor-full-loop-results-20261011.md](docs/compact-anchor-full-loop-results-20261011.md)
- Complex first-action delivery and compact factual-anchor diagnostic:
  [docs/complex-action-delivery-results-20261011.md](docs/complex-action-delivery-results-20261011.md)
- Content-anchor versus candidate-name development result and complete citation audit:
  [docs/content-anchor-vs-candidate-results-20261011.md](docs/content-anchor-vs-candidate-results-20261011.md)
- Full-corpus relation-binding development results and candidate correction:
  [docs/full-corpus-relation-binding-results-20261011.md](docs/full-corpus-relation-binding-results-20261011.md)
- Source-derived evidence-agent binding pilot and claim limits:
  [docs/source-derived-agent-binding-results-20261011.md](docs/source-derived-agent-binding-results-20261011.md)
- Related-paper experimental protocols and direct-use assessment:
  [docs/related-work-experimental-methods.md](docs/related-work-experimental-methods.md),
  [docs/five-paper-egab-reuse-experiment-plan.md](docs/five-paper-egab-reuse-experiment-plan.md)
- Getting started: [docs/quickstart.md](docs/quickstart.md)
- Current runtime and AgentHPOBench integration:
  [docs/minimal-egab-controller.md](docs/minimal-egab-controller.md),
  [docs/agenthpobench-egab-development-v1.md](docs/agenthpobench-egab-development-v1.md)
- Complete skill, paper, method, and experiment design:
  [docs/skill-paper-method-and-experiment-design.md](docs/skill-paper-method-and-experiment-design.md)
- Method and claim boundaries: [docs/paper-draft.md](docs/paper-draft.md),
  [docs/PAPER_STORYLINE.md](docs/PAPER_STORYLINE.md),
  [docs/PAPER_GAPS_AND_NEXT_STEPS.md](docs/PAPER_GAPS_AND_NEXT_STEPS.md),
  [docs/paper-story-lock.md](docs/paper-story-lock.md),
  [docs/paper-claim-ledger.md](docs/paper-claim-ledger.md)
- Confirmatory protocol: [docs/confirmatory-protocol-v1.md](docs/confirmatory-protocol-v1.md)
- Vectorization sealed endpoint procedure and results:
  [docs/vectorization-endpoint-scoring.md](docs/vectorization-endpoint-scoring.md),
  [docs/vectorization-endpoint-results.md](docs/vectorization-endpoint-results.md)
- Hardened Yelp pilot: [docs/yelp-autoresearch-pilot-v2.md](docs/yelp-autoresearch-pilot-v2.md)
- Hardened Yelp v3 preregistration: [docs/yelp-autoresearch-v3-preregistration.md](docs/yelp-autoresearch-v3-preregistration.md)
- Hardened Yelp v3 results: [docs/yelp-autoresearch-pilot-v3.md](docs/yelp-autoresearch-pilot-v3.md)
- Method card: [references/egab-method-card.md](references/egab-method-card.md)
- CLI and collaborator guides: [docs/cli-reference.md](docs/cli-reference.md),
  [docs/collaborator-handoff.md](docs/collaborator-handoff.md)

## Legacy Surface

Frozen studies and old consumers may still use `NO_BRIEF`, `FREE_TEXT_BRIEF`,
`VERIFIED_POLICY_BRIEF`, `policy_ir.json`, `agent_brief.md`, and commands such
as `egab protocol`, `egab arm-artifacts`, `egab prior-pilot`, `egab prior-power`,
`egab prior-runtime`, `egab prior-feedback`, `egab prior-study`,
`egab prior-workspace-audit`, `egab prior-cohort`, `egab prior-freeze`,
`egab prior-confirmatory`, `egab prior-endpoints`, and `egab prior-gate`.
These interfaces support replay; they do not define the new primary method.

Historical design material remains in
[docs/project-initiation-report.md](docs/project-initiation-report.md),
[docs/evidence-to-policy-compiler.md](docs/evidence-to-policy-compiler.md), and
[docs/experiments/t3-gpt55-strict/README.md](docs/experiments/t3-gpt55-strict/README.md).

## Development

```bash
python -m pytest tests/test_prior_protocol.py -q
python /workspace/.codex/skills/.system/skill-creator/scripts/quick_validate.py .
make release-check
```

Licensed under Apache-2.0.
